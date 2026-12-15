<?php

namespace App\Http\Controllers;

use App\Models\UnansweredQuestion;
use App\Models\Script;
use App\Models\Call;
use App\Services\CallAuditService;
use Illuminate\Http\Request;
use Illuminate\Http\JsonResponse;

class UnansweredQuestionController extends Controller
{
    public function index(Request $request)
    {
        $status = $request->get('status', 'pending');
        $scriptId = $request->get('script_id');

        $query = UnansweredQuestion::with('script');

        if ($status !== 'all') {
            $query->where('status', $status);
        }

        if ($scriptId) {
            $query->where('script_id', $scriptId);
        }

        $questions = $query->orderByDesc('asked_count')
                           ->orderByDesc('last_asked_at')
                           ->paginate(25)
                           ->withQueryString();

        $scripts = Script::where('is_active', true)->get(['id', 'name', 'company_name']);

        $pendingCount = UnansweredQuestion::where('status', 'pending')->count();
        $answeredCount = UnansweredQuestion::where('status', 'answered')->count();
        $dismissedCount = UnansweredQuestion::where('status', 'dismissed')->count();
        $pendingAuditCallsCount = Call::where('audit_status', 'pending')->has('transcripts')->count();

        return view('unanswered_questions.index', compact(
            'questions',
            'scripts',
            'status',
            'scriptId',
            'pendingCount',
            'answeredCount',
            'dismissedCount',
            'pendingAuditCallsCount'
        ));
    }

    public function exportCsv(Request $request)
    {
        $status = $request->get('status', 'all');
        $scriptId = $request->get('script_id');

        $query = UnansweredQuestion::with('script');

        if ($status !== 'all') {
            $query->where('status', $status);
        }

        if ($scriptId) {
            $query->where('script_id', $scriptId);
        }

        $questions = $query->orderByDesc('asked_count')
                           ->orderByDesc('last_asked_at')
                           ->get();

        $filename = "unanswered_questions_" . date('Y-m-d_His') . ".csv";

        return response()->streamDownload(function () use ($questions) {
            $file = fopen('php://output', 'w');
            // Write UTF-8 BOM for Excel compatibility
            fprintf($file, chr(0xEF).chr(0xBB).chr(0xBF));
            fputcsv($file, ['ID', 'Question', 'Times Asked', 'Status', 'Campaign Script', 'Lead Phone', 'Call ID', 'First Detected', 'Last Asked']);

            foreach ($questions as $q) {
                fputcsv($file, [
                    $q->id,
                    $q->question,
                    $q->asked_count,
                    $q->status,
                    $q->script?->name ?: ($q->campaign_id ?: 'Rogers Promotion'),
                    $q->lead_phone ?: 'N/A',
                    $q->call_id ?: 'N/A',
                    $q->created_at?->toDateTimeString(),
                    $q->last_asked_at?->toDateTimeString(),
                ]);
            }
            fclose($file);
        }, $filename, [
            'Content-Type' => 'text/csv; charset=UTF-8',
            'Pragma' => 'no-cache',
            'Cache-Control' => 'must-revalidate, post-check=0, pre-check=0',
            'Expires' => '0',
        ]);
    }

    public function auditPendingCalls(Request $request, CallAuditService $auditService)
    {
        $limit = (int)$request->input('limit', 25);
        $result = $auditService->auditPendingCalls($limit);

        if ($request->wantsJson()) {
            return response()->json($result);
        }

        $msg = "AI Audit complete! Audited {$result['total_audited']} call(s). Extracted {$result['total_questions_found']} unhandled question(s).";
        if (($result['remaining_pending'] ?? 0) > 0) {
            $msg .= " ({$result['remaining_pending']} calls remaining in queue).";
        }

        return redirect()->back()->with('success', $msg);
    }

    public function auditSingleCall(Call $call, CallAuditService $auditService, Request $request)
    {
        $result = $auditService->auditCall($call);

        if ($request->wantsJson()) {
            return response()->json($result);
        }

        $count = count($result['questions_found'] ?? []);
        $msg = $count > 0 
            ? "Call #{$call->id} audited: Extracted {$count} question(s)." 
            : "Call #{$call->id} audited: Clean call (no unhandled questions).";

        return redirect()->back()->with('info', $msg);
    }

    public function storeApi(Request $request): JsonResponse
    {
        $validated = $request->validate([
            'question' => 'required|string|min:4|max:1000',
            'script_id' => 'nullable|integer',
            'campaign_id' => 'nullable|max:100',
            'lead_phone' => 'nullable|string|max:50',
            'call_id' => 'nullable|integer',
            'bot_code' => 'nullable|string|max:50',
            'customer_said' => 'nullable|string|max:1000',
            'confidence_score' => 'nullable|numeric',
            'call_context' => 'nullable',
        ]);

        $normalized = UnansweredQuestion::normalize($validated['question']);

        // Filter out trivial non-questions, affirmations, pleasantries, and background noise
        $lowerQ = strtolower($validated['question']);
        if (
            strlen($normalized) < 8 ||
            in_array($normalized, ['hello', 'yes', 'yeah', 'okay', 'sure', 'no', 'nope', 'good', 'fine', 'hi', 'yes i am', 'no im fine', 'im fine', 'other mobiles']) ||
            preg_match('/\b(yes i am|no im fine|no i am fine|i am fine|im fine|all good|not interested|dont want|remove me)\b/i', $lowerQ) ||
            !preg_match('/\b(phone|mobile|plan|data|rogers|bell|telus|fido|cost|price|bill|monthly|gigabyte|gb|5g|contract|device|roaming|international|minutes|discount|promotion|promo|deal|offer|upgrade|trade|account|delivery|shipping|fee|charge|carrier|apple|iphone|samsung|pixel|android)\b/i', $lowerQ)
        ) {
            return response()->json(['status' => 'ignored', 'message' => 'Filtered non-question or irrelevant utterance'], 200);
        }

        // Try to resolve script_id if omitted but campaign_id provided
        $scriptId = $validated['script_id'] ?? null;
        if (!$scriptId && !empty($validated['campaign_id'])) {
            $matchedScript = Script::where('name', 'like', '%' . $validated['campaign_id'] . '%')
                                   ->orWhere('company_name', 'like', '%' . $validated['campaign_id'] . '%')
                                   ->first();
            if ($matchedScript) {
                $scriptId = $matchedScript->id;
            }
        }

        // Fallback to primary active script if still empty
        if (!$scriptId) {
            $defaultScript = Script::where('is_active', true)->first();
            $scriptId = $defaultScript?->id;
        }

        // Find existing pending record for same question & script
        $existing = UnansweredQuestion::where('status', 'pending')
            ->where('normalized_question', $normalized)
            ->where('script_id', $scriptId)
            ->first();

        if ($existing) {
            $existing->increment('asked_count');
            $existing->update([
                'lead_phone' => $validated['lead_phone'] ?? $existing->lead_phone,
                'call_id' => $validated['call_id'] ?? $existing->call_id,
                'last_asked_at' => now(),
            ]);

            return response()->json([
                'status' => 'updated',
                'id' => $existing->id,
                'asked_count' => $existing->asked_count
            ], 200);
        }

        $newRecord = UnansweredQuestion::create([
            'script_id' => $scriptId,
            'campaign_id' => $validated['campaign_id'] ?? null,
            'lead_phone' => $validated['lead_phone'] ?? null,
            'call_id' => $validated['call_id'] ?? null,
            'question' => trim($validated['question']),
            'normalized_question' => $normalized,
            'asked_count' => 1,
            'status' => 'pending',
            'last_asked_at' => now(),
        ]);

        return response()->json([
            'status' => 'created',
            'id' => $newRecord->id,
            'asked_count' => 1
        ], 201);
    }

    public function convertToFaq(Request $request, UnansweredQuestion $unansweredQuestion)
    {
        $validated = $request->validate([
            'script_id' => 'required|exists:scripts,id',
            'triggers' => 'required|string',
            'answer' => 'required|string',
        ]);

        $script = Script::findOrFail($validated['script_id']);

        // Parse comma-separated triggers into an array
        $triggers = array_values(array_filter(array_map('trim', explode(',', $validated['triggers']))));
        if (empty($triggers)) {
            $triggers = [trim($unansweredQuestion->question)];
        }

        $currentFaqs = is_array($script->faqs) ? $script->faqs : [];

        // Append new FAQ entry
        $currentFaqs[] = [
            'question' => $triggers[0] ?? $unansweredQuestion->question,
            'triggers' => $triggers,
            'answer' => trim($validated['answer']),
        ];

        $script->update(['faqs' => $currentFaqs]);

        $unansweredQuestion->update([
            'script_id' => $script->id,
            'status' => 'answered',
            'approved_answer' => trim($validated['answer']),
        ]);

        return redirect()->back()->with('success', "Question successfully converted into campaign FAQ for '{$script->name}'!");
    }

    public function dismiss(UnansweredQuestion $unansweredQuestion)
    {
        $unansweredQuestion->update(['status' => 'dismissed']);
        return redirect()->back()->with('info', 'Question dismissed.');
    }

    public function reopen(UnansweredQuestion $unansweredQuestion)
    {
        $unansweredQuestion->update(['status' => 'pending']);
        return redirect()->back()->with('info', 'Question returned to pending queue.');
    }

    public function destroy(UnansweredQuestion $unansweredQuestion)
    {
        $unansweredQuestion->delete();
        return redirect()->back()->with('info', 'Question deleted.');
    }
}

