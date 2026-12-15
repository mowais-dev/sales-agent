@extends('layouts.app')

@section('title', 'Control Room — Live Online Bots & Call Center Dashboard')

@section('content')
<div x-data="{
    spectatorOpen: false,
    activeBotCode: '',
    botName: '',
    botStatus: '',
    callUuid: '',
    liveLead: {},
    liveTranscripts: [],
    pollTimer: null,
    
    openSpectator(code, name) {
        this.activeBotCode = code;
        this.botName = name;
        this.botStatus = 'connecting...';
        this.callUuid = 'Connecting...';
        this.liveLead = {};
        this.liveTranscripts = [];
        this.spectatorOpen = true;
        this.fetchLive();
        if (this.pollTimer) clearInterval(this.pollTimer);
        this.pollTimer = setInterval(() => this.fetchLive(), 1500);
    },
    
    closeSpectator() {
        this.spectatorOpen = false;
        if (this.pollTimer) clearInterval(this.pollTimer);
    },

    fetchLive() {
        if (!this.activeBotCode) return;
        fetch('/api/bots/' + this.activeBotCode + '/live')
            .then(res => res.json())
            .then(data => {
                if (data.status === 'success') {
                    this.botStatus = data.effective_status;
                    this.callUuid = data.current_call_uuid || (data.effective_status === 'on_call' ? 'Call in progress...' : 'Standby / Idle');
                    if (data.effective_status === 'on_call') {
                        this.liveLead = data.live_lead_data || {};
                        this.liveTranscripts = data.live_transcripts || [];
                    } else {
                        // When idle, ensure stale transcripts are cleared
                        this.liveLead = {};
                        this.liveTranscripts = [];
                    }
                }
            })
            .catch(() => {});
    }
}" class="space-y-8">

    <!-- Header Section -->
    <div class="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
            <h1 class="text-2xl md:text-3xl font-extrabold tracking-tight text-white flex items-center gap-3">
                Live Multi-Bot Control Room
                <span class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold {{ $onlineBotsCount > 0 ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' : 'bg-slate-700/30 text-slate-400 border border-slate-700/40' }}">
                    <span class="w-2 h-2 rounded-full {{ $onlineBotsCount > 0 ? 'bg-emerald-400 animate-ping' : 'bg-slate-500' }}"></span>
                    {{ $onlineBotsCount }} {{ Str::plural('Bot', $onlineBotsCount) }} Online
                </span>
            </h1>
            <p class="text-sm text-slate-400 mt-1 font-mono">Real-time status, speech activity, and campaign lead generation</p>
        </div>
        <div class="flex items-center gap-3">
            <a href="{{ route('bots.create') }}" class="px-4 py-2 rounded-xl bg-brand-600 hover:bg-brand-700 text-white text-xs font-bold transition-all shadow-lg shadow-brand-600/30 flex items-center gap-2">
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M12 4v16m8-8H4"></path></svg>
                Deploy New Bot
            </a>
        </div>
    </div>

    <!-- KPI Metric Cards -->
    <div class="grid grid-cols-2 md:grid-cols-4 gap-4 md:gap-6">
        <div class="glass-card p-5 rounded-2xl border border-white/5 relative overflow-hidden">
            <div class="absolute -right-4 -bottom-4 w-20 h-20 bg-emerald-500/10 rounded-full blur-2xl"></div>
            <p class="text-xs font-medium text-slate-400 uppercase tracking-wider">Online Voice Bots</p>
            <div class="flex items-baseline gap-2 mt-2">
                <span class="text-3xl font-extrabold text-white font-mono">{{ $onlineBotsCount }}</span>
                <span class="text-xs text-slate-400">/ {{ $bots->count() }} registered</span>
            </div>
            <div class="mt-3 flex items-center gap-2 text-[11px] text-emerald-400">
                <span class="w-1.5 h-1.5 rounded-full bg-emerald-400"></span>
                Heartbeat interval: 5 seconds
            </div>
        </div>

        <div class="glass-card p-5 rounded-2xl border border-white/5 relative overflow-hidden">
            <div class="absolute -right-4 -bottom-4 w-20 h-20 bg-brand-500/10 rounded-full blur-2xl"></div>
            <p class="text-xs font-medium text-slate-400 uppercase tracking-wider">Total Calls Handled</p>
            <div class="flex items-baseline gap-2 mt-2">
                <span class="text-3xl font-extrabold text-white font-mono">{{ number_format($totalCalls) }}</span>
                <span class="text-xs text-brand-400">sessions</span>
            </div>
            <div class="mt-3 flex items-center gap-2 text-[11px] text-slate-400 font-mono">
                Avg. {{ $avgTurns }} conversational turns
            </div>
        </div>

        <div class="glass-card p-5 rounded-2xl border border-white/5 relative overflow-hidden">
            <div class="absolute -right-4 -bottom-4 w-20 h-20 bg-amber-500/10 rounded-full blur-2xl"></div>
            <p class="text-xs font-medium text-slate-400 uppercase tracking-wider">Qualified Leads</p>
            <div class="flex items-baseline gap-2 mt-2">
                <span class="text-3xl font-extrabold text-white font-mono">{{ number_format($totalLeads) }}</span>
                <span class="text-xs text-amber-400">orders</span>
            </div>
            <div class="mt-3 flex items-center gap-2 text-[11px] text-amber-400/90 font-mono">
                Verified with complete shipping info
            </div>
        </div>

        <div class="glass-card p-5 rounded-2xl border border-white/5 relative overflow-hidden">
            <div class="absolute -right-4 -bottom-4 w-20 h-20 bg-indigo-500/10 rounded-full blur-2xl"></div>
            <p class="text-xs font-medium text-slate-400 uppercase tracking-wider">Total Airtime</p>
            <div class="flex items-baseline gap-2 mt-2">
                <span class="text-3xl font-extrabold text-white font-mono">{{ number_format($totalMinutes) }}</span>
                <span class="text-xs text-indigo-400">minutes</span>
            </div>
            <div class="mt-3 flex items-center gap-2 text-[11px] text-indigo-400/90 font-mono">
                Ultra-low latency: ~{{ $avgLatency }}ms
            </div>
        </div>
    </div>

    <!-- LIVE BOTS CONTROL TABLE -->
    <div class="glass-panel rounded-2xl p-6 border border-white/10 space-y-5">
        <div class="flex items-center justify-between">
            <div class="flex items-center gap-3">
                <div class="w-8 h-8 rounded-lg bg-emerald-500/10 flex items-center justify-center text-emerald-400 border border-emerald-500/20">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path></svg>
                </div>
                <div>
                    <h2 class="text-base font-bold text-white tracking-tight">Active Bots Fleet</h2>
                    <p class="text-xs text-slate-400">Copy the 6-digit ID into your Python engine to initialize any bot</p>
                </div>
            </div>
            <a href="{{ route('bots.index') }}" class="text-xs font-semibold text-brand-400 hover:text-brand-300 flex items-center gap-1 transition-colors">
                Manage All Bots &rarr;
            </a>
        </div>

        <div class="overflow-x-auto">
            <table class="w-full text-left text-xs">
                <thead>
                    <tr class="border-b border-white/10 text-slate-400 uppercase tracking-wider text-[11px] font-mono">
                        <th class="py-3 px-4">Bot Identity</th>
                        <th class="py-3 px-4">6-Digit Code</th>
                        <th class="py-3 px-4">Voice Persona</th>
                        <th class="py-3 px-4">Campaign Script</th>
                        <th class="py-3 px-4">Live Status</th>
                        <th class="py-3 px-4">Performance</th>
                        <th class="py-3 px-4 text-right">Actions</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-white/5">
                    @forelse($bots as $bot)
                        @php
                            $persona = $personas[$bot->voice_persona] ?? null;
                            $status = $bot->effective_status;
                        @endphp
                        <tr class="hover:bg-white/[0.02] transition-colors group">
                            <!-- Bot Identity -->
                            <td class="py-3.5 px-4 font-semibold text-white">
                                <div class="flex items-center gap-2.5">
                                    <div class="w-8 h-8 rounded-full bg-gradient-to-tr from-brand-600/30 to-indigo-600/30 border border-white/10 flex items-center justify-center font-bold text-white text-xs">
                                        {{ substr($bot->name, 0, 1) }}
                                    </div>
                                    <div>
                                        <div class="font-bold text-white">{{ $bot->name }}</div>
                                        <div class="text-[10px] text-slate-400 font-mono">Agent ID: #{{ $bot->id }}</div>
                                    </div>
                                </div>
                            </td>

                            <!-- 6-Digit Code -->
                            <td class="py-3.5 px-4 font-mono">
                                <button 
                                    id="btn-code-{{ $bot->id }}"
                                    onclick="copyToClipboard('{{ $bot->bot_code }}', 'btn-code-{{ $bot->id }}')" 
                                    title="Click to copy 6-digit code"
                                    class="px-2.5 py-1 rounded-md bg-dark-700/80 hover:bg-dark-600 border border-white/10 text-brand-300 font-bold tracking-widest text-xs flex items-center gap-1.5 transition-all group-hover:border-brand-500/40">
                                    <span>{{ $bot->bot_code }}</span>
                                    <svg class="w-3.5 h-3.5 text-slate-400 group-hover:text-brand-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 5H6a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2v-1M8 5a2 2 0 002 2h2a2 2 0 002-2M8 5a2 2 0 012-2h2a2 2 0 012 2m0 0h2a2 2 0 012 2v3m2 4H10m0 0l3-3m-3 3l3 3"></path></svg>
                                </button>
                            </td>

                            <!-- Voice Persona with Preview -->
                            <td class="py-3.5 px-4">
                                <div class="flex items-center gap-2">
                                    <span class="text-slate-300 font-medium">{{ $persona['name'] ?? $bot->voice_persona }}</span>
                                    @if($persona && !empty($persona['audio']))
                                        <button 
                                            id="preview-btn-{{ $bot->id }}"
                                            onclick="playPersonaPreview('{{ $persona['audio'] }}', 'preview-btn-{{ $bot->id }}')"
                                            class="persona-play-btn text-[10px] px-2 py-0.5 rounded bg-white/5 hover:bg-white/10 border border-white/10 text-slate-300 transition-colors">
                                            ▶️ Play
                                        </button>
                                    @endif
                                </div>
                            </td>

                            <!-- Assigned Script -->
                            <td class="py-3.5 px-4 text-slate-300 font-medium">
                                @if($bot->script)
                                    <span class="text-indigo-300">{{ $bot->script->name }}</span>
                                @else
                                    <span class="text-slate-500 italic">No script assigned</span>
                                @endif
                            </td>

                            <!-- Live Status Badge -->
                            <td class="py-3.5 px-4">
                                @if($status === 'on_call')
                                    <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-blue-500/10 text-blue-400 border border-blue-500/20 shadow-sm animate-pulse">
                                        <span class="w-1.5 h-1.5 rounded-full bg-blue-400"></span>
                                        ON CALL
                                    </span>
                                @elseif($status === 'online')
                                    <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 shadow-sm">
                                        <span class="w-1.5 h-1.5 rounded-full bg-emerald-400"></span>
                                        ONLINE (IDLE)
                                    </span>
                                @else
                                    <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-slate-700/30 text-slate-400 border border-slate-700/40">
                                        <span class="w-1.5 h-1.5 rounded-full bg-slate-500"></span>
                                        OFFLINE
                                    </span>
                                @endif
                            </td>

                            <!-- Performance Stats -->
                            <td class="py-3.5 px-4 font-mono text-[11px] text-slate-400">
                                <span class="text-white font-bold">{{ $bot->total_calls_count }}</span> calls / 
                                <span class="text-amber-400 font-bold">{{ $bot->total_leads_count }}</span> leads
                            </td>

                            <!-- Actions: Spectator & Edit -->
                            <td class="py-3.5 px-4 text-right">
                                <div class="flex items-center justify-end gap-2">
                                    <button 
                                        @click="openSpectator('{{ $bot->bot_code }}', '{{ $bot->name }}')"
                                        class="px-2.5 py-1 rounded bg-indigo-500/10 hover:bg-indigo-500/20 border border-indigo-500/20 text-indigo-300 font-semibold text-[11px] transition-all flex items-center gap-1">
                                        👁️ Spectate
                                    </button>
                                    <a href="{{ route('bots.edit', $bot) }}" class="p-1 rounded text-slate-400 hover:text-white transition-colors" title="Edit Bot">
                                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z"></path></svg>
                                    </a>
                                </div>
                            </td>
                        </tr>
                    @empty
                        <tr>
                            <td colspan="9" class="py-8 text-center text-slate-500">
                                No bots configured yet. <a href="{{ route('bots.create') }}" class="text-brand-400 underline font-semibold">Deploy your first bot</a>.
                            </td>
                        </tr>
                    @endforelse
                </tbody>
            </table>
        </div>
    </div>

    <!-- RECENT CALLS & VERIFIED LEADS TABLE -->
    <div class="glass-panel rounded-2xl p-6 border border-white/10 space-y-5">
        <div class="flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div>
                <h2 class="text-base font-bold text-white tracking-tight">Recent Calls & Ingested Leads</h2>
                <p class="text-xs text-slate-400">Complete turn-by-turn transcripts and verified customer delivery details</p>
            </div>
            <div class="flex items-center gap-3">
                <form action="{{ route('calls.audit-pending') }}" method="POST" class="inline">
                    @csrf
                    <button type="submit" class="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white text-xs font-bold transition-all shadow-md shadow-purple-500/20 active:scale-95" title="Audit pending call transcripts for unanswered questions">
                        <svg class="w-3.5 h-3.5 text-purple-200" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path></svg>
                        <span>Audit Calls</span>
                    </button>
                </form>
                <form method="GET" action="{{ route('dashboard') }}" class="relative w-full md:w-64">
                    <input 
                        type="text" 
                        name="search" 
                        value="{{ $search ?? '' }}" 
                        placeholder="Search UUID, Agent, Text..." 
                        class="w-full bg-dark-700/80 border border-white/10 rounded-xl px-4 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-brand-500 transition-colors"
                    />
                </form>
            </div>
        </div>

        <div class="overflow-x-auto">
            <table class="w-full text-left text-xs">
                <thead>
                    <tr class="border-b border-white/10 text-slate-400 uppercase tracking-wider text-[11px] font-mono">
                        <th class="py-3 px-4">Session UUID</th>
                        <th class="py-3 px-4">Agent Bot</th>
                        <th class="py-3 px-4">Duration</th>
                        <th class="py-3 px-4">Turns</th>
                        <th class="py-3 px-4">Call Disposition</th>
                        <th class="py-3 px-4">AI Audit</th>
                        <th class="py-3 px-4">Verified Lead Status</th>
                        <th class="py-3 px-4">Date & Time</th>
                        <th class="py-3 px-4 text-right">Details</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-white/5">
                    @forelse($calls as $call)
                        @php
                            $lead = $call->lead_data;
                            $hasLead = !empty($lead['device']) || !empty($lead['confirmed']);
                        @endphp
                        <tr class="hover:bg-white/[0.02] transition-colors">
                            <td class="py-3.5 px-4 font-mono font-medium text-slate-300">
                                {{ Str::limit($call->call_uuid, 20) }}
                            </td>
                            <td class="py-3.5 px-4 font-semibold text-white">
                                <span class="px-2 py-0.5 rounded bg-brand-500/10 text-brand-400 border border-brand-500/20 font-bold">
                                    {{ $call->bot?->name ?? $call->agent_name }}
                                </span>
                            </td>
                            <td class="py-3.5 px-4 font-mono text-slate-300">
                                {{ gmdate('i:s', $call->duration_seconds) }}
                            </td>
                            <td class="py-3.5 px-4 font-mono text-slate-300">
                                {{ $call->total_turns }} turns
                            </td>
                            <td class="py-3.5 px-4">
                                @php
                                    $dispo = $call->disposition ?: 'NI - Not Interested';
                                    $badgeClass = match(true) {
                                        str_contains($dispo, 'SALE') => 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20',
                                        str_contains($dispo, 'CALLBK') || str_contains($dispo, 'CALL BACK') => 'bg-cyan-500/10 text-cyan-400 border-cyan-500/20',
                                        str_contains($dispo, 'A -') || str_contains($dispo, 'Answering') => 'bg-purple-500/10 text-purple-400 border-purple-500/20',
                                        str_contains($dispo, 'DAIR') || str_contains($dispo, 'Dead') => 'bg-rose-500/10 text-rose-400 border-rose-500/20',
                                        default => 'bg-amber-500/10 text-amber-300 border-amber-500/20',
                                    };
                                @endphp
                                <span class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-bold border {{ $badgeClass }}">
                                    <span class="w-1.5 h-1.5 rounded-full bg-current"></span>
                                    {{ $dispo }}
                                </span>
                            </td>
                            <!-- AI Audit Status -->
                            <td class="py-3.5 px-4">
                                @if($call->audit_status === 'audited')
                                    <a href="{{ route('unanswered-questions.index') }}" class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-purple-500/10 text-purple-300 border border-purple-500/20 hover:bg-purple-500/20 transition-colors" title="{{ $call->audit_notes }}">
                                        <svg class="w-3 h-3 text-purple-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg>
                                        {{ $call->unanswered_count }} Qs Found
                                    </a>
                                @elseif($call->audit_status === 'no_questions')
                                    <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono text-slate-400 bg-white/5 border border-white/5" title="No unhandled questions">
                                        Clean Call
                                    </span>
                                @else
                                    <form action="{{ route('calls.audit-single', $call) }}" method="POST" class="inline">
                                        @csrf
                                        <button type="submit" class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/10 text-amber-300 border border-amber-500/20 hover:bg-amber-500/20 active:scale-95 transition-all" title="Click to audit this call with AI">
                                            <span class="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse"></span>
                                            Audit Now
                                        </button>
                                    </form>
                                @endif
                            </td>
                            <td class="py-3.5 px-4">
                                @if($hasLead)
                                    <div class="flex items-center gap-2">
                                        <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/10 text-amber-400 border border-amber-500/20">
                                            {{ $lead['device'] ?? 'Qualified Lead' }}
                                        </span>
                                        @if(!empty($lead['name']))
                                            <span class="text-[11px] text-slate-300 font-medium">({{ $lead['name'] }})</span>
                                        @endif
                                    </div>
                                @else
                                    <span class="text-slate-500 text-[11px]">Inquiry / Disconnected</span>
                                @endif
                            </td>
                            <td class="py-3.5 px-4 text-slate-400 font-mono text-[11px]">
                                {{ $call->created_at->format('M d, H:i:s') }}
                            </td>
                            <td class="py-3.5 px-4 text-right">
                                <button 
                                    @click="
                                        fetch('/calls/{{ $call->id }}')
                                            .then(r => r.json())
                                            .then(d => {
                                                $dispatch('open-transcript', d);
                                            })
                                    "
                                    class="px-2.5 py-1 rounded bg-white/5 hover:bg-white/10 text-slate-300 border border-white/10 text-[11px] font-semibold transition-colors">
                                    Transcript
                                </button>
                            </td>
                        </tr>
                    @empty
                        <tr>
                            <td colspan="9" class="py-8 text-center text-slate-500">
                                No call sessions recorded yet. Start Jenny or another bot to begin receiving calls.
                            </td>
                        </tr>
                    @endforelse
                </tbody>
            </table>
        </div>

        @if($calls->hasPages())
            <div class="pt-4 border-t border-white/5">
                {{ $calls->links() }}
            </div>
        @endif
    </div>

    <!-- LIVE SPECTATOR MODAL (SUPERVISOR REAL-TIME VIEW) -->
    <div 
        x-show="spectatorOpen" 
        x-cloak
        class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md"
        @keydown.escape.window="closeSpectator()">
        
        <div class="glass-panel w-full max-w-3xl rounded-2xl border border-white/10 p-6 space-y-6 shadow-2xl relative max-h-[90vh] flex flex-col">
            <!-- Modal Header -->
            <div class="flex items-center justify-between border-b border-white/10 pb-4">
                <div class="flex items-center gap-3">
                    <div class="w-10 h-10 rounded-xl bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center text-white font-bold">
                        👁️
                    </div>
                    <div>
                        <h3 class="text-lg font-bold text-white flex items-center gap-2">
                            Spectating: <span x-text="botName"></span>
                            <span class="text-xs px-2 py-0.5 rounded font-mono bg-dark-700 text-brand-300" x-text="'ID #' + activeBotCode"></span>
                        </h3>
                        <p class="text-xs text-slate-400 font-mono">
                            Live Status: 
                            <span 
                                class="font-bold uppercase" 
                                :class="botStatus === 'on_call' ? 'text-blue-400 animate-pulse' : (botStatus === 'online' ? 'text-emerald-400' : 'text-slate-500')" 
                                x-text="botStatus">
                            </span>
                        </p>
                    </div>
                </div>
                <button @click="closeSpectator()" class="text-slate-400 hover:text-white text-xl font-bold p-1">&times;</button>
            </div>

            <!-- Live Extracted Lead Card -->
            <div class="glass-card p-4 rounded-xl border border-white/10 space-y-3">
                <div class="flex items-center justify-between">
                    <span class="text-xs font-bold uppercase tracking-wider text-amber-400">📋 Real-Time Extracted Lead</span>
                    <span class="text-[11px] font-mono text-slate-400" x-text="callUuid"></span>
                </div>
                <div class="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
                    <div class="p-2.5 rounded-lg bg-dark-800/80 border border-white/5">
                        <span class="text-[10px] text-slate-400 block font-mono">Device Choice</span>
                        <span class="font-bold text-white" x-text="liveLead.device || 'Pending...'"></span>
                    </div>
                    <div class="p-2.5 rounded-lg bg-dark-800/80 border border-white/5">
                        <span class="text-[10px] text-slate-400 block font-mono">Full Name</span>
                        <span class="font-bold text-white" x-text="liveLead.name || 'Pending...'"></span>
                    </div>
                    <div class="p-2.5 rounded-lg bg-dark-800/80 border border-white/5">
                        <span class="text-[10px] text-slate-400 block font-mono">Address</span>
                        <span class="font-bold text-white truncate block" x-text="liveLead.address || 'Pending...'"></span>
                    </div>
                    <div class="p-2.5 rounded-lg bg-dark-800/80 border border-white/5">
                        <span class="text-[10px] text-slate-400 block font-mono">Email</span>
                        <span class="font-bold text-white truncate block" x-text="liveLead.email || 'Pending...'"></span>
                    </div>
                </div>
            </div>

            <!-- Live Scrolling Transcript -->
            <div class="flex-1 overflow-y-auto space-y-3 p-4 rounded-xl bg-dark-900/80 border border-white/10 max-h-80 font-sans">
                <template x-if="liveTranscripts.length === 0">
                    <div class="py-12 text-center text-slate-500 text-xs space-y-2">
                        <div class="text-2xl" x-text="botStatus === 'on_call' ? '🎙️' : '⚪'"></div>
                        <p x-show="botStatus === 'on_call'" class="text-brand-300 font-medium">
                            Call in progress! Listening for customer and AI voice exchange...
                        </p>
                        <p x-show="botStatus !== 'on_call'" class="text-slate-400">
                            Agent is online & ready. Waiting for a customer call to connect on dialer...
                        </p>
                    </div>
                </template>
                <template x-for="(t, i) in liveTranscripts" :key="i">
                    <div class="flex gap-3 text-xs" :class="t.speaker === 'bot' ? 'justify-start' : (t.speaker === 'system' ? 'justify-center' : 'justify-end')">
                        <div 
                            class="max-w-[80%] p-3 rounded-2xl space-y-1"
                            :class="t.speaker === 'bot' ? 'bg-dark-700/80 border border-white/10 text-slate-200' : (t.speaker === 'system' ? 'bg-purple-950/40 border border-purple-500/30 text-purple-200 text-center font-mono text-[11px]' : 'bg-brand-600 text-white shadow-md shadow-brand-600/20')">
                            <div class="flex items-center gap-2 text-[10px] font-mono opacity-70" :class="t.speaker === 'system' ? 'justify-center' : ''">
                                <span class="font-bold uppercase" x-text="t.speaker === 'bot' ? botName : (t.speaker === 'system' ? '📟 Telephony / System' : 'Customer')"></span>
                                <span x-show="t.latency" x-text="'⚡ ' + t.latency"></span>
                            </div>
                            <div class="text-xs leading-relaxed" x-text="t.text"></div>
                        </div>
                    </div>
                </template>
            </div>
        </div>
    </div>

    <!-- Completed Call Transcript Modal -->
    <div 
        x-data="{ open: false, call: null }"
        @open-transcript.window="open = true; call = $event.detail"
        x-show="open" 
        x-cloak
        class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md"
        @keydown.escape.window="open = false">
        
        <div class="glass-panel w-full max-w-2xl rounded-2xl border border-white/10 p-6 space-y-6 shadow-2xl relative max-h-[85vh] flex flex-col">
            <div class="flex items-center justify-between border-b border-white/10 pb-4">
                <div>
                    <h3 class="text-base font-bold text-white flex items-center gap-2">
                        Call Session Transcript
                        <span class="text-xs font-mono text-slate-400" x-text="'#' + call?.call_uuid"></span>
                    </h3>
                    <div class="flex items-center gap-3 pt-1">
                        <p class="text-xs text-slate-400" x-text="'Agent: ' + (call?.bot?.name || call?.agent_name) + ' • Duration: ' + call?.duration_seconds + 's'"></p>
                        <span class="text-[10px] font-mono font-bold px-2 py-0.5 rounded bg-brand-500/10 text-brand-300 border border-brand-500/20" x-text="'Dispo: ' + (call?.disposition || 'NI - Not Interested')"></span>
                    </div>
                </div>
                <button @click="open = false" class="text-slate-400 hover:text-white text-xl font-bold">&times;</button>
            </div>

            <div class="flex-1 overflow-y-auto space-y-3 p-4 rounded-xl bg-dark-900/80 border border-white/10 max-h-96">
                <template x-for="t in call?.transcripts" :key="t.id">
                    <div class="flex gap-3 text-xs" :class="t.speaker === 'bot' ? 'justify-start' : (t.speaker === 'system' ? 'justify-center' : 'justify-end')">
                        <div 
                            class="max-w-[80%] p-3 rounded-2xl space-y-1"
                            :class="t.speaker === 'bot' ? 'bg-dark-700/80 border border-white/10 text-slate-200' : (t.speaker === 'system' ? 'bg-purple-950/40 border border-purple-500/30 text-purple-200 text-center font-mono text-[11px]' : 'bg-brand-600 text-white shadow-md shadow-brand-600/20')">
                            <div class="flex items-center gap-2 text-[10px] font-mono opacity-70" :class="t.speaker === 'system' ? 'justify-center' : ''">
                                <span class="font-bold uppercase" x-text="t.speaker === 'bot' ? (call?.bot?.name || 'Jenny') : (t.speaker === 'system' ? '📟 Telephony / System' : 'Customer')"></span>
                                <span x-show="t.latency_ms" x-text="'⚡ ' + t.latency_ms + 'ms'"></span>
                            </div>
                            <div class="text-xs leading-relaxed" x-text="t.message"></div>
                        </div>
                    </div>
                </template>
            </div>
        </div>
    </div>

</div>
@endsection
