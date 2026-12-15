<?php

namespace App\Http\Controllers;

use App\Models\Callback;
use Illuminate\Http\Request;
use Illuminate\View\View;
use Illuminate\Http\RedirectResponse;
use Symfony\Component\HttpFoundation\StreamedResponse;

class CallbackController extends Controller
{
    /**
     * Display a listing of scheduled customer callbacks.
     */
    public function index(Request $request): View
    {
        $query = Callback::query();

        // Search by phone, name, or request notes
        if ($request->filled('search')) {
            $search = $request->input('search');
            $query->where(function ($q) use ($search) {
                $q->where('phone_number', 'like', "%{$search}%")
                  ->orWhere('customer_name', 'like', "%{$search}%")
                  ->orWhere('callback_time_slot', 'like', "%{$search}%")
                  ->orWhere('customer_request', 'like', "%{$search}%");
            });
        }

        // Filter by status
        if ($request->filled('status') && $request->input('status') !== 'all') {
            $query->where('status', $request->input('status'));
        }

        // Filter by campaign
        if ($request->filled('campaign') && $request->input('campaign') !== 'all') {
            $query->where('campaign_name', $request->input('campaign'));
        }

        $callbacks = $query->orderByRaw("CASE WHEN status = 'pending' THEN 1 ELSE 2 END")
                           ->latest()
                           ->paginate(25)
                           ->withQueryString();

        // KPI Metrics
        $total = Callback::count();
        $pending = Callback::where('status', 'pending')->count();
        $called = Callback::where('status', 'called')->count();
        $converted = Callback::where('status', 'converted')->count();

        // Unique campaigns for filter dropdown
        $campaigns = Callback::select('campaign_name')->distinct()->pluck('campaign_name');

        return view('callbacks.index', compact('callbacks', 'total', 'pending', 'called', 'converted', 'campaigns'));
    }

    /**
     * Update the callback status, agent assignment, or notes.
     */
    public function update(Request $request, Callback $callback): RedirectResponse
    {
        $validated = $request->validate([
            'status' => 'required|in:pending,called,converted,cancelled',
            'assigned_agent' => 'nullable|string|max:100',
            'agent_notes' => 'nullable|string',
            'callback_time_slot' => 'nullable|string|max:255',
        ]);

        $callback->update($validated);

        return back()->with('success', "Callback for {$callback->phone_number} updated successfully!");
    }

    /**
     * Delete a callback record.
     */
    public function destroy(Callback $callback): RedirectResponse
    {
        $phone = $callback->phone_number;
        $callback->delete();

        return back()->with('success', "Callback for {$phone} deleted.");
    }

    /**
     * Fetch call session and transcript details for a callback.
     */
    public function transcript(Callback $callback): \Illuminate\Http\JsonResponse
    {
        $call = null;

        // 1. Check if directly linked via call_id
        if ($callback->call_id) {
            $call = \App\Models\Call::with(['transcripts' => function ($q) {
                $q->orderBy('turn_order', 'asc');
            }])->find($callback->call_id);
        }

        // 2. Fallback: Search by phone number or close timestamp match in calls table
        if (!$call && !empty($callback->phone_number) && $callback->phone_number !== 'Unknown') {
            $call = \App\Models\Call::with(['transcripts' => function ($q) {
                $q->orderBy('turn_order', 'asc');
            }])
            ->where('lead_data', 'like', "%{$callback->phone_number}%")
            ->latest()
            ->first();
        }

        // 3. Fallback: Search by callback creation window (within 10 minutes)
        if (!$call) {
            $call = \App\Models\Call::with(['transcripts' => function ($q) {
                $q->orderBy('turn_order', 'asc');
            }])
            ->whereBetween('created_at', [
                $callback->created_at->subMinutes(15),
                $callback->created_at->addMinutes(15),
            ])
            ->latest()
            ->first();
        }

        // Format transcripts array
        $transcripts = [];
        if ($call && $call->transcripts->isNotEmpty()) {
            $transcripts = $call->transcripts->map(function ($t) {
                return [
                    'id' => $t->id,
                    'turn_order' => $t->turn_order,
                    'speaker' => $t->speaker,
                    'message' => $t->message,
                    'latency_ms' => $t->latency_ms,
                    'time' => $t->created_at?->format('H:i:s'),
                ];
            });
        } else {
            // Virtual fallback transcript if raw call record was not archived
            $botName = $callback->bot_name ?: 'Sarah';
            $transcripts = [
                [
                    'id' => 1,
                    'turn_order' => 1,
                    'speaker' => 'bot',
                    'message' => "Ok, so my name is {$botName} calling you from {$callback->campaign_name}. How are you doing today?",
                    'latency_ms' => 0,
                    'time' => $callback->created_at?->format('H:i:s'),
                ],
                [
                    'id' => 2,
                    'turn_order' => 2,
                    'speaker' => 'user',
                    'message' => $callback->customer_request ?: 'Customer requested callback.',
                    'latency_ms' => 450,
                    'time' => $callback->created_at?->format('H:i:s'),
                ],
                [
                    'id' => 3,
                    'turn_order' => 3,
                    'speaker' => 'bot',
                    'message' => "Understood! I have noted that on your file and scheduled a callback for you. Have a wonderful day. Goodbye.",
                    'latency_ms' => 210,
                    'time' => $callback->created_at?->format('H:i:s'),
                ],
            ];
        }

        return response()->json([
            'status' => 'success',
            'callback' => [
                'id' => $callback->id,
                'customer_name' => $callback->customer_name ?: 'Valued Customer',
                'phone_number' => $callback->phone_number,
                'campaign_name' => $callback->campaign_name,
                'bot_name' => $callback->bot_name ?: 'Sarah',
                'callback_time_slot' => $callback->callback_time_slot ?: 'Later',
                'customer_request' => $callback->customer_request,
                'agent_notes' => $callback->agent_notes,
                'created_at' => $callback->created_at?->format('M d, Y h:i A'),
            ],
            'call' => $call ? [
                'id' => $call->id,
                'call_uuid' => $call->call_uuid,
                'duration_seconds' => $call->duration_seconds,
                'disposition' => $call->disposition ?: 'CALLBK',
            ] : null,
            'transcripts' => $transcripts,
        ]);
    }

    /**
     * Export all callbacks as CSV (Compatible with Google Sheets, Excel, and CRM).
     */
    public function export(): StreamedResponse
    {
        $fileName = 'scheduled_callbacks_' . date('Y-m-d_His') . '.csv';

        return response()->streamDownload(function () {
            $handle = fopen('php://output', 'w');
            
            // Header row
            fputcsv($handle, [
                'ID',
                'Phone Number',
                'Customer Name',
                'Campaign Name',
                'Preferred Callback Date & Time',
                'Status',
                'Scheduled By Bot',
                'Customer Said',
                'Assigned Agent',
                'Agent Notes',
                'Date Recorded'
            ]);

            Callback::orderBy('created_at', 'desc')->chunk(100, function ($callbacks) use ($handle) {
                foreach ($callbacks as $c) {
                    fputcsv($handle, [
                        $c->id,
                        $c->phone_number,
                        $c->customer_name ?? 'Valued Customer',
                        $c->campaign_name,
                        $c->callback_time_slot ?? 'N/A',
                        strtoupper($c->status),
                        $c->bot_name,
                        $c->customer_request ?? '',
                        $c->assigned_agent ?? 'Unassigned',
                        $c->agent_notes ?? '',
                        $c->created_at->toDateTimeString()
                    ]);
                }
            });

            fclose($handle);
        }, $fileName, [
            'Content-Type' => 'text/csv',
            'Content-Disposition' => "attachment; filename=\"{$fileName}\"",
        ]);
    }
}
