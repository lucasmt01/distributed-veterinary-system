<?php
use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

/**
 * - payloads: guarda tutor_id e o contexto da consulta enviados pelo agendamento,
 *   para não ler mais as tabelas consultas/horarios/animais/app_users.
 * - payment_events vira um outbox genérico: notificações e confirmação da consulta (saga),
 *   com reserva por lease (várias réplicas do worker) e tentativas com backoff.
 *
 * Idempotente: no MySQL DDL não é transacional, então uma execução interrompida (ou duas
 * réplicas rodando migrate ao mesmo tempo durante um rollout) deixa a tabela pela metade.
 * Cada passo verifica o que já existe antes de alterar.
 */
return new class extends Migration {
    public function up(): void {
        $this->addColumns('payloads', [
            'tutor_id' => fn (Blueprint $t) => $t->unsignedBigInteger('tutor_id')->nullable()->after('agendamento_id'),
            'contexto' => fn (Blueprint $t) => $t->json('contexto')->nullable()->after('customer_email'),
        ]);
        if (!Schema::hasIndex('payloads', 'payloads_agendamento_id_unique')) {
            Schema::table('payloads', fn (Blueprint $t) => $t->unique('agendamento_id'));
        }

        $this->addColumns('payment_events', [
            'type' => fn (Blueprint $t) => $t->string('type', 30)->default('notify')->after('id'),
            'payment_id' => fn (Blueprint $t) => $t->unsignedBigInteger('payment_id')->nullable()->after('type'),
            'status' => fn (Blueprint $t) => $t->string('status', 20)->default('pending')->after('payload'),
            'attempts' => fn (Blueprint $t) => $t->unsignedInteger('attempts')->default(0),
            'next_attempt_at' => fn (Blueprint $t) => $t->dateTime('next_attempt_at', 6)->nullable(),
            'locked_until' => fn (Blueprint $t) => $t->dateTime('locked_until', 6)->nullable(),
            'locked_by' => fn (Blueprint $t) => $t->string('locked_by', 80)->nullable(),
            'last_error' => fn (Blueprint $t) => $t->string('last_error', 300)->nullable(),
            'request_id' => fn (Blueprint $t) => $t->string('request_id', 64)->nullable(),
        ]);
        if (!Schema::hasIndex('payment_events', ['status', 'next_attempt_at'])) {
            Schema::table('payment_events', fn (Blueprint $t) => $t->index(['status', 'next_attempt_at']));
        }
        if (!Schema::hasIndex('payment_events', ['payment_id', 'type', 'status'])) {
            Schema::table('payment_events', fn (Blueprint $t) => $t->index(['payment_id', 'type', 'status']));
        }
        if (Schema::hasColumn('payment_events', 'processed')) {
            Schema::table('payment_events', fn (Blueprint $t) => $t->dropColumn('processed'));
        }
    }

    private function addColumns(string $table, array $columns): void {
        foreach ($columns as $name => $define) {
            if (!Schema::hasColumn($table, $name)) {
                Schema::table($table, fn (Blueprint $t) => $define($t));
            }
        }
    }

    public function down(): void {
        Schema::table('payment_events', function (Blueprint $table) {
            $table->boolean('processed')->default(false);
            $table->dropIndex(['status', 'next_attempt_at']);
            $table->dropIndex(['payment_id', 'type', 'status']);
            $table->dropColumn(['type', 'payment_id', 'status', 'attempts', 'next_attempt_at', 'locked_until', 'locked_by', 'last_error', 'request_id']);
        });
        Schema::table('payloads', function (Blueprint $table) {
            $table->dropUnique(['agendamento_id']);
            $table->dropColumn(['tutor_id', 'contexto']);
        });
    }
};
