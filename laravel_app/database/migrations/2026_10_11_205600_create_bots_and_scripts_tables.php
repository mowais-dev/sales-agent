<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        // 1. Dynamic Campaign Scripts Table
        Schema::create('scripts', function (Blueprint $table) {
            $table->id();
            $table->string('name');
            $table->string('company_name')->default('Rogers Telecom');
            $table->text('greeting')->nullable();
            $table->longText('pitch')->nullable();
            $table->longText('system_prompt')->nullable();
            $table->json('faqs')->nullable();
            $table->boolean('is_active')->default(true);
            $table->timestamps();
        });

        // 2. Sequential Tasks / Goals for Scripts
        Schema::create('script_tasks', function (Blueprint $table) {
            $table->id();
            $table->foreignId('script_id')->constrained('scripts')->cascadeOnDelete();
            $table->integer('step_order')->default(1);
            $table->string('goal_name');
            $table->string('slot_key')->nullable();
            $table->text('instruction')->nullable();
            $table->timestamps();
        });

        // 3. Multi-Bot Management Table (with unique 6-digit Bot Code)
        Schema::create('bots', function (Blueprint $table) {
            $table->id();
            $table->string('bot_code', 6)->unique();
            $table->string('name');
            $table->foreignId('script_id')->nullable()->constrained('scripts')->nullOnDelete();
            $table->string('voice_persona')->default('en-US-JennyNeural');
            $table->string('status')->default('offline'); // offline, online, on_call
            $table->dateTime('last_heartbeat_at')->nullable();
            $table->string('current_call_uuid')->nullable();
            $table->json('live_lead_data')->nullable();
            $table->json('live_transcripts')->nullable();
            $table->integer('total_calls_count')->default(0);
            $table->integer('total_leads_count')->default(0);
            $table->timestamps();
        });

        // 4. Link Calls to Bots
        Schema::table('calls', function (Blueprint $table) {
            $table->foreignId('bot_id')->nullable()->after('campaign_id')->constrained('bots')->nullOnDelete();
            $table->json('lead_data')->nullable()->after('status');
        });
    }

    public function down(): void
    {
        Schema::table('calls', function (Blueprint $table) {
            $table->dropForeign(['bot_id']);
            $table->dropColumn(['bot_id', 'lead_data']);
        });

        Schema::dropIfExists('bots');
        Schema::dropIfExists('script_tasks');
        Schema::dropIfExists('scripts');
    }
};
