@extends('layouts.app')

@section('title', 'Scheduled Customer Callbacks — Dynamic Solutions SMS')

@section('content')
<div class="space-y-6" x-data="{ 
    editModalOpen: false, 
    activeCallback: null,
    transcriptModalOpen: false,
    transcriptLoading: false,
    transcriptData: null,
    openEdit(item) {
        this.activeCallback = item;
        this.editModalOpen = true;
    },
    openTranscript(cbId) {
        this.transcriptModalOpen = true;
        this.transcriptLoading = true;
        this.transcriptData = null;
        fetch('/callbacks/' + cbId + '/transcript')
            .then(r => r.json())
            .then(d => {
                this.transcriptData = d;
                this.transcriptLoading = false;
            })
            .catch(e => {
                console.error(e);
                this.transcriptLoading = false;
            });
    }
}">
    <!-- Header Title & Export -->
    <div class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
            <h1 class="text-2xl font-extrabold text-white tracking-tight flex items-center gap-3">
                <span>Scheduled Customer Callbacks</span>
                @if($pending > 0)
                    <span class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-bold bg-amber-500/10 text-amber-400 border border-amber-500/20">
                        <span class="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse"></span>
                        {{ $pending }} Pending
                    </span>
                @endif
            </h1>
            <p class="text-xs text-slate-400 font-mono mt-1">Customers who requested a callback date & time via AI voice agent</p>
        </div>
        <div class="flex items-center gap-3">
            <a href="{{ route('callbacks.export') }}" class="flex items-center gap-2 px-4 py-2 rounded-xl bg-dark-800 hover:bg-dark-700 text-slate-200 border border-white/10 text-xs font-semibold transition-all shadow-sm hover:border-white/20">
                <svg class="w-4 h-4 text-emerald-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"></path></svg>
                Export CSV / Sheets
            </a>
        </div>
    </div>

    <!-- KPI Metric Cards -->
    <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
        <!-- Total -->
        <div class="glass-panel p-4 rounded-2xl border border-white/10 space-y-1">
            <p class="text-[11px] font-mono uppercase text-slate-400 tracking-wider">Total Scheduled</p>
            <p class="text-2xl font-extrabold text-white">{{ number_format($total) }}</p>
            <p class="text-[10px] text-slate-500 font-mono">From all campaigns</p>
        </div>

        <!-- Pending -->
        <div class="glass-panel p-4 rounded-2xl border border-amber-500/20 bg-amber-500/5 space-y-1">
            <p class="text-[11px] font-mono uppercase text-amber-400 tracking-wider">Pending Callbacks</p>
            <p class="text-2xl font-extrabold text-amber-300">{{ number_format($pending) }}</p>
            <p class="text-[10px] text-amber-400/70 font-mono">Requires agent outreach</p>
        </div>

        <!-- Called -->
        <div class="glass-panel p-4 rounded-2xl border border-sky-500/20 space-y-1">
            <p class="text-[11px] font-mono uppercase text-sky-400 tracking-wider">Completed Outreach</p>
            <p class="text-2xl font-extrabold text-sky-300">{{ number_format($called) }}</p>
            <p class="text-[10px] text-slate-500 font-mono">Contacted by agents</p>
        </div>

        <!-- Converted -->
        <div class="glass-panel p-4 rounded-2xl border border-emerald-500/20 space-y-1">
            <p class="text-[11px] font-mono uppercase text-emerald-400 tracking-wider">Converted Deals</p>
            <p class="text-2xl font-extrabold text-emerald-300">{{ number_format($converted) }}</p>
            <p class="text-[10px] text-slate-500 font-mono">Successfully closed</p>
        </div>
    </div>

    <!-- Filters Bar -->
    <div class="glass-panel p-4 rounded-2xl border border-white/10">
        <form method="GET" action="{{ route('callbacks.index') }}" class="grid grid-cols-1 sm:grid-cols-12 gap-3 items-center">
            <!-- Search -->
            <div class="sm:col-span-5 relative">
                <div class="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-500">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"></path></svg>
                </div>
                <input 
                    type="text" 
                    name="search" 
                    value="{{ request('search') }}" 
                    placeholder="Search phone number, customer name, notes..." 
                    class="w-full bg-dark-900 border border-white/10 rounded-xl pl-10 pr-4 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-brand-500"
                />
            </div>

            <!-- Status Filter -->
            <div class="sm:col-span-3">
                <select name="status" onchange="this.form.submit()" class="w-full bg-dark-900 border border-white/10 rounded-xl px-3 py-2 text-xs text-slate-300 focus:outline-none focus:border-brand-500">
                    <option value="all">All Statuses</option>
                    <option value="pending" {{ request('status') === 'pending' ? 'selected' : '' }}>⏳ Pending (Uncalled)</option>
                    <option value="called" {{ request('status') === 'called' ? 'selected' : '' }}>📞 Called / Contacted</option>
                    <option value="converted" {{ request('status') === 'converted' ? 'selected' : '' }}>✅ Converted to Sale</option>
                    <option value="cancelled" {{ request('status') === 'cancelled' ? 'selected' : '' }}>❌ Cancelled / DNC</option>
                </select>
            </div>

            <!-- Campaign Filter -->
            <div class="sm:col-span-3">
                <select name="campaign" onchange="this.form.submit()" class="w-full bg-dark-900 border border-white/10 rounded-xl px-3 py-2 text-xs text-slate-300 focus:outline-none focus:border-brand-500">
                    <option value="all">All Campaigns</option>
                    @foreach($campaigns as $camp)
                        <option value="{{ $camp }}" {{ request('campaign') === $camp ? 'selected' : '' }}>{{ $camp }}</option>
                    @endforeach
                </select>
            </div>

            <!-- Clear Button -->
            <div class="sm:col-span-1 flex items-center justify-end">
                @if(request()->hasAny(['search', 'status', 'campaign']))
                    <a href="{{ route('callbacks.index') }}" title="Clear filters" class="text-xs text-slate-400 hover:text-white px-2 py-2">
                        &times; Reset
                    </a>
                @endif
            </div>
        </form>
    </div>

    <!-- Callbacks Table -->
    <div class="glass-panel rounded-2xl border border-white/10 overflow-hidden">
        <div class="overflow-x-auto">
            <table class="w-full text-left text-xs">
                <thead>
                    <tr class="border-b border-white/10 bg-dark-900/60 font-mono text-slate-400 uppercase text-[10px] tracking-wider">
                        <th class="py-3 px-4">Customer & Phone</th>
                        <th class="py-3 px-4">Preferred Callback Time</th>
                        <th class="py-3 px-4">Campaign & Bot</th>
                        <th class="py-3 px-4">Customer Request</th>
                        <th class="py-3 px-4">Status</th>
                        <th class="py-3 px-4">Agent & Notes</th>
                        <th class="py-3 px-4 text-right">Actions</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-white/5 font-sans">
                    @forelse($callbacks as $cb)
                        <tr class="hover:bg-white/[0.02] transition-colors group">
                            <!-- Customer & Phone -->
                            <td class="py-3.5 px-4">
                                <div class="flex items-center gap-3">
                                    <div class="w-8 h-8 rounded-full bg-dark-800 border border-white/10 flex items-center justify-center text-xs font-bold text-white shrink-0">
                                        {{ strtoupper(substr($cb->customer_name ?? 'C', 0, 1)) }}
                                    </div>
                                    <div>
                                        <p class="font-bold text-white leading-tight">{{ $cb->customer_name ?: 'Valued Customer' }}</p>
                                        <div class="flex items-center gap-1.5 mt-1">
                                            <a href="tel:{{ $cb->phone_number }}" class="text-[11px] font-mono text-sky-400 hover:text-sky-300 font-semibold underline underline-offset-2">
                                                {{ $cb->phone_number }}
                                            </a>
                                            <button 
                                                type="button" 
                                                onclick="navigator.clipboard.writeText('{{ $cb->phone_number }}'); alert('Copied {{ $cb->phone_number }} to clipboard!');" 
                                                title="Copy phone number" 
                                                class="text-slate-500 hover:text-slate-300 transition-colors">
                                                <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"></path></svg>
                                            </button>
                                        </div>
                                    </div>
                                </div>
                            </td>

                            <!-- Preferred Callback Time -->
                            <td class="py-3.5 px-4 font-mono">
                                <div class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-300 text-[11px] font-semibold">
                                    <svg class="w-3.5 h-3.5 text-amber-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg>
                                    <span>{{ $cb->callback_time_slot ?: 'Later' }}</span>
                                </div>
                                <p class="text-[10px] text-slate-500 mt-1">Recorded: {{ $cb->created_at->diffForHumans() }}</p>
                            </td>

                            <!-- Campaign & Bot -->
                            <td class="py-3.5 px-4">
                                <p class="font-semibold text-slate-200 text-xs">{{ $cb->campaign_name }}</p>
                                <p class="text-[10px] font-mono text-slate-400 mt-0.5">By Bot: <span class="text-brand-400 font-bold">{{ $cb->bot_name }}</span></p>
                            </td>

                            <!-- Customer Request -->
                            <td class="py-3.5 px-4 max-w-xs">
                                <p class="text-xs text-slate-300 italic truncate" title="{{ $cb->customer_request }}">
                                    "{{ $cb->customer_request ?: 'Please call me back later.' }}"
                                </p>
                            </td>

                            <!-- Status -->
                            <td class="py-3.5 px-4">
                                @if($cb->status === 'pending')
                                    <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-amber-500/10 text-amber-400 border border-amber-500/20">
                                        <span class="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse"></span>
                                        Pending
                                    </span>
                                @elseif($cb->status === 'called')
                                    <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-sky-500/10 text-sky-400 border border-sky-500/20">
                                        <span class="w-1.5 h-1.5 rounded-full bg-sky-400"></span>
                                        Called
                                    </span>
                                @elseif($cb->status === 'converted')
                                    <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                                        <span class="w-1.5 h-1.5 rounded-full bg-emerald-400"></span>
                                        Converted
                                    </span>
                                @else
                                    <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-slate-500/10 text-slate-400 border border-slate-500/20">
                                        Cancelled
                                    </span>
                                @endif
                            </td>

                            <!-- Agent & Notes -->
                            <td class="py-3.5 px-4">
                                <p class="text-xs text-white font-medium">{{ $cb->assigned_agent ?: 'Unassigned' }}</p>
                                @if($cb->agent_notes)
                                    <p class="text-[11px] text-slate-400 italic truncate max-w-[140px]" title="{{ $cb->agent_notes }}">{{ $cb->agent_notes }}</p>
                                @endif
                            </td>

                            <!-- Actions -->
                            <td class="py-3.5 px-4 text-right">
                                <div class="flex items-center justify-end gap-2">
                                    <!-- View Call Transcript Button -->
                                    <button 
                                        type="button" 
                                        @click="openTranscript({{ $cb->id }})" 
                                        title="View turn-by-turn call transcript" 
                                        class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-indigo-500/10 hover:bg-indigo-500/20 text-indigo-300 hover:text-indigo-200 border border-indigo-500/20 text-xs font-semibold transition-all shadow-sm">
                                        <svg class="w-3.5 h-3.5 text-indigo-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z"></path></svg>
                                        <span>Transcript</span>
                                    </button>

                                    <!-- Direct Call Button -->
                                    <a href="tel:{{ $cb->phone_number }}" title="Call customer now" class="p-1.5 rounded-lg bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border border-emerald-500/20 transition-all">
                                        <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 5a2 2 0 012-2h3.28a1 1 0 01.948.684l1.498 4.493a1 1 0 01-.502 1.21l-2.257 1.13a11.042 11.042 0 005.516 5.516l1.13-2.257a1 1 0 011.21-.502l4.493 1.498a1 1 0 01.684.949V19a2 2 0 01-2 2h-1C9.716 21 3 14.284 3 6V5z"></path></svg>
                                    </a>

                                    <!-- Edit / Update Status -->
                                    <button 
                                        type="button" 
                                        @click="openEdit({{ Js::from($cb) }})" 
                                        title="Update status & notes" 
                                        class="px-2.5 py-1 rounded-lg bg-dark-800 hover:bg-dark-700 text-slate-300 hover:text-white border border-white/10 text-xs font-semibold transition-all">
                                        Update
                                    </button>

                                    <!-- Delete -->
                                    <form method="POST" action="{{ route('callbacks.destroy', $cb) }}" onsubmit="return confirm('Delete callback record for {{ $cb->phone_number }}?');" class="inline">
                                        @csrf
                                        @method('DELETE')
                                        <button type="submit" title="Delete" class="p-1.5 rounded-lg text-slate-500 hover:text-rose-400 transition-colors">
                                            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"></path></svg>
                                        </button>
                                    </form>
                                </div>
                            </td>
                        </tr>
                    @empty
                        <tr>
                            <td colspan="7" class="py-12 px-4 text-center">
                                <div class="max-w-xs mx-auto space-y-3">
                                    <div class="w-12 h-12 rounded-2xl bg-dark-800 border border-white/10 flex items-center justify-center mx-auto text-slate-500">
                                        <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"></path></svg>
                                    </div>
                                    <p class="text-sm font-bold text-white">No Scheduled Callbacks</p>
                                    <p class="text-xs text-slate-400">When callers ask to be called back later during live calls, Jenny will collect their preferred time and list them here automatically.</p>
                                </div>
                            </td>
                        </tr>
                    @endforelse
                </tbody>
            </table>
        </div>

        @if($callbacks->hasPages())
            <div class="p-4 border-t border-white/10">
                {{ $callbacks->links() }}
            </div>
        @endif
    </div>

    <!-- Update Callback Modal -->
    <div x-show="editModalOpen" x-cloak class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm">
        <div class="glass-panel w-full max-w-lg p-6 rounded-2xl border border-white/10 space-y-4 shadow-2xl relative" @click.away="editModalOpen = false">
            <div class="flex items-center justify-between pb-3 border-b border-white/10">
                <div>
                    <h3 class="text-base font-bold text-white">Update Callback Details</h3>
                    <p class="text-xs text-slate-400 font-mono mt-0.5" x-text="activeCallback ? activeCallback.phone_number : ''"></p>
                </div>
                <button @click="editModalOpen = false" class="text-slate-400 hover:text-white">&times;</button>
            </div>

            <template x-if="activeCallback">
                <form :action="'/callbacks/' + activeCallback.id" method="POST" class="space-y-4">
                    @csrf
                    @method('PUT')

                    <div class="grid grid-cols-2 gap-3">
                        <div>
                            <label class="block text-[11px] font-mono uppercase text-slate-400 tracking-wider mb-1">Status</label>
                            <select name="status" x-model="activeCallback.status" class="w-full bg-dark-900 border border-white/10 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-brand-500">
                                <option value="pending">⏳ Pending</option>
                                <option value="called">📞 Called / Contacted</option>
                                <option value="converted">✅ Converted to Sale</option>
                                <option value="cancelled">❌ Cancelled / DNC</option>
                            </select>
                        </div>
                        <div>
                            <label class="block text-[11px] font-mono uppercase text-slate-400 tracking-wider mb-1">Assigned Agent</label>
                            <input 
                                type="text" 
                                name="assigned_agent" 
                                x-model="activeCallback.assigned_agent" 
                                placeholder="e.g. Abbas, Agent 04..." 
                                class="w-full bg-dark-900 border border-white/10 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-brand-500"
                            />
                        </div>
                    </div>

                    <div>
                        <label class="block text-[11px] font-mono uppercase text-slate-400 tracking-wider mb-1">Preferred Time / Date</label>
                        <input 
                            type="text" 
                            name="callback_time_slot" 
                            x-model="activeCallback.callback_time_slot" 
                            class="w-full bg-dark-900 border border-white/10 rounded-xl px-3 py-2 text-xs text-white font-mono focus:outline-none focus:border-brand-500"
                        />
                    </div>

                    <div>
                        <label class="block text-[11px] font-mono uppercase text-slate-400 tracking-wider mb-1">Agent Notes & Outcome</label>
                        <textarea 
                            name="agent_notes" 
                            rows="3" 
                            x-model="activeCallback.agent_notes" 
                            placeholder="Add notes about the callback conversation..."
                            class="w-full bg-dark-900 border border-white/10 rounded-xl p-3 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-brand-500"></textarea>
                    </div>

                    <div class="flex items-center justify-end gap-3 pt-3 border-t border-white/10">
                        <button type="button" @click="editModalOpen = false" class="px-4 py-2 rounded-xl text-xs text-slate-400 hover:text-white">Cancel</button>
                        <button type="submit" class="px-5 py-2 rounded-xl bg-brand-600 hover:bg-brand-500 text-white font-bold text-xs transition-all shadow-lg shadow-brand-600/30">
                            Save Changes
                        </button>
                    </div>
                </form>
            </template>
        </div>
    </div>

    <!-- Call Session Transcript Modal -->
    <div 
        x-show="transcriptModalOpen" 
        x-cloak 
        class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md"
        @keydown.escape.window="transcriptModalOpen = false">
        <div 
            class="glass-panel w-full max-w-2xl p-6 rounded-2xl border border-white/10 space-y-4 shadow-2xl relative flex flex-col max-h-[85vh]" 
            @click.away="transcriptModalOpen = false">
            <!-- Modal Header -->
            <div class="flex items-center justify-between pb-3 border-b border-white/10 shrink-0">
                <div>
                    <h3 class="text-base font-bold text-white flex items-center gap-2">
                        <svg class="w-5 h-5 text-indigo-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z"></path></svg>
                        <span>Call Session Transcript</span>
                        <span class="text-xs font-mono text-indigo-300 font-normal" x-show="transcriptData?.callback?.phone_number" x-text="'(' + transcriptData?.callback?.phone_number + ')'"></span>
                    </h3>
                    <div class="flex items-center gap-3 pt-1 text-xs text-slate-400 font-mono">
                        <span x-text="transcriptData?.callback?.customer_name"></span>
                        <span>•</span>
                        <span class="text-brand-400 font-semibold" x-text="transcriptData?.callback?.campaign_name"></span>
                        <span>•</span>
                        <span x-text="transcriptData?.callback?.created_at"></span>
                    </div>
                </div>
                <button @click="transcriptModalOpen = false" class="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 transition-colors">
                    <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"></path></svg>
                </button>
            </div>

            <!-- Loading Spinner -->
            <div x-show="transcriptLoading" class="py-16 text-center space-y-3">
                <div class="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto"></div>
                <p class="text-xs text-slate-400 font-mono">Fetching call dialogue from database...</p>
            </div>

            <!-- Transcript Chat Bubbles -->
            <div x-show="!transcriptLoading" class="flex-1 overflow-y-auto space-y-3 p-4 rounded-xl bg-dark-900/80 border border-white/10 max-h-96">
                <template x-for="t in transcriptData?.transcripts" :key="t.id || t.turn_order">
                    <div class="flex gap-3 text-xs" :class="t.speaker === 'bot' ? 'justify-start' : 'justify-end'">
                        <div 
                            class="max-w-[80%] p-3 rounded-2xl space-y-1 shadow-sm"
                            :class="t.speaker === 'bot' ? 'bg-indigo-950/40 text-slate-200 border border-indigo-500/20 rounded-tl-sm' : 'bg-brand-600/20 text-white border border-brand-500/30 rounded-tr-sm'">
                            <div class="flex items-center justify-between gap-4 text-[10px] font-mono opacity-60">
                                <span class="font-bold uppercase tracking-wider" x-text="t.speaker === 'bot' ? (transcriptData?.callback?.bot_name || 'Sarah') : (transcriptData?.callback?.customer_name || 'Customer')"></span>
                                <span x-show="t.time" x-text="t.time"></span>
                            </div>
                            <p class="leading-relaxed whitespace-pre-wrap text-[13px]" x-text="t.message"></p>
                        </div>
                    </div>
                </template>
            </div>

            <!-- Modal Footer -->
            <div class="flex items-center justify-between pt-3 border-t border-white/10 shrink-0 text-xs">
                <div class="flex items-center gap-2">
                    <a 
                        :href="'tel:' + (transcriptData?.callback?.phone_number || '')" 
                        class="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border border-emerald-500/20 font-bold transition-all">
                        <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 5a2 2 0 012-2h3.28a1 1 0 01.948.684l1.498 4.493a1 1 0 01-.502 1.21l-2.257 1.13a11.042 11.042 0 005.516 5.516l1.13-2.257a1 1 0 011.21-.502l4.493 1.498a1 1 0 01.684.949V19a2 2 0 01-2 2h-1C9.716 21 3 14.284 3 6V5z"></path></svg>
                        <span>Call Customer</span>
                    </a>
                    <button 
                        type="button" 
                        @click="
                            let txt = (transcriptData?.transcripts || []).map(t => (t.speaker === 'bot' ? (transcriptData?.callback?.bot_name || 'Sarah') : 'Customer') + ': ' + t.message).join('\n\n');
                            navigator.clipboard.writeText(txt);
                            alert('Full call transcript copied to clipboard!');
                        " 
                        class="px-3 py-1.5 rounded-xl bg-dark-800 hover:bg-dark-700 text-slate-300 hover:text-white border border-white/10 font-semibold transition-all">
                        Copy Text
                    </button>
                </div>
                <button 
                    type="button" 
                    @click="transcriptModalOpen = false" 
                    class="px-4 py-1.5 rounded-xl bg-dark-800 hover:bg-dark-700 text-slate-300 hover:text-white border border-white/10 font-semibold transition-all">
                    Close
                </button>
            </div>
        </div>
    </div>
</div>
@endsection
