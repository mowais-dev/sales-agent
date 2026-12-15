<?php

namespace App\Http\Controllers;

use Illuminate\Http\Request;
use App\Models\Script;
use App\Models\ScriptTask;

class ScriptController extends Controller
{
    public function index()
    {
        $scripts = Script::withCount(['tasks', 'bots'])->latest()->get();
        return view('scripts.index', ['scripts' => $scripts]);
    }

    public function create()
    {
        return view('scripts.create');
    }

    public function store(Request $request)
    {
        $validated = $request->validate([
            'name' => 'required|string|max:255',
            'company_name' => 'required|string|max:100',
            'greeting' => 'required|string',
            'pitch' => 'required|string',
            'system_prompt' => 'nullable|string',
            'faqs_json' => 'nullable|string',
            'faqs' => 'nullable|array',
            'faqs.*.question' => 'nullable|string',
            'faqs.*.triggers' => 'nullable|string',
            'faqs.*.answer' => 'nullable|string',
            'tasks' => 'nullable|array',
            'tasks.*.goal_name' => 'required|string|max:100',
            'tasks.*.slot_key' => 'nullable|string|max:50',
            'tasks.*.instruction' => 'nullable|string',
        ]);

        $faqs = $this->parseFaqs($request, $validated['faqs_json'] ?? null);

        $script = Script::create([
            'name' => $validated['name'],
            'company_name' => $validated['company_name'],
            'greeting' => $validated['greeting'],
            'pitch' => $validated['pitch'],
            'system_prompt' => $validated['system_prompt'] ?? null,
            'faqs' => $faqs,
            'is_active' => true,
        ]);

        if (!empty($validated['tasks'])) {
            foreach ($validated['tasks'] as $index => $taskData) {
                if (!empty($taskData['goal_name'])) {
                    ScriptTask::create([
                        'script_id' => $script->id,
                        'step_order' => $index + 1,
                        'goal_name' => $taskData['goal_name'],
                        'slot_key' => $taskData['slot_key'] ?? null,
                        'instruction' => $taskData['instruction'] ?? null,
                    ]);
                }
            }
        }

        return redirect()->route('scripts.index')
            ->with('success', "Script '{$script->name}' created successfully with " . count($validated['tasks'] ?? []) . " tasks!");
    }

    public function edit(Script $script)
    {
        $script->load('tasks');
        return view('scripts.edit', ['script' => $script]);
    }

    public function update(Request $request, Script $script)
    {
        $validated = $request->validate([
            'name' => 'required|string|max:255',
            'company_name' => 'required|string|max:100',
            'greeting' => 'required|string',
            'pitch' => 'required|string',
            'system_prompt' => 'nullable|string',
            'faqs_json' => 'nullable|string',
            'faqs' => 'nullable|array',
            'faqs.*.question' => 'nullable|string',
            'faqs.*.triggers' => 'nullable|string',
            'faqs.*.answer' => 'nullable|string',
            'tasks' => 'nullable|array',
            'tasks.*.goal_name' => 'required|string|max:100',
            'tasks.*.slot_key' => 'nullable|string|max:50',
            'tasks.*.instruction' => 'nullable|string',
        ]);

        $faqs = $this->parseFaqs($request, $validated['faqs_json'] ?? null);

        $script->update([
            'name' => $validated['name'],
            'company_name' => $validated['company_name'],
            'greeting' => $validated['greeting'],
            'pitch' => $validated['pitch'],
            'system_prompt' => array_key_exists('system_prompt', $validated) ? $validated['system_prompt'] : $script->system_prompt,
            'faqs' => $faqs,
        ]);

        // Replace tasks with updated list
        $script->tasks()->delete();
        if (!empty($validated['tasks'])) {
            foreach ($validated['tasks'] as $index => $taskData) {
                if (!empty($taskData['goal_name'])) {
                    ScriptTask::create([
                        'script_id' => $script->id,
                        'step_order' => $index + 1,
                        'goal_name' => $taskData['goal_name'],
                        'slot_key' => $taskData['slot_key'] ?? null,
                        'instruction' => $taskData['instruction'] ?? null,
                    ]);
                }
            }
        }

        return redirect()->route('scripts.index')
            ->with('success', "Script '{$script->name}' updated successfully!");
    }

    public function destroy(Script $script)
    {
        $name = $script->name;
        $script->delete();

        return redirect()->route('scripts.index')
            ->with('success', "Script '{$name}' deleted successfully!");
    }

    /**
     * Parses FAQs from form repeater or raw JSON input into standardized array:
     * [
     *   ['question' => '...', 'triggers' => ['...'], 'answer' => '...']
     * ]
     */
    protected function parseFaqs(Request $request, ?string $rawJson = null): ?array
    {
        if ($request->has('faqs') && is_array($request->input('faqs'))) {
            $parsed = [];
            foreach ($request->input('faqs') as $item) {
                $question = trim($item['question'] ?? '');
                $answer = trim($item['answer'] ?? '');
                $rawTriggers = trim($item['triggers'] ?? '');

                if (!empty($answer) && (!empty($question) || !empty($rawTriggers))) {
                    $sourceText = !empty($rawTriggers) ? $rawTriggers : $question;
                    $triggers = array_values(array_unique(array_filter(array_map('trim', preg_split('/[,;\n]+/', $sourceText)))));
                    $parsed[] = [
                        'question' => $question ?: ($triggers[0] ?? ''),
                        'triggers' => $triggers,
                        'answer' => $answer,
                    ];
                }
            }
            return !empty($parsed) ? $parsed : null;
        }

        if (!empty($rawJson)) {
            $decoded = json_decode($rawJson, true);
            if (is_array($decoded)) {
                return $decoded;
            }
        }

        return null;
    }
}
