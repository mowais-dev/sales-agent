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
        // 1. Centralized Campaign & Prompt Management
        Schema::create('campaign_prompts', function (Blueprint $table) {
            $table->id();
            $table->string('campaign_name');
            $table->string('bot_name')->default('Jenny');
            $table->string('company_name')->default('Rogers Telecom');
            $table->longText('system_prompt');
            $table->decimal('temperature', 3, 2)->default(0.50);
            $table->integer('max_tokens')->default(45);
            $table->integer('version')->default(1);
            $table->boolean('is_active')->default(true);
            $table->timestamps();
        });

        // 2. Calls Session Table
        Schema::create('calls', function (Blueprint $table) {
            $table->id();
            $table->string('call_uuid')->unique();
            $table->foreignId('campaign_id')->nullable()->constrained('campaign_prompts')->nullOnDelete();
            $table->string('agent_name')->default('Jenny');
            $table->string('dialer_source')->nullable();
            $table->dateTime('started_at')->nullable();
            $table->dateTime('ended_at')->nullable();
            $table->integer('duration_seconds')->default(0);
            $table->string('status')->default('completed'); // completed, dropped, error
            $table->integer('total_turns')->default(0);
            $table->timestamps();
        });

        // 3. Normalized Call Transcripts Table
        Schema::create('call_transcripts', function (Blueprint $table) {
            $table->id();
            $table->foreignId('call_id')->constrained('calls')->cascadeOnDelete();
            $table->integer('turn_order')->default(1);
            $table->enum('speaker', ['bot', 'user']);
            $table->text('message');
            $table->integer('latency_ms')->nullable();
            $table->timestamps();
        });
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('call_transcripts');
        Schema::dropIfExists('calls');
        Schema::dropIfExists('campaign_prompts');
    }
};
