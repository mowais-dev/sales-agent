<?php

namespace App\Console\Commands;

use Illuminate\Console\Command;
use App\Models\Call;
use App\Services\CallAuditService;

class AuditCallsCommand extends Command
{
    protected $signature = 'calls:audit {--call_id= : Audit a specific call ID} {--limit=10 : Number of pending calls to audit}';
    protected $description = 'Audits call transcripts using AI to extract unhandled customer questions';

    public function handle(CallAuditService $auditService): int
    {
        $callId = $this->option('call_id');
        if ($callId) {
            $call = Call::find($callId);
            if (!$call) {
                $this->error("Call ID {$callId} not found.");
                return 1;
            }
            $this->info("Auditing Call #{$call->id} (UUID: {$call->call_uuid})...");
            $res = $auditService->auditCall($call);
            $this->table(
                ['Key', 'Value'],
                [
                    ['Call ID', $res['call_id'] ?? ''],
                    ['Status', $res['status'] ?? ''],
                    ['Questions Found', implode("\n", $res['questions_found'] ?? []) ?: 'None'],
                ]
            );
            return 0;
        }

        $limit = (int)$this->option('limit');
        $this->info("Auditing up to {$limit} pending calls...");
        $res = $auditService->auditPendingCalls($limit);

        $this->info("Audited {$res['total_audited']} calls. Extracted {$res['total_questions_found']} questions. Remaining pending: {$res['remaining_pending']}");
        return 0;
    }
}
