<?php

use App\Services\Outbox;
use App\Services\RabbitMQService;
use Illuminate\Support\Facades\Artisan;

/*
 * Worker do outbox. Roda num Deployment próprio (pagamentos-worker), separado da API:
 * se ele travar, o liveness probe (arquivo de heartbeat) reinicia só o worker.
 * Pode ter várias réplicas: a reserva usa FOR UPDATE SKIP LOCKED.
 */
Artisan::command('outbox:work', function () {
    $worker = gethostname() . '-' . getmypid();
    $heartbeat = env('WORKER_HEARTBEAT_FILE', '/tmp/outbox-heartbeat');
    $rabbit = new RabbitMQService(); // conexão AMQP reaproveitada entre eventos
    $this->info("Worker do outbox iniciado: {$worker}");
    while (true) {
        try {
            foreach (Outbox::claim($worker) as $event) {
                Outbox::run($event, $rabbit);
            }
        } catch (\Throwable $error) {
            $this->warn('Outbox indisponível: ' . class_basename($error) . ' ' . $error->getMessage());
        }
        @touch($heartbeat);
        usleep(1_000_000);
    }
})->purpose('Processa o outbox de pagamentos (notificações e saga de confirmação)');
