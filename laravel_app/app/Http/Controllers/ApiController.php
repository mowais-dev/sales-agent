<?php

namespace App\Http\Controllers;

use Illuminate\Http\Request;
use Illuminate\Http\JsonResponse;
use App\Models\Bot;
use App\Models\Script;
use App\Models\Call;
use App\Models\CallTranscript;
use App\Models\CampaignPrompt;
use App\Models\KnowledgeBase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

class ApiController extends Controller
{
    /**
     * GET /api/bots/{bot_code}
     * Fetches complete runtime bundle for a specific bot by 6-digit code.
     * Pre-loaded into Python memory before call execution.
     */
    public function getBotConfig(string $botCode): JsonResponse
    {
        $bot = Bot::with(['script.tasks'])->where('bot_code', $botCode)->first();

        if (!$bot) {
            return response()->json([
                'status' => 'error',
                'message' => "Bot with 6-digit ID '{$botCode}' not found",
            ], 404);
        }

        $script = $bot->script;
        $tasks = $script ? $script->tasks->map(function ($t) {
            return [
                'step_order' => $t->step_order,
                'goal_name' => $t->goal_name,
                'slot_key' => $t->slot_key,
                'instruction' => $t->instruction,
            ];
        }) : [];

        $company = $script ? $script->company_name : 'Rogers';
        $hqMap = [
            'Rogers' => 'the headquarters of Rogers at 333 Bloor Street East in Toronto, Ontario, M4W 1G9, Canada',
            'Bell' => 'the headquarters of Bell at 1 Carrefour Alexander-Graham-Bell in Verdun, Quebec, H3E 3B3, Canada',
            'Telus' => 'the headquarters of Telus at 510 West Georgia Street, 7th Floor in Vancouver, British Columbia, V6B 0M3, Canada',
        ];
        $partnerMap = [
            'Rogers' => 'Rogers and Fido',
            'Bell' => 'Bell and Virgin',
            'Telus' => 'Telus and Koodo',
        ];
        $hqAddress = $hqMap[$company] ?? $hqMap['Rogers'];
        $partnerName = $partnerMap[$company] ?? $partnerMap['Rogers'];

        $scriptFaqs = $script->faqs ?? [];
        $existingNorm = [];
        foreach ($scriptFaqs as $sf) {
            $existingNorm[] = preg_replace('/[^a-z0-9]/', '', strtolower($sf['question'] ?? ''));
        }

        $mergedFaqs = array_map(function($sf) {
            if (isset($sf['answer'])) {
                $sf['answer'] = preg_replace('/\.?\s*which phone brand do you normally prefer.*$/i', '.', $sf['answer']);
            }
            return $sf;
        }, $scriptFaqs);

        foreach (KnowledgeBase::all() as $kb) {
            $rawAns = $kb->answer ?? '';
            // Skip garbled copy-paste duplicate rows containing multiple caller/agent turns in one answer
            if (str_contains($rawAns, "No, I don't want to keep that cellphone") || str_contains(strtolower($kb->question), 'what if i am moving out of canada')) {
                continue;
            }
            $qNorm = preg_replace('/[^a-z0-9]/', '', strtolower($kb->question));
            $isDup = false;
            foreach ($existingNorm as $ex) {
                if ($qNorm === $ex || (strlen($qNorm) > 15 && str_contains($ex, $qNorm)) || (strlen($ex) > 15 && str_contains($qNorm, $ex))) {
                    $isDup = true;
                    break;
                }
            }
            if ($isDup) {
                continue;
            }

            if (str_contains(strtolower($kb->question), 'where are you located')) {
                $cleanAns = "We are located at {$hqAddress}. But for this promotion, I am calling you directly from our promotions department.";
            } elseif (str_contains(strtolower($rawAns), 'rogers') && str_contains(strtolower($rawAns), 'telus')) {
                $cleanAns = str_replace(['{company_name}', '{bot_name}'], [$company, $bot->name], $rawAns);
            } else {
                $cleanAns = preg_replace('/telus\s+and\s+koodo/i', $partnerName, $rawAns);
                $cleanAns = preg_replace('/telus/i', $company, $cleanAns);
                $cleanAns = str_replace(['{company_name}', '{bot_name}'], [$company, $bot->name], $cleanAns);
            }

            $cleanAns = preg_replace('/\.?\s*which phone brand do you normally prefer.*$/i', '.', $cleanAns);

            $mergedFaqs[] = [
                'question' => $kb->question,
                'triggers' => [strtolower(trim($kb->question, '?." '))],
                'answer' => $cleanAns,
                'category' => $kb->category ?? 'General',
            ];
            $existingNorm[] = $qNorm;
        }

        return response()->json([
            'status' => 'success',
            'bot' => [
                'id' => $bot->id,
                'bot_code' => $bot->bot_code,
                'name' => $bot->name,
                'voice_persona' => $bot->voice_persona,
                'status' => $bot->effective_status,
            ],
            'script' => $script ? [
                'id' => $script->id,
                'name' => $script->name,
                'company_name' => $script->company_name,
                'greeting' => str_replace('{bot_name}', $bot->name, str_replace('{company_name}', $script->company_name, $script->greeting ?? '')),
                'pitch' => str_replace('{bot_name}', $bot->name, str_replace('{company_name}', $script->company_name, $script->pitch ?? '')),
                'system_prompt' => str_replace('{bot_name}', $bot->name, str_replace('{company_name}', $script->company_name, $script->system_prompt ?? '')),
                'faqs' => $mergedFaqs,
                'tasks' => $tasks,
            ] : null,
        ]);
    }

    /**
     * POST /api/bots/{bot_code}/heartbeat
     * Receives heartbeat from Python edge instance.
     * Keeps online status fresh and optionally updates live turn/lead data for spectator view.
     */
    public function botHeartbeat(string $botCode, Request $request): JsonResponse
    {
        $bot = Bot::where('bot_code', $botCode)->first();

        if (!$bot) {
            return response()->json([
                'status' => 'error',
                'message' => 'Bot not found',
            ], 404);
        }

        $status = $request->input('status', 'online'); // 'online' or 'on_call'
        $bot->last_heartbeat_at = now();
        $bot->status = $status;

        if ($status === 'on_call') {
            if ($request->has('current_call_uuid')) {
                $bot->current_call_uuid = $request->input('current_call_uuid');
            }
            if ($request->has('live_lead_data')) {
                $bot->live_lead_data = $request->input('live_lead_data');
            }
            if ($request->has('live_transcripts')) {
                $bot->live_transcripts = $request->input('live_transcripts');
            }
        } else {
            // Bot is idle/online: clean buffer completely so spectator never shows old calls
            $bot->current_call_uuid = null;
            $bot->live_transcripts = [];
            $bot->live_lead_data = null;
        }

        $bot->save();

        return response()->json([
            'status' => 'success',
            'bot_code' => $bot->bot_code,
            'effective_status' => $bot->effective_status,
        ]);
    }

    /**
     * GET /api/bots/{bot_code}/live
     * Returns live call spectator data for the supervisor view.
     */
    public function getBotLiveState(string $botCode): JsonResponse
    {
        $bot = Bot::with('script')->where('bot_code', $botCode)->first();

        if (!$bot) {
            return response()->json(['status' => 'error', 'message' => 'Bot not found'], 404);
        }

        return response()->json([
            'status' => 'success',
            'bot_code' => $bot->bot_code,
            'name' => $bot->name,
            'effective_status' => $bot->effective_status,
            'current_call_uuid' => $bot->current_call_uuid,
            'last_heartbeat' => $bot->last_heartbeat_at?->diffForHumans(),
            'live_lead_data' => $bot->effective_status === 'on_call' ? ($bot->live_lead_data ?? []) : [],
            'live_transcripts' => $bot->effective_status === 'on_call' ? ($bot->live_transcripts ?? []) : [],
        ]);
    }

    /**
     * Legacy Fallback: GET /api/agent/prompt
     */
    public function getPrompt(Request $request): JsonResponse
    {
        $campaign = CampaignPrompt::getActive();

        if (!$campaign) {
            return response()->json([
                'status' => 'error',
                'message' => 'No active campaign found',
            ], 404);
        }

        return response()->json([
            'status' => 'success',
            'campaign_id' => $campaign->id,
            'campaign_name' => $campaign->campaign_name,
            'bot_name' => $campaign->bot_name,
            'company_name' => $campaign->company_name,
            'system_prompt' => $campaign->system_prompt,
            'temperature' => (float) $campaign->temperature,
            'max_tokens' => (int) $campaign->max_tokens,
            'version' => (int) $campaign->version,
            'updated_at' => $campaign->updated_at->toIso8601String(),
        ]);
    }

    /**
     * POST /api/calls/transcript
     * Ingests completed call sessions and turn-by-turn transcripts.
     */
    public function saveTranscript(Request $request): JsonResponse
    {
        $validated = $request->validate([
            'bot_code' => 'nullable|string',
            'call_uuid' => 'nullable|string',
            'campaign_id' => 'nullable|integer',
            'agent_name' => 'nullable|string',
            'dialer_source' => 'nullable|string',
            'started_at' => 'nullable|date',
            'ended_at' => 'nullable|date',
            'duration_seconds' => 'nullable|integer',
            'status' => 'nullable|string',
            'disposition' => 'nullable|string',
            'lead_data' => 'nullable|array',
            'transcript' => 'nullable|array',
        ]);

        $callUuid = $validated['call_uuid'] ?? ('call_' . date('Ymd_His') . '_' . Str::random(6));
        $bot = null;
        if (!empty($validated['bot_code'])) {
            $bot = Bot::where('bot_code', $validated['bot_code'])->first();
        }

        DB::beginTransaction();
        try {
            $call = Call::create([
                'call_uuid' => $callUuid,
                'bot_id' => $bot?->id,
                'campaign_id' => $validated['campaign_id'] ?? null,
                'agent_name' => $bot?->name ?? ($validated['agent_name'] ?? 'Jenny'),
                'dialer_source' => $validated['dialer_source'] ?? 'Browser_Dialer',
                'started_at' => $validated['started_at'] ?? now()->subSeconds($validated['duration_seconds'] ?? 0),
                'ended_at' => $validated['ended_at'] ?? now(),
                'duration_seconds' => $validated['duration_seconds'] ?? 0,
                'status' => $validated['status'] ?? 'completed',
                'disposition' => $validated['disposition'] ?? null,
                'lead_data' => $validated['lead_data'] ?? null,
                'total_turns' => count($validated['transcript'] ?? []),
            ]);

            if (!empty($validated['transcript'])) {
                foreach ($validated['transcript'] as $index => $item) {
                    $rawLat = $item['latency_ms'] ?? ($item['latency'] ?? null);
                    $cleanLat = null;
                    if (is_numeric($rawLat)) {
                        $cleanLat = (int)$rawLat;
                    } elseif (is_string($rawLat) && preg_match('/\d+/', $rawLat, $matches)) {
                        $cleanLat = (int)$matches[0];
                    }

                    $speaker = strtolower(trim($item['speaker'] ?? 'bot'));
                    if (!in_array($speaker, ['bot', 'user', 'system'])) {
                        $speaker = 'bot';
                    }

                    CallTranscript::create([
                        'call_id' => $call->id,
                        'turn_order' => $item['turn'] ?? ($item['turn_order'] ?? ($index + 1)),
                        'speaker' => $speaker,
                        'message' => $item['text'] ?? ($item['message'] ?? ''),
                        'latency_ms' => $cleanLat,
                    ]);
                }
            }

            // Update Bot Call and Lead counters
            if ($bot) {
                $bot->increment('total_calls_count');
                $isLead = !empty($validated['lead_data']['confirmed']) || !empty($validated['lead_data']['device']);
                if ($isLead) {
                    $bot->increment('total_leads_count');
                }
                $bot->status = 'online';
                $bot->current_call_uuid = null;
                $bot->live_transcripts = [];
                $bot->live_lead_data = null;
                $bot->save();
            }

            DB::commit();

            // Auto-audit call transcript for unhandled questions
            try {
                app(\App\Services\CallAuditService::class)->auditCall($call);
            } catch (\Exception $auditEx) {
                \Illuminate\Support\Facades\Log::warning("Auto-audit error for Call #{$call->id}: " . $auditEx->getMessage());
            }

            return response()->json([
                'status' => 'success',
                'message' => 'Call transcript saved successfully',
                'call_id' => $call->id,
                'call_uuid' => $call->call_uuid,
            ], 201);
        } catch (\Exception $e) {
            DB::rollBack();
            return response()->json([
                'status' => 'error',
                'message' => 'Failed to save transcript: ' . $e->getMessage(),
            ], 500);
        }
    }

    /**
     * POST /api/callbacks
     * Ingests scheduled customer callback requests and optionally notifies Teams.
     */
    public function saveCallback(Request $request): JsonResponse
    {
        $validated = $request->validate([
            'call_id' => 'nullable|integer',
            'phone_number' => 'required|string|max:50',
            'customer_name' => 'nullable|string|max:100',
            'campaign_name' => 'nullable|string|max:255',
            'bot_name' => 'nullable|string|max:100',
            'bot_code' => 'nullable|string|max:20',
            'callback_time_slot' => 'nullable|string|max:255',
            'customer_request' => 'nullable|string',
            'notes' => 'nullable|string',
        ]);

        $callback = \App\Models\Callback::create([
            'call_id' => $validated['call_id'] ?? null,
            'phone_number' => $validated['phone_number'],
            'customer_name' => $validated['customer_name'] ?? 'Customer',
            'campaign_name' => $validated['campaign_name'] ?? 'Rogers Campaign',
            'bot_name' => $validated['bot_name'] ?? 'Sarah',
            'bot_code' => $validated['bot_code'] ?? null,
            'callback_time_slot' => $validated['callback_time_slot'] ?? 'Later',
            'customer_request' => $validated['customer_request'] ?? null,
            'agent_notes' => $validated['notes'] ?? null,
            'status' => 'pending',
        ]);

        // Optional Microsoft Teams Webhook Notification
        $teamsWebhook = env('TEAMS_WEBHOOK_URL');
        if ($teamsWebhook) {
            try {
                \Illuminate\Support\Facades\Http::timeout(3)->post($teamsWebhook, [
                    '@type' => 'MessageCard',
                    '@context' => 'http://schema.org/extensions',
                    'themeColor' => 'E31837',
                    'summary' => "New Callback Scheduled: {$callback->phone_number}",
                    'sections' => [
                        [
                            'activityTitle' => "📞 New Callback Scheduled ({$callback->campaign_name})",
                            'activitySubtitle' => "Scheduled by AI Bot {$callback->bot_name}",
                            'facts' => [
                                ['name' => 'Customer Phone', 'value' => $callback->phone_number],
                                ['name' => 'Customer Name', 'value' => $callback->customer_name ?? 'N/A'],
                                ['name' => 'Requested Time', 'value' => $callback->callback_time_slot],
                                ['name' => 'Customer Said', 'value' => $callback->customer_request ?? 'Call back later'],
                            ],
                            'markdown' => true,
                        ],
                    ],
                ]);
            } catch (\Exception $e) {
                \Illuminate\Support\Facades\Log::warning("Teams webhook notification failed: " . $e->getMessage());
            }
        }

        return response()->json([
            'status' => 'success',
            'message' => 'Callback recorded successfully',
            'callback_id' => $callback->id,
            'data' => $callback,
        ], 201);
    }
}
