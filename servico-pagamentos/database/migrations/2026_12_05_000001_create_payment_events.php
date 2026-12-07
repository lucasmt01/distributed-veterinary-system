<?php
use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;
return new class extends Migration {
    public function up(): void {
        Schema::create('payment_events', function (Blueprint $table) {
            $table->id(); $table->json('payload'); $table->boolean('processed')->default(false); $table->timestamps();
        });
    }
    public function down(): void { Schema::dropIfExists('payment_events'); }
};
