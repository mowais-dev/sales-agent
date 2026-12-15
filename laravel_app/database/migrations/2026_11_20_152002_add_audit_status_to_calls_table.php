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
        Schema::table('calls', function (Blueprint $table) {
            $table->string('audit_status', 30)->default('pending')->index()->after('disposition');
            $table->unsignedInteger('unanswered_count')->default(0)->after('audit_status');
            $table->timestamp('audited_at')->nullable()->after('unanswered_count');
            $table->text('audit_notes')->nullable()->after('audited_at');
        });
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::table('calls', function (Blueprint $table) {
            $table->dropColumn(['audit_status', 'unanswered_count', 'audited_at', 'audit_notes']);
        });
    }
};
