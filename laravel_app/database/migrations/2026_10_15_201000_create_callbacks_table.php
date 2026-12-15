<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Run the migrations.
     */
    public function up(): void
    {
        Schema::create('callbacks', function (Blueprint $table) {
            $table->id();
            $table->string('phone_number')->index();
            $table->string('customer_name')->nullable();
            $table->string('campaign_name')->default('Rogers Promotion')->index();
            $table->string('bot_name')->default('Jenny');
            $table->string('bot_code', 10)->nullable();
            $table->string('callback_time_slot')->nullable(); // e.g. "Tomorrow at 3:00 PM"
            $table->dateTime('scheduled_at')->nullable(); // Parsed datetime if determinable
            $table->text('customer_request')->nullable(); // Raw customer transcript
            $table->enum('status', ['pending', 'called', 'converted', 'cancelled'])->default('pending')->index();
            $table->string('assigned_agent')->nullable();
            $table->text('agent_notes')->nullable();
            $table->timestamps();
        });
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('callbacks');
    }
};
