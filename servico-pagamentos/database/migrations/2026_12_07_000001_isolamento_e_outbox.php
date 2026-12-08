<?php
use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

/**
 * - payloads: guarda tutor_id e o contexto da consulta enviados pelo agendamento,
 *   para não ler mais as tabelas consultas/horarios/animais/app_users.
 * - payment_events vira um outbox genérico: notificações e confirmação da consulta (saga),
 *   com reserva por lease (várias réplicas do worker) e tentativas com backoff.
 */
return new class extends Migration {
    public function up(): void {
        Schema::table('payloads', function (Blueprint $table) {
            $table->unsignedBigInteger('tutor_id')->nullable()->after('agendamento_id');
            $table->json('contexto')->nullable()->after('customer_email');
            $table->unique('agendamento_id');
        });
        Schema::table('payment_events', function (Blueprint $table) {
            $table->string('type', 30)->default('notify')->after('id');
            $table->unsignedBigInteger('payment_id')->nullable()->after('type');
            $table->string('status', 20)->default('pending')->after('payload');
            $table->unsignedInteger('attempts')->default(0);
            $table->dateTime('next_attempt_at', 6)->nullable();
            $table->dateTime('locked_until', 6)->nullable();
            $table->string('locked_by', 80)->nullable();
            $table->string('last_error', 300)->nullable();
            $table->string('request_id', 64)->nullable();
            $table->index(['status', 'next_attempt_at']);
            $table->index(['payment_id', 'type', 'status']);
        });
        Schema::table('payment_events', function (Blueprint $table) {
            $table->dropColumn('processed');
        });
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
