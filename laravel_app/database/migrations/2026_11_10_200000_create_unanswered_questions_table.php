<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::create('unanswered_questions', function (Blueprint $table) {
            $table->id();
            $table->foreignId('script_id')->nullable()->constrained('scripts')->nullOnDelete();
            $table->string('campaign_id')->nullable();
            $table->string('lead_phone')->nullable();
            $table->unsignedBigInteger('call_id')->nullable();
            $table->text('question');
            $table->string('normalized_question', 255)->index();
            $table->unsignedInteger('asked_count')->default(1);
            $table->enum('status', ['pending', 'answered', 'dismissed'])->default('pending')->index();
            $table->text('approved_answer')->nullable();
            $table->timestamp('last_asked_at')->nullable();
            $table->timestamps();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('unanswered_questions');
    }
};

