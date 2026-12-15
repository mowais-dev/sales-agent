<?php

namespace App\Services;

use App\Models\Call;
use App\Models\Script;
use App\Models\CampaignPrompt;
use App\Models\UnansweredQuestion;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;

class CallAuditService
{
    protected string $llmUrl;
    protected string $model;

    public function __construct()
    {
        $this->llmUrl = env('VLLM_URL', 'http://127.0.0.1:8000/v1/chat/completions');
        $this->model = env('VLLM_MODEL', 'qwen-llm');
    }

    /**
     * Audits a single call to detect and record genuine unanswered customer questions.
     *
     * @param Call $call
     * @return array
     */
    public function auditCall(Call $call): array
    {
        // Ensure transcripts are loaded
        if (!$call->relationLoaded('transcripts')) {
            $call->load('transcripts');
        }

        $transcripts = $call->transcripts;
        if ($transcripts->isEmpty()) {
            $call->update([
                'audit_status' => 'no_questions',
                'unanswered_count' => 0,
                'audited_at' => now(),
                'audit_notes' => 'No transcripts recorded for this call.',
            ]);

            return [
                'call_id' => $call->id,
                'status' => 'no_questions',
                'questions_found' => [],
                'message' => 'No transcripts to audit',
            ];
        }

        // Format conversation transcript
        $dialogLines = [];
        $hasCustomerTurns = false;
        foreach ($transcripts as $t) {
            $speaker = strtolower($t->speaker) === 'bot' ? 'Agent' : 'Customer';
            if ($speaker === 'Customer') {
                $hasCustomerTurns = true;
            }
            $dialogLines[] = "{$speaker}: {$t->message}";
        }

        // If customer never spoke (e.g. dead air / dropped immediately)
        if (!$hasCustomerTurns) {
            $call->update([
                'audit_status' => 'no_questions',
                'unanswered_count' => 0,
                'audited_at' => now(),
                'audit_notes' => 'Customer did not speak during this call.',
            ]);

            return [
                'call_id' => $call->id,
                'status' => 'no_questions',
                'questions_found' => [],
                'message' => 'Customer never spoke',
            ];
        }

        $formattedDialog = implode("\n", $dialogLines);

        // Fetch campaign knowledge
        $script = null;
        if ($call->campaign_id) {
            $script = Script::find($call->campaign_id);
        }
        if (!$script) {
            $script = Script::where('is_active', true)->first();
        }

        $faqSummary = "";
        if ($script && is_array($script->faqs)) {
            $faqItems = [];
            foreach (array_slice($script->faqs, 0, 15) as $faq) {
                $q = $faq['question'] ?? ($faq['triggers'][0] ?? '');
                $a = $faq['answer'] ?? '';
                if ($q && $a) {
                    $faqItems[] = "- Q: {$q} | A: {$a}";
                }
            }
            if (!empty($faqItems)) {
                $faqSummary = "\nExisting Campaign FAQs:\n" . implode("\n", $faqItems);
            }
        }

        $systemPrompt = <<<PROMPT
You are a Quality Assurance Auditor for a telecom sales call reviewing a call transcript between a Sales Agent and a Customer.

Standard Offer & Policies:
- Promotion: $50/month ($30 phone + $20 plan), 250GB 5G data, unlimited talk & text Canada/USA/Mexico, 1000 intl mins, $0 down today, $0 activation fee.
- Phones: iPhone 18 Pro/Pro Max, Samsung S26 Ultra/S25 Ultra/Z Fold, Google Pixel Pro. Standard 256GB sealed in box.
- Policies: 15-day refund guarantee with zero penalty, keep same number with no downtime, previous plan cancellation handled, 2-year financing then drops to plan price, free 2-3 day courier delivery.
- Carrier: Rogers & Fido family on nationwide network.
{$faqSummary}

Your Task:
Identify ANY customer questions or requests for information that:
1. Were genuinely UNANSWERED or where the agent gave an evasive, incorrect, or off-topic non-answer.
2. Asked about new topics, features, or policies NOT covered in the knowledge base.

CRITICAL RULES:
- DO NOT extract objections, refusals, or reluctance (e.g. "I'm not interested", "Don't call me again", "Remove my number", "I already have a phone", "Stop calling"). These are customer OBJECTIONS, NOT unanswered questions!
- DO NOT extract pleasantries or greetings (e.g. "I am fine", "How are you", "Hello").
- DO NOT extract device or color selections (e.g. "I want Samsung", "Black color", "I'll go with Pixel").
- DO NOT extract questions that the agent answered accurately (e.g. if customer asked "Is there a refund policy?" and agent answered "Yes, 15-day money-back guarantee", DO NOT extract).
- ONLY extract genuine, clear customer inquiries that were left unresolved.

RESPONSE FORMAT:
You MUST respond ONLY with a valid JSON array of question strings.
Example: ["Can I deliver to a P.O. Box address?", "Is there a discount for adding 3 family lines?"]
If there are NO unanswered questions, respond with: []
PROMPT;

        $userPrompt = "Transcript:\n{$formattedDialog}\n\nRespond with ONLY the JSON array:";

        try {
            $content = $this->callAuditLlm($systemPrompt, $userPrompt);

            if ($content === null) {
                // Fall back gracefully to internal NLP rule-based transcript auditor
                $questions = $this->extractQuestionsRuleBased($transcripts, $script);
            } else {
                // Parse JSON array from LLM reply
                $questions = $this->parseQuestionsJson($content);
            }

            $savedQuestions = [];
            $leadPhone = $call->lead_data['phone'] ?? null;
            if (!$leadPhone && is_array($call->lead_data)) {
                $leadPhone = $call->lead_data['lead_phone'] ?? ($call->lead_data['phone_number'] ?? null);
            }

            foreach ($questions as $qText) {
                $qText = trim($qText);
                if (strlen($qText) < 8) {
                    continue;
                }

                $normalized = UnansweredQuestion::normalize($qText);
                if (empty($normalized)) {
                    continue;
                }

                // Check for duplicate in pending queue
                $existing = UnansweredQuestion::where('status', 'pending')
                    ->where('normalized_question', $normalized)
                    ->where('script_id', $script?->id)
                    ->first();

                if ($existing) {
                    $existing->increment('asked_count');
                    $existing->update([
                        'call_id' => $call->id,
                        'lead_phone' => $leadPhone ?: $existing->lead_phone,
                        'last_asked_at' => now(),
                    ]);
                    $savedQuestions[] = $existing->question;
                } else {
                    $newQ = UnansweredQuestion::create([
                        'script_id' => $script?->id,
                        'campaign_id' => $call->campaign_id ?: ($script?->name ?: 'Rogers Promotion'),
                        'lead_phone' => $leadPhone,
                        'call_id' => $call->id,
                        'question' => $qText,
                        'normalized_question' => $normalized,
                        'asked_count' => 1,
                        'status' => 'pending',
                        'last_asked_at' => now(),
                    ]);
                    $savedQuestions[] = $newQ->question;
                }
            }

            $count = count($savedQuestions);
            $newStatus = $count > 0 ? 'audited' : 'no_questions';

            $call->update([
                'audit_status' => $newStatus,
                'unanswered_count' => $count,
                'audited_at' => now(),
                'audit_notes' => $count > 0 ? "Found {$count} unanswered question(s): " . implode(' | ', $savedQuestions) : "Clean call: No unhandled questions detected.",
            ]);

            return [
                'call_id' => $call->id,
                'status' => $newStatus,
                'questions_found' => $savedQuestions,
                'count' => $count,
            ];
        } catch (\Exception $e) {
            Log::error("CallAuditService exception for Call #{$call->id}: " . $e->getMessage());
            return [
                'call_id' => $call->id,
                'status' => 'pending',
                'questions_found' => [],
                'error' => $e->getMessage(),
            ];
        }
    }

    /**
     * Audits up to $limit pending calls in batch.
     *
     * @param int $limit
     * @return array
     */
    public function auditPendingCalls(int $limit = 25): array
    {
        $pendingCalls = Call::where('audit_status', 'pending')
            ->has('transcripts')
            ->with('transcripts')
            ->orderBy('id', 'desc')
            ->take($limit)
            ->get();

        $auditedCount = 0;
        $totalQuestions = 0;
        $results = [];

        foreach ($pendingCalls as $call) {
            $res = $this->auditCall($call);
            if (($res['status'] ?? '') !== 'pending') {
                $auditedCount++;
                $totalQuestions += count($res['questions_found'] ?? []);
            }
            $results[] = $res;
        }

        return [
            'total_audited' => $auditedCount,
            'total_questions_found' => $totalQuestions,
            'remaining_pending' => Call::where('audit_status', 'pending')->count(),
            'results' => $results,
        ];
    }

    /**
     * Helper to safely extract a JSON array from LLM reply.
     */
    protected function parseQuestionsJson(string $raw): array
    {
        // Strip markdown codeblocks if present
        $clean = preg_replace('/^```(?:json)?\s*/i', '', $raw);
        $clean = preg_replace('/\s*```$/', '', $clean);
        $clean = trim($clean);

        // Try direct json decode
        $decoded = json_decode($clean, true);
        if (is_array($decoded)) {
            return array_values(array_filter($decoded, fn($item) => is_string($item) && strlen(trim($item)) > 0));
        }

        // Try extracting array between [ and ]
        if (preg_match('/\[\s*.*?\s*\]/s', $clean, $matches)) {
            $decoded = json_decode($matches[0], true);
            if (is_array($decoded)) {
                return array_values(array_filter($decoded, fn($item) => is_string($item) && strlen(trim($item)) > 0));
            }
        }

        return [];
    }

    /**
     * Executes the audit LLM call with seamless automatic fallback to OpenAI (gpt-4o-mini).
     */
    protected function callAuditLlm(string $systemPrompt, string $userPrompt): ?string
    {
        // 1. Try local/tunnel vLLM endpoint only if port is actually listening
        $parsedUrl = parse_url($this->llmUrl);
        $host = $parsedUrl['host'] ?? '127.0.0.1';
        $port = (int)($parsedUrl['port'] ?? 8000);
        $fp = @fsockopen($host, $port, $errno, $errstr, 0.05);

        if ($fp) {
            fclose($fp);
            try {
                $res = Http::timeout(5)->post($this->llmUrl, [
                    'model' => $this->model,
                    'messages' => [
                        ['role' => 'system', 'content' => $systemPrompt],
                        ['role' => 'user', 'content' => $userPrompt],
                    ],
                    'temperature' => 0.1,
                    'max_tokens' => 300,
                ]);

                if ($res->successful()) {
                    $content = trim($res->json('choices.0.message.content', ''));
                    if (!empty($content)) {
                        return $content;
                    }
                }
            } catch (\Throwable $e) {
                // vLLM request failed
            }
        }

        // 2. Fallback to OpenAI API (gpt-4o-mini)
        $openAiKey = env('OPENAI_API_KEY');
        if (!empty($openAiKey)) {
            try {
                $res = Http::withHeaders([
                    'Authorization' => 'Bearer ' . $openAiKey,
                ])->timeout(15)->post('https://api.openai.com/v1/chat/completions', [
                    'model' => 'gpt-4o-mini',
                    'messages' => [
                        ['role' => 'system', 'content' => $systemPrompt],
                        ['role' => 'user', 'content' => $userPrompt],
                    ],
                    'temperature' => 0.1,
                    'max_tokens' => 300,
                ]);

                if ($res->successful()) {
                    $content = trim($res->json('choices.0.message.content', ''));
                    if (!empty($content)) {
                        return $content;
                    }
                } else {
                    Log::warning("CallAuditService OpenAI fallback returned HTTP {$res->status()}: " . $res->body());
                }
            } catch (\Throwable $e) {
                Log::error("CallAuditService OpenAI fallback exception: " . $e->getMessage());
            }
        }

        return null;
    }

    /**
     * Fallback NLP rule-based auditor that detects genuine unhandled customer questions
     * when external LLMs are offline or exhausted.
     */
    protected function extractQuestionsRuleBased($transcripts, $script): array
    {
        $questions = [];
        $knownAnswers = [
            'refund' => ['15-day', 'money-back', 'guarantee'],
            'price' => ['50 dollars', '$50', '50 a month'],
            'cost' => ['50 dollars', '$50', '50 a month'],
            'data' => ['250', 'gigabyte', 'gigs'],
            'contract' => ['2-year', '24 months', 'two year'],
            'number' => ['keep your exact same', 'same number', 'transfer'],
            'delivery' => ['2-3', 'courier', 'shipping'],
            'color' => ['titanium', 'black', 'white', 'gray'],
            'human' => ['live representative', 'real person', 'absolutely'],
            'fido' => ['sister', 'family', 'network'],
        ];

        $ignoredPatterns = [
            '/^(?:hi|hello|hey|good\s+morning|good\s+afternoon|good\s+day)/i',
            '/^(?:how\s+are\s+you|how\'s\s+it\s+going|how\s+you\s+doing)/i',
            '/^(?:who\s+is\s+this|who\s+are\s+you|where\s+are\s+you\s+calling\s+from)/i',
            '/^(?:what\s+is\s+this\s+about|why\s+are\s+you\s+calling)/i',
            '/^(?:is\s+this\s+fido|is\s+it\s+fido|are\s+you\s+fido)/i',
            '/^(?:are\s+you\s+human|are\s+you\s+a\s+robot|are\s+you\s+ai|are\s+you\s+real)/i',
            '/^(?:where\s+(?:did|from)\s+you\s+get\s+my\s+number)/i',
            '/^(?:i\s+already\s+have|i\'m\s+not\s+interested|no\s+thanks|not\s+interested|remove\s+my\s+number|stop\s+calling)/i',
            '/^(?:yes|no|yeah|okay|ok|sure|fine|nope)\.?$/i',
        ];

        $transList = is_array($transcripts) ? $transcripts : $transcripts->all();
        $total = count($transList);

        for ($i = 0; $i < $total; $i++) {
            $t = $transList[$i];
            $speaker = strtolower($t->speaker ?? '');
            if ($speaker === 'bot' || $speaker === 'agent') {
                continue;
            }

            $msg = trim($t->message ?? '');
            if (strlen($msg) < 8) {
                continue;
            }

            // Check if ignored pattern (greeting / objection / identity)
            $isIgnored = false;
            foreach ($ignoredPatterns as $p) {
                if (preg_match($p, $msg)) {
                    $isIgnored = true;
                    break;
                }
            }
            if ($isIgnored) {
                continue;
            }

            // Check if sentence looks like a question
            $isQuestion = str_contains($msg, '?') || preg_match('/^(?:can|could|do|does|will|would|is|are|how|what|why|where|when|which|tell\s+me)\b/i', $msg);
            if (!$isQuestion) {
                continue;
            }

            // Check next bot response
            $botReply = '';
            if ($i + 1 < $total) {
                $next = $transList[$i + 1];
                if (strtolower($next->speaker ?? '') === 'bot') {
                    $botReply = strtolower($next->message ?? '');
                }
            }

            // If question was answered by standard knowledge, skip
            $msgLower = strtolower($msg);
            $wasAnswered = false;
            foreach ($knownAnswers as $kw => $ansList) {
                if (str_contains($msgLower, $kw)) {
                    foreach ($ansList as $ans) {
                        if (str_contains($botReply, strtolower($ans))) {
                            $wasAnswered = true;
                            break 2;
                        }
                    }
                }
            }

            if (!$wasAnswered) {
                $cleanQ = rtrim($msg, ' .') . '?';
                $questions[] = $cleanQ;
            }
        }

        return array_values(array_unique($questions));
    }
}
