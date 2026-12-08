<?php
namespace App\Http\Controllers;

use App\Models\Payload;
use App\Services\Outbox;
use App\Support\Jwt;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;

/**
 * Pagamentos simulados. Este serviço só acessa as próprias tabelas (payloads,
 * payment_events). O contexto da consulta chega do agendamento no POST /payloads.
 */
class PayloadController extends Controller
{
    private function internal(Request $request): void
    {
        $expected = env('INTERNAL_SERVICE_TOKEN');
        abort_unless(is_string($expected) && strlen($expected) >= 16 && hash_equals($expected, (string) $request->header('X-Service-Token')), 403, 'Credencial de serviço inválida');
    }

    /** JWT validado localmente (chave pública), sem chamar o serviço de usuários. */
    private function authorizeTutor(Request $request, Payload $payment): void
    {
        $actor = Jwt::verify($request->bearerToken());
        abort_unless($actor, 401, 'Sessão inválida');
        abort_unless($payment->tutor_id == ($actor['user_id'] ?? null) || in_array($actor['role'] ?? '', ['administrador', 'recepcionista'], true), 403, 'Acesso negado');
    }

    public function store(Request $request)
    {
        $this->internal($request);
        $data = $request->validate([
            'agendamento_id' => 'required|integer|min:1', 'tutor_id' => 'required|integer|min:1',
            'total' => 'required|numeric|min:0|max:999999', 'payment_method' => 'required|in:pix_simulado',
            'customer_email' => 'required|email|max:100',
            'tutor_nome' => 'nullable|string|max:100', 'animal_nome' => 'nullable|string|max:100',
            'veterinario_nome' => 'nullable|string|max:100', 'servico' => 'nullable|string|max:100',
            'data_hora' => 'nullable|string|max:40',
        ]);
        $contexto = array_intersect_key($data, array_flip(['tutor_nome', 'animal_nome', 'veterinario_nome', 'servico', 'data_hora']));
        return DB::transaction(function () use ($data, $contexto) {
            // Idempotente: o agendamento pode repetir o pedido (retry do outbox)
            $payment = Payload::firstOrCreate(['agendamento_id' => $data['agendamento_id']], [
                'tutor_id' => $data['tutor_id'], 'total' => $data['total'], 'payment_method' => $data['payment_method'],
                'customer_email' => $data['customer_email'], 'contexto' => $contexto, 'status' => 'pending',
            ]);
            if ($payment->wasRecentlyCreated) {
                Outbox::notifyPayment($payment, 'pending');
            }
            return response()->json($payment, $payment->wasRecentlyCreated ? 201 : 200);
        });
    }

    public function show(Request $request, string $id)
    {
        $payment = Payload::findOrFail($id);
        $this->authorizeTutor($request, $payment);
        return response()->json($payment);
    }

    /**
     * Saga do pagamento:
     *  1. (transação local) marca como pago + grava no outbox "confirm_appointment" e a notificação;
     *  2. tenta confirmar a consulta na hora; se o agendamento estiver fora, o worker repete depois;
     *  3. se o agendamento recusar (consulta cancelada), a compensação estorna o pagamento.
     * Nenhuma chamada HTTP acontece com lock/transação aberta.
     */
    public function pay(Request $request, string $id)
    {
        $payment = Payload::findOrFail($id);
        $this->authorizeTutor($request, $payment);
        $taskId = DB::transaction(function () use ($id) {
            $payment = Payload::whereKey($id)->lockForUpdate()->firstOrFail();
            abort_if(in_array($payment->status, ['cancelled', 'refunded'], true), 409, 'Consulta cancelada');
            if ($payment->status === 'paid') {
                return null;
            }
            $payment->update(['status' => 'paid']);
            Outbox::notifyPayment($payment, 'paid');
            return Outbox::add('confirm_appointment', $payment->id, ['agendamento_id' => $payment->agendamento_id]);
        });
        if ($taskId) {
            Outbox::dispatchNow($taskId);
        }
        $payment->refresh();
        abort_if($payment->status === 'refunded', 409, 'A consulta foi cancelada; o pagamento foi estornado');
        $confirmed = !Outbox::hasPending($payment->id, 'confirm_appointment');
        return response()->json([
            'payload' => $payment,
            'consulta_confirmada' => $confirmed,
            'message' => $confirmed ? 'Pagamento simulado confirmado'
                : 'Pagamento recebido. A confirmação da consulta será concluída automaticamente assim que o agendamento responder.',
        ]);
    }

    public function cancel(Request $request, string $id)
    {
        $this->internal($request);
        return DB::transaction(function () use ($id) {
            $payment = Payload::where('agendamento_id', $id)->lockForUpdate()->firstOrFail();
            if (!in_array($payment->status, ['cancelled', 'refunded'], true)) {
                $payment->update(['status' => $payment->status === 'paid' ? 'refunded' : 'cancelled']);
                Outbox::notifyPayment($payment, $payment->status);
            }
            return response()->json($payment);
        });
    }
}
