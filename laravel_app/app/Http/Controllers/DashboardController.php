<?php

namespace App\Http\Controllers;

use Illuminate\Http\Request;
use App\Models\Bot;
use App\Models\Script;
use App\Models\Call;
use App\Models\CallTranscript;
use App\Models\CampaignPrompt;

class DashboardController extends Controller
{
    public function index(Request $request)
    {
        $search = $request->query('search');

        // All Bots with effective live status
        $bots = Bot::with('script')->orderBy('name')->get();
        $onlineBotsCount = $bots->filter(fn($b) => $b->effective_status !== 'offline')->count();

        // Call Queries
        $callsQuery = Call::with(['transcripts', 'bot', 'campaign'])->orderBy('id', 'desc');

        if ($search) {
            $callsQuery->where(function ($q) use ($search) {
                $q->where('call_uuid', 'like', "%{$search}%")
                  ->orWhere('agent_name', 'like', "%{$search}%")
                  ->orWhere('dialer_source', 'like', "%{$search}%")
                  ->orWhereHas('transcripts', function ($sub) use ($search) {
                      $sub->where('message', 'like', "%{$search}%");
                  });
            });
        }

        $calls = $callsQuery->paginate(15);

        // Calculate KPI Metrics
        $totalCalls = Call::count();
        $totalLeads = Call::whereNotNull('lead_data')->count();
        $totalSeconds = Call::sum('duration_seconds');
        $totalMinutes = round($totalSeconds / 60, 1);
        $avgTurns = $totalCalls > 0 ? round(Call::avg('total_turns'), 1) : 0;
        
        $avgLatency = CallTranscript::where('speaker', 'bot')
            ->whereNotNull('latency_ms')
            ->avg('latency_ms');
        $avgLatency = $avgLatency ? round($avgLatency) : 110;

        return view('dashboard', [
            'bots' => $bots,
            'onlineBotsCount' => $onlineBotsCount,
            'personas' => Bot::personaList(),
            'calls' => $calls,
            'search' => $search,
            'totalCalls' => $totalCalls,
            'totalLeads' => $totalLeads,
            'totalMinutes' => $totalMinutes,
            'avgTurns' => $avgTurns,
            'avgLatency' => $avgLatency,
        ]);
    }

    public function showCall(Call $call)
    {
        $call->load(['transcripts', 'bot']);
        return response()->json($call);
    }
}
