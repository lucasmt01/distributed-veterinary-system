<?php

namespace App\Services;

use PhpAmqpLib\Connection\AMQPStreamConnection;
use PhpAmqpLib\Message\AMQPMessage;
use PhpAmqpLib\Wire\AMQPTable;

/**
 * Publicador AMQP com conexão persistente (reaproveitada pelo worker entre eventos)
 * e confirmação do broker (publisher confirms).
 */
class RabbitMQService
{
    private ?AMQPStreamConnection $connection = null;
    private $channel = null;

    private function channel()
    {
        if ($this->channel && $this->connection && $this->connection->isConnected()) {
            return $this->channel;
        }
        $this->close();
        $this->connection = new AMQPStreamConnection(
            env('RABBITMQ_HOST'), env('RABBITMQ_PORT'), env('RABBITMQ_USER'), env('RABBITMQ_PASSWORD'), env('RABBITMQ_VHOST'),
            // heartbeat 0 (o worker dorme entre ciclos e não teria como respondê-los) + TCP keepalive
            false, 'AMQPLAIN', null, 'en_US', 3.0, 5.0, null, true, 0
        );
        $this->channel = $this->connection->channel();
        $this->channel->exchange_declare('notificacoes_exchange', 'topic', false, true, false);
        $this->channel->confirm_select();
        return $this->channel;
    }

    public function publishToExchange(string $exchange, string $routingKey, array $data, ?string $requestId = null): void
    {
        $properties = ['delivery_mode' => AMQPMessage::DELIVERY_MODE_PERSISTENT, 'content_type' => 'application/json'];
        if ($requestId) {
            $properties['correlation_id'] = $requestId;
            $properties['application_headers'] = new AMQPTable(['x-request-id' => $requestId]);
        }
        // Se a conexão reaproveitada tiver caído, reconecta e tenta mais uma vez.
        for ($attempt = 1; ; $attempt++) {
            try {
                $channel = $this->channel();
                $channel->basic_publish(new AMQPMessage(json_encode($data), $properties), $exchange, $routingKey);
                $channel->wait_for_pending_acks(5);
                return;
            } catch (\Throwable $error) {
                $this->close();
                if ($attempt >= 2) {
                    throw $error;
                }
            }
        }
    }

    public function close(): void
    {
        try { $this->channel?->close(); } catch (\Throwable) {}
        try { $this->connection?->close(); } catch (\Throwable) {}
        $this->channel = null;
        $this->connection = null;
    }
}
