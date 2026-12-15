<?php

namespace App\Http\Controllers;

use App\Models\KnowledgeBase;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;

class KnowledgeBaseController extends Controller
{
    /**
     * Display a listing of knowledge base questions and answers.
     */
    public function index(Request $request)
    {
        $search = $request->get('search');
        $category = $request->get('category');

        $query = KnowledgeBase::query();

        if (!empty($search)) {
            $query->where(function ($q) use ($search) {
                $q->where('question', 'like', "%{$search}%")
                  ->orWhere('answer', 'like', "%{$search}%");
            });
        }

        if (!empty($category) && $category !== 'all') {
            $query->where('category', $category);
        }

        $items = $query->orderByDesc('id')
                       ->paginate(25)
                       ->withQueryString();

        $totalCount = KnowledgeBase::count();
        $categories = KnowledgeBase::select('category')
            ->distinct()
            ->whereNotNull('category')
            ->pluck('category');

        return view('knowledge_base.index', compact('items', 'search', 'category', 'totalCount', 'categories'));
    }

    /**
     * Store a newly created question and answer.
     */
    public function store(Request $request)
    {
        $validated = $request->validate([
            'question' => 'required|string|min:3|max:2000',
            'answer'   => 'required|string|min:3|max:5000',
            'category' => 'nullable|string|max:100',
            'added_by' => 'nullable|string|max:100',
        ]);

        $addedBy = trim($validated['added_by'] ?? '') ?: (Auth::user()?->name ?? 'Team Member');

        KnowledgeBase::create([
            'question' => trim($validated['question']),
            'answer'   => trim($validated['answer']),
            'category' => trim($validated['category'] ?? 'General') ?: 'General',
            'added_by' => $addedBy,
        ]);

        return redirect()->route('knowledge-base.index')->with('success', 'Question & Answer added to Knowledge Base successfully!');
    }

    /**
     * Update an existing question and answer.
     */
    public function update(Request $request, KnowledgeBase $knowledgeBase)
    {
        $validated = $request->validate([
            'question' => 'required|string|min:3|max:2000',
            'answer'   => 'required|string|min:3|max:5000',
            'category' => 'nullable|string|max:100',
        ]);

        $knowledgeBase->update([
            'question' => trim($validated['question']),
            'answer'   => trim($validated['answer']),
            'category' => trim($validated['category'] ?? 'General') ?: 'General',
        ]);

        return redirect()->route('knowledge-base.index')->with('success', 'Question & Answer updated successfully!');
    }

    /**
     * Remove the specified question and answer.
     */
    public function destroy(KnowledgeBase $knowledgeBase)
    {
        $knowledgeBase->delete();

        return redirect()->route('knowledge-base.index')->with('success', 'Question & Answer deleted successfully!');
    }

    /**
     * Export all knowledge base records to CSV for backup/import.
     */
    public function exportCsv(Request $request)
    {
        $category = $request->get('category');
        $search = $request->get('search');

        $query = KnowledgeBase::query();

        if (!empty($search)) {
            $query->where(function ($q) use ($search) {
                $q->where('question', 'like', "%{$search}%")
                  ->orWhere('answer', 'like', "%{$search}%");
            });
        }

        if (!empty($category) && $category !== 'all') {
            $query->where('category', $category);
        }

        $items = $query->orderBy('id', 'asc')->get();

        $filename = "knowledge_base_" . date('Y-m-d_His') . ".csv";

        return response()->streamDownload(function () use ($items) {
            $file = fopen('php://output', 'w');
            // Write UTF-8 BOM for Excel compatibility
            fprintf($file, chr(0xEF).chr(0xBB).chr(0xBF));
            fputcsv($file, ['ID', 'Category', 'Question', 'Answer', 'Added By', 'Created At', 'Updated At']);

            foreach ($items as $item) {
                fputcsv($file, [
                    $item->id,
                    $item->category,
                    $item->question,
                    $item->answer,
                    $item->added_by ?: 'Team',
                    $item->created_at?->toDateTimeString(),
                    $item->updated_at?->toDateTimeString(),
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
}
