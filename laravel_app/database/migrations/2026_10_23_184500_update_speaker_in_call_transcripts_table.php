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
        Schema::table('call_transcripts', function (Blueprint $table) {
            $table->string('speaker', 50)->default('bot')->change();
        });
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::table('call_transcripts', function (Blueprint $table) {
            $table->enum('speaker', ['bot', 'user'])->default('bot')->change();
        });
    }
};
