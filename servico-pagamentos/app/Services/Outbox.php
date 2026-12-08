<?php

namespace App\Services;

use App\Models\Payload;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;

/**
 * Outbox transacional do serviço de pagamentos (tabela payment_events).
 *
 * Tipos de evento:
 *  - notify              → publica notificação no RabbitMQ
 *  - confirm_appointment → passo da saga: pede ao agendamento para confirmar a consulta.
 *                          Se o agendamento recusar (consulta cancelada/inexistente) ou
 *                          as tentativas acabarem, compensa estornando o pagamento.
 *
 * Reserva segura com várias réplicas: SELECT ... FOR UPDATE SKIP LOCKED + lease.
 * Ordem preservada só entre eventos do mesmo pagamento e mesmo tipo.
 */
class Outbox
{
    public const MAX_ATTEMPTS = ['notify' => 10, 'confirm_appointment' => 20];
    private const LEASE_SECONDS = 60;

    public static function requestId(): ?string
    {
        return app()->bound('request_id') ? app('request_id') : null;
    }

    public static function add(string $type, int $paymentId, array $payload): int
    {
        return DB::table('payment_events')->insertGetId([
            'type' => $type, 'payment_id' => $paymentId, 'payload' => json_encode($payload),
            'status' => 'pending', 'request_id' => self::requestId(), 'created_at' => now(), 'updated_at' => now(),
        ]);
    }

    /** Evento de notificação com os dados que a própria tabela payloads guarda. */
    public static function notifyPayment(Payload $payment, string $event, string $extra = ''): void
    {
        $labels = ['pending' => 'aguardando pagamento', 'paid' => 'pago (simulado)', 'cancelled' => 'cancelado', 'refunded' => 'estornado (simulado)'];
        $c = $payment->contexto ?? [];
        $detail = $c ? ' Tutor: ' . ($c['tutor_nome'] ?? '-') . '. Animal: ' . ($c['animal_nome'] ?? '-') . '. Veterinário: '
            . ($c['veterinario_nome'] ?? '-') . '. Serviço: ' . ($c['servico'] ?? '-') . '. Data: '
            . (isset($c['data_hora']) ? \Carbon\Carbon::parse($c['data_hora'])->format('d/m/Y H:i') : '-') . ' (Fortaleza).' : '';
        $amount = number_format((float) $payment->total, 2, ',', '.');
        self::add('notify', $payment->id, [
            'email' => $payment->customer_email,
            'assunto' => "Pagamento veterinário #{$payment->id} — {$event}",
            'mensagem' => "Consulta #{$payment->agendamento_id}: pagamento simulado de R$ {$amount}. Situação: {$labels[$event]}." . $extra . $detail,
        ]);
    }

    public static function hasPending(int $paymentId, string $type): bool
    {
        return DB::table('payment_events')->where(['payment_id' => $paymentId, 'type' => $type])
            ->whereIn('status', ['pending', 'processing'])->exists();
    }

    /** Reserva eventos prontos para este worker (transação curta). */
    public static function claim(string $worker, int $limit = 20, ?int $onlyId = null): array
    {
        return DB::transaction(function () use ($worker, $limit, $onlyId) {
            $sql = "SELECT e.id FROM payment_events e
                    WHERE e.status IN ('pending','processing')
                      AND (e.next_attempt_at IS NULL OR e.next_attempt_at <= NOW(6))
                      AND (e.locked_until IS NULL OR e.locked_until < NOW(6))
                      AND NOT EXISTS (SELECT 1 FROM payment_events p
                                      WHERE p.payment_id <=> e.payment_id AND p.type = e.type AND p.id < e.id
                                        AND p.status IN ('pending','processing'))"
                . ($onlyId ? ' AND e.id = ?' : '') . "
                    ORDER BY e.id LIMIT {$limit}
                    FOR UPDATE SKIP LOCKED";
            $ids = array_map(fn ($r) => $r->id, DB::select($sql, $onlyId ? [$onlyId] : []));
            if (!$ids) {
                return [];
            }
            DB::table('payment_events')->whereIn('id', $ids)->update([
                'status' => 'processing', 'locked_by' => $worker,
                'locked_until' => DB::raw('DATE_ADD(NOW(6), INTERVAL ' . self::LEASE_SECONDS . ' SECOND)'),
            ]);
            return DB::table('payment_events')->whereIn('id', $ids)->orderBy('id')->get()->all();
        });
    }

    /** Processa um evento reservado. Retorna true se ele terminou (done/failed). */
    public static function run(object $event, ?RabbitMQService $rabbit): bool
    {
        $payload = json_decode($event->payload, true) ?? [];
        Log::shareContext(['rid' => $event->request_id ?? "evento-{$event->id}"]);
        try {
            match ($event->type) {
                'notify' => ($rabbit ?? throw new \RuntimeException('Sem publicador AMQP'))
                    ->publishToExchange('notificacoes_exchange', 'sd/notificacoes', $payload, $event->request_id),
                'confirm_appointment' => self::confirmAppointment($event, $payload),
                default => throw new \DomainException("Tipo desconhecido: {$event->type}"),
            };
            self::finish($event->id, 'done');
            Log::info("Evento #{$event->id} {$event->type} concluído");
            return true;
        } catch (\DomainException $permanent) {
            self::finish($event->id, 'failed', $permanent->getMessage());
            Log::error("Evento #{$event->id} {$event->type} FAILED: {$permanent->getMessage()}");
            return true;
        } catch (\Throwable $error) {
            return self::retry($event, $error);
        }
    }

    /** Despacha na hora um evento recém-criado (o worker é só a rede de segurança). */
    public static function dispatchNow(int $eventId): bool
    {
        $events = self::claim('api-' . gethostname(), 1, $eventId);
        return $events ? self::run($events[0], null) : false;
    }

    private static function confirmAppointment(object $event, array $payload): void
    {
        try {
            $response = Http::timeout(8)->withHeaders(array_filter([
                'X-Service-Token' => env('INTERNAL_SERVICE_TOKEN'),
                'X-Request-ID' => $event->request_id,
            ]))->put(env('AGENDAMENTO_URL') . "/api/agendamentos/{$payload['agendamento_id']}/status?status=AGENDADA");
        } catch (ConnectionException $e) {
            throw new \RuntimeException('Agendamento indisponível');
        }
        if ($response->successful()) {
            return;
        }
        if (in_array($response->status(), [400, 404, 409], true)) {
            // Agendamento recusou de forma definitiva → compensação da saga
            self::compensate($event->payment_id, 'a consulta não pôde ser confirmada (' . ($response->json('message') ?? $response->status()) . ')');
            return;
        }
        throw new \RuntimeException("Agendamento respondeu HTTP {$response->status()}");
    }

    /** Compensação: estorna o pagamento se ele ainda estiver como pago. */
    public static function compensate(int $paymentId, string $reason): void
    {
        DB::transaction(function () use ($paymentId, $reason) {
            $payment = Payload::whereKey($paymentId)->lockForUpdate()->first();
            if ($payment && $payment->status === 'paid') {
                $payment->update(['status' => 'refunded']);
                self::notifyPayment($payment, 'refunded', " Estorno automático: {$reason}.");
                Log::warning("Pagamento #{$paymentId} estornado (compensação): {$reason}");
            }
        });
    }

    private static function finish(int $id, string $status, ?string $error = null): void
    {
        DB::table('payment_events')->where('id', $id)->update([
            'status' => $status, 'locked_until' => null, 'last_error' => $error ? mb_substr($error, 0, 290) : null,
            'attempts' => DB::raw('attempts + 1'), 'updated_at' => now(),
        ]);
    }

    private static function retry(object $event, \Throwable $error): bool
    {
        $attempts = $event->attempts + 1;
        $message = mb_substr(class_basename($error) . ': ' . $error->getMessage(), 0, 290);
        if ($attempts >= (self::MAX_ATTEMPTS[$event->type] ?? 10)) {
            if ($event->type === 'confirm_appointment') {
                self::compensate($event->payment_id, 'agendamento indisponível por tempo demais');
            }
            self::finish($event->id, 'failed', "Esgotou {$attempts} tentativas. Último erro: {$message}");
            Log::error("Evento #{$event->id} {$event->type} FAILED após {$attempts} tentativas: {$message}");
            return true;
        }
        $backoff = min(60, 2 ** $attempts);
        DB::table('payment_events')->where('id', $event->id)->update([
            'status' => 'pending', 'attempts' => $attempts, 'last_error' => $message, 'locked_until' => null,
            'next_attempt_at' => DB::raw("DATE_ADD(NOW(6), INTERVAL {$backoff} SECOND)"), 'updated_at' => now(),
        ]);
        Log::warning("Evento #{$event->id} {$event->type} falhou (tentativa {$attempts}), nova tentativa em {$backoff}s: {$message}");
        return false;
    }
}
