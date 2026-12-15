@extends('layouts.app')

@section('title', 'Awaiting Answers — Knowledge Base Gaps — Dynamic Solutions SMS')

@section('content')
<div class="space-y-6" x-data="{ 
    faqModalOpen: false, 
    activeQ: null,
    targetScriptId: '',
    triggers: '',
    answer: '',
    openConvert(item) {
        this.activeQ = item;
        this.targetScriptId = item.script_id || '{{ $scripts->first()?->id }}';
        this.triggers = item.question;
        this.answer = '';
        this.faqModalOpen = true;
    }
}">
    <!-- Header Title -->
    <div class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
            <h1 class="text-2xl font-extrabold text-white tracking-tight flex items-center gap-3">
                <span>Awaiting Answers</span>
                @if($pendingCount > 0)
                    <span class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-bold bg-amber-500/10 text-amber-400 border border-amber-500/20">
                        <span class="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse"></span>
                        {{ $pendingCount }} Questions Pending
                    </span>
                @endif
            </h1>
            <p class="text-xs text-slate-400 font-mono mt-1">Questions asked by callers that were not in your campaign FAQ knowledge base</p>
        </div>
        <div class="flex items-center gap-3">
            <form action="{{ route('calls.audit-pending') }}" method="POST" class="inline">
                @csrf
                <button type="submit" class="flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white text-xs font-bold transition-all shadow-md shadow-purple-500/20 active:scale-95" title="Audit calls using LLM to extract genuine unanswered customer questions">
                    <svg class="w-4 h-4 text-purple-200" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path></svg>
                    <span>Audit Calls with AI</span>
                    @if($pendingAuditCallsCount > 0)
                        <span class="px-2 py-0.5 rounded-full text-[10px] bg-white/20 text-white font-mono">{{ $pendingAuditCallsCount }}</span>
                    @endif
                </button>
            </form>
            <a href="{{ route('unanswered-questions.export-csv', request()->query()) }}" class="flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-600/20 hover:bg-emerald-600/30 text-emerald-300 border border-emerald-500/30 text-xs font-bold transition-all shadow-sm active:scale-95" title="Export all unanswered questions to CSV file">
                <svg class="w-4 h-4 text-emerald-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"></path></svg>
                <span>Export CSV</span>
            </a>
            <a href="{{ route('scripts.index') }}" class="flex items-center gap-2 px-4 py-2 rounded-xl bg-dark-800 hover:bg-dark-700 text-slate-200 border border-white/10 text-xs font-semibold transition-all shadow-sm hover:border-white/20">
                <svg class="w-4 h-4 text-indigo-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"></path></svg>
                View Campaign Scripts
            </a>
        </div>
    </div>

    <!-- Metric Cards -->
    <div class="grid grid-cols-2 md:grid-cols-5 gap-4">
        <!-- Pending -->
        <div class="glass-panel p-4 rounded-2xl border border-amber-500/20 bg-amber-500/5 space-y-1">
            <p class="text-[11px] font-mono uppercase text-amber-400 tracking-wider">Awaiting Answers</p>
            <p class="text-2xl font-extrabold text-amber-300">{{ number_format($pendingCount) }}</p>
            <p class="text-[10px] text-amber-400/70 font-mono">Unanswered customer queries</p>
        </div>

        <!-- Answered -->
        <div class="glass-panel p-4 rounded-2xl border border-emerald-500/20 bg-emerald-500/5 space-y-1">
            <p class="text-[11px] font-mono uppercase text-emerald-400 tracking-wider">Converted to FAQs</p>
            <p class="text-2xl font-extrabold text-emerald-300">{{ number_format($answeredCount) }}</p>
            <p class="text-[10px] text-emerald-400/70 font-mono">Trained into campaign knowledge</p>
        </div>

        <!-- Dismissed -->
        <div class="glass-panel p-4 rounded-2xl border border-white/10 space-y-1">
            <p class="text-[11px] font-mono uppercase text-slate-400 tracking-wider">Dismissed / Noise</p>
            <p class="text-2xl font-extrabold text-slate-300">{{ number_format($dismissedCount) }}</p>
            <p class="text-[10px] text-slate-500 font-mono">Ignored or stray phrases</p>
        </div>

        <!-- Pending Call Audits -->
        <div class="glass-panel p-4 rounded-2xl border border-purple-500/20 bg-purple-500/5 space-y-1">
            <div class="flex items-center justify-between">
                <p class="text-[11px] font-mono uppercase text-purple-400 tracking-wider">Pending Audits</p>
                @if($pendingAuditCallsCount > 0)
                    <span class="w-2 h-2 rounded-full bg-purple-400 animate-pulse"></span>
                @endif
            </div>
            <p class="text-2xl font-extrabold text-purple-300">{{ number_format($pendingAuditCallsCount) }}</p>
            <p class="text-[10px] text-purple-400/70 font-mono">Unchecked call sessions</p>
        </div>

        <!-- Active Scripts -->
        <div class="glass-panel p-4 rounded-2xl border border-indigo-500/20 space-y-1">
            <p class="text-[11px] font-mono uppercase text-indigo-400 tracking-wider">Active Campaigns</p>
            <p class="text-2xl font-extrabold text-indigo-300">{{ $scripts->count() }}</p>
            <p class="text-[10px] text-slate-500 font-mono">Campaign knowledge bases</p>
        </div>
    </div>

    <!-- Filter Bar -->
    <div class="glass-panel p-4 rounded-2xl border border-white/10 flex flex-wrap items-center justify-between gap-4">
        <!-- Status Tabs -->
        <div class="flex items-center gap-1.5 p-1 rounded-xl bg-dark-900 border border-white/5">
            <a href="{{ route('unanswered-questions.index', ['status' => 'pending', 'script_id' => $scriptId]) }}" 
               class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all {{ $status === 'pending' ? 'bg-amber-500 text-dark-900 shadow-md font-bold' : 'text-slate-400 hover:text-white hover:bg-white/5' }}">
                Pending ({{ $pendingCount }})
            </a>
            <a href="{{ route('unanswered-questions.index', ['status' => 'answered', 'script_id' => $scriptId]) }}" 
               class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all {{ $status === 'answered' ? 'bg-emerald-500 text-dark-900 shadow-md font-bold' : 'text-slate-400 hover:text-white hover:bg-white/5' }}">
                Converted ({{ $answeredCount }})
            </a>
            <a href="{{ route('unanswered-questions.index', ['status' => 'dismissed', 'script_id' => $scriptId]) }}" 
               class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all {{ $status === 'dismissed' ? 'bg-slate-700 text-white shadow-md font-bold' : 'text-slate-400 hover:text-white hover:bg-white/5' }}">
                Dismissed ({{ $dismissedCount }})
            </a>
            <a href="{{ route('unanswered-questions.index', ['status' => 'all', 'script_id' => $scriptId]) }}" 
               class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all {{ $status === 'all' ? 'bg-indigo-600 text-white shadow-md font-bold' : 'text-slate-400 hover:text-white hover:bg-white/5' }}">
                All Questions
            </a>
        </div>

        <!-- Script Filter -->
        <form method="GET" action="{{ route('unanswered-questions.index') }}" class="flex items-center gap-2">
            <input type="hidden" name="status" value="{{ $status }}">
            <select name="script_id" onchange="this.form.submit()" class="bg-dark-900 border border-white/10 rounded-xl px-3 py-1.5 text-xs text-white focus:outline-none focus:border-brand-500">
                <option value="">All Campaigns / Scripts</option>
                @foreach($scripts as $sc)
                    <option value="{{ $sc->id }}" {{ $scriptId == $sc->id ? 'selected' : '' }}>
                        {{ $sc->name }} ({{ $sc->company_name }})
                    </option>
                @endforeach
            </select>
        </form>
    </div>

    <!-- Questions List -->
    <div class="glass-panel rounded-2xl border border-white/10 overflow-hidden">
        <div class="overflow-x-auto">
            <table class="w-full text-left border-collapse">
                <thead>
                    <tr class="border-b border-white/10 bg-dark-800/50 text-[11px] font-mono uppercase tracking-wider text-slate-400">
                        <th class="py-3 px-4">Customer Question</th>
                        <th class="py-3 px-4">Frequency</th>
                        <th class="py-3 px-4">Campaign</th>
                        <th class="py-3 px-4">Caller / Time</th>
                        <th class="py-3 px-4 text-right">Actions</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-white/5 text-xs">
                    @forelse($questions as $q)
                        <tr class="hover:bg-white/[0.02] transition-colors group">
                            <!-- Question -->
                            <td class="py-3.5 px-4 max-w-md">
                                <p class="text-sm font-semibold text-white group-hover:text-amber-300 transition-colors">
                                    "{{ $q->question }}"
                                </p>
                                @if($q->status === 'answered' && $q->approved_answer)
                                    <div class="mt-2 p-2 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-[11px] font-mono">
                                        <span class="font-bold uppercase tracking-wider text-[10px] block text-emerald-400 mb-0.5">Approved FAQ Answer:</span>
                                        {{ $q->approved_answer }}
                                    </div>
                                @endif
                            </td>

                            <!-- Frequency -->
                            <td class="py-3.5 px-4 whitespace-nowrap">
                                @if($q->asked_count > 1)
                                    <span class="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-extrabold bg-rose-500/20 text-rose-300 border border-rose-500/30">
                                        🔥 Asked {{ $q->asked_count }}x
                                    </span>
                                @else
                                    <span class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-dark-800 text-slate-300 border border-white/10 font-mono">
                                        1 time
                                    </span>
                                @endif
                            </td>

                            <!-- Campaign -->
                            <td class="py-3.5 px-4 whitespace-nowrap">
                                @if($q->script)
                                    <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-indigo-500/10 text-indigo-300 border border-indigo-500/20 font-mono font-medium">
                                        {{ $q->script->name }}
                                    </span>
                                @else
                                    <span class="text-slate-500 font-mono">Unassigned</span>
                                @endif
                            </td>

                            <!-- Caller / Time -->
                            <td class="py-3.5 px-4 whitespace-nowrap">
                                <div class="flex items-center gap-2">
                                    @if($q->lead_phone)
                                        <p class="font-mono text-slate-300 font-medium">📞 {{ $q->lead_phone }}</p>
                                    @endif
                                    @if($q->call_id)
                                        <span class="inline-flex items-center px-1.5 py-0.2 rounded text-[10px] bg-white/5 text-purple-300 font-mono border border-purple-500/20">
                                            Call #{{ $q->call_id }}
                                        </span>
                                    @endif
                                </div>
                                <p class="text-[11px] text-slate-400 font-mono">
                                    {{ $q->last_asked_at ? $q->last_asked_at->diffForHumans() : $q->created_at->diffForHumans() }}
                                </p>
                            </td>

                            <!-- Actions -->
                            <td class="py-3.5 px-4 text-right whitespace-nowrap">
                                <div class="flex items-center justify-end gap-2">
                                    @if($q->status === 'pending')
                                        <button 
                                            type="button" 
                                            @click="openConvert({{ Js::from($q) }})" 
                                            class="px-3 py-1.5 rounded-xl bg-emerald-500/20 hover:bg-emerald-500 text-emerald-300 hover:text-dark-900 border border-emerald-500/30 font-bold transition-all shadow-sm">
                                            + Convert to FAQ
                                        </button>
                                        <form method="POST" action="{{ route('unanswered-questions.dismiss', $q) }}" class="inline">
                                            @csrf
                                            <button type="submit" class="px-2.5 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-slate-400 hover:text-slate-200 border border-white/10 transition-all" title="Dismiss as irrelevant">
                                                ✕
                                            </button>
                                        </form>
                                    @elseif($q->status === 'answered')
                                        <span class="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 font-mono font-bold">
                                            ✓ Active in FAQ
                                        </span>
                                        <button 
                                            type="button" 
                                            @click="openConvert({{ Js::from($q) }})" 
                                            class="px-2.5 py-1 rounded-lg bg-dark-800 text-slate-400 hover:text-white border border-white/10 text-[11px] font-mono">
                                            Edit Answer
                                        </button>
                                    @else
                                        <form method="POST" action="{{ route('unanswered-questions.reopen', $q) }}" class="inline">
                                            @csrf
                                            <button type="submit" class="px-3 py-1.5 rounded-xl bg-dark-800 text-slate-400 hover:text-amber-300 border border-white/10 font-mono transition-all">
                                                Reopen
                                            </button>
                                        </form>
                                    @endif
                                </div>
                            </td>
                        </tr>
                    @empty
                        <tr>
                            <td colspan="5" class="py-12 px-4 text-center text-slate-500 font-mono">
                                <svg class="w-8 h-8 mx-auto text-slate-600 mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg>
                                No unanswered customer questions found for this filter.
                            </td>
                        </tr>
                    @endforelse
                </tbody>
            </table>
        </div>

        @if($questions->hasPages())
            <div class="p-4 border-t border-white/10">
                {{ $questions->links() }}
            </div>
        @endif
    </div>

    <!-- Convert to FAQ Modal -->
    <div 
        x-show="faqModalOpen" 
        x-cloak 
        class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm"
        x-transition:enter="transition ease-out duration-200"
        x-transition:enter-start="opacity-0"
        x-transition:enter-end="opacity-100"
        x-transition:leave="transition ease-in duration-150"
        x-transition:leave-start="opacity-100"
        x-transition:leave-end="opacity-0">
        
        <div 
            @click.away="faqModalOpen = false" 
            class="w-full max-w-xl glass-panel p-6 rounded-2xl border border-white/15 space-y-5 shadow-2xl relative"
            x-transition:enter="transition ease-out duration-200"
            x-transition:enter-start="opacity-0 scale-95"
            x-transition:enter-end="opacity-100 scale-100">
            
            <div class="flex items-center justify-between border-b border-white/10 pb-4">
                <div>
                    <h3 class="text-lg font-bold text-white flex items-center gap-2">
                        <span>⚡ Convert Question to Campaign FAQ</span>
                    </h3>
                    <p class="text-xs text-slate-400 font-mono mt-0.5">Automatically appends this question and company answer to the script</p>
                </div>
                <button type="button" @click="faqModalOpen = false" class="text-slate-400 hover:text-white">✕</button>
            </div>

            <form method="POST" :action="'/unanswered-questions/' + (activeQ ? activeQ.id : '') + '/convert-to-faq'" class="space-y-4">
                @csrf

                <!-- Target Script Selector -->
                <div>
                    <label class="block text-xs font-mono uppercase text-slate-400 mb-1">Target Campaign Script</label>
                    <select name="script_id" x-model="targetScriptId" required class="w-full bg-dark-900 border border-white/10 rounded-xl px-3.5 py-2.5 text-xs text-white focus:outline-none focus:border-brand-500">
                        @foreach($scripts as $sc)
                            <option value="{{ $sc->id }}">{{ $sc->name }} ({{ $sc->company_name }})</option>
                        @endforeach
                    </select>
                </div>

                <!-- Triggers -->
                <div>
                    <label class="block text-xs font-mono uppercase text-slate-400 mb-1">
                        Trigger Keywords & Phrases <span class="text-slate-500 font-sans lowercase">(comma-separated)</span>
                    </label>
                    <input 
                        type="text" 
                        name="triggers" 
                        x-model="triggers" 
                        required 
                        placeholder="e.g. apple care, warranty, guarantee, phone damage"
                        class="w-full bg-dark-900 border border-white/10 rounded-xl px-3.5 py-2.5 text-xs text-white focus:outline-none focus:border-brand-500 font-mono"
                    />
                    <p class="text-[11px] text-slate-500 mt-1">If the customer says any of these words, the AI will immediately speak the answer below.</p>
                </div>

                <!-- Spoken Answer -->
                <div>
                    <label class="block text-xs font-mono uppercase text-slate-400 mb-1">Approved Agent Spoken Answer</label>
                    <textarea 
                        name="answer" 
                        x-model="answer" 
                        rows="4" 
                        required 
                        placeholder="Write the exact conversational response the AI should speak to the customer..."
                        class="w-full bg-dark-900 border border-white/10 rounded-xl p-3.5 text-xs text-white focus:outline-none focus:border-brand-500 leading-relaxed font-sans"></textarea>
                    <p class="text-[11px] text-slate-500 mt-1">Keep it concise, friendly, and natural (under 25 words recommended).</p>
                </div>

                <!-- Submit / Cancel -->
                <div class="flex items-center justify-end gap-3 pt-2">
                    <button type="button" @click="faqModalOpen = false" class="px-4 py-2 rounded-xl bg-dark-800 text-slate-400 hover:text-white border border-white/10 text-xs font-semibold">
                        Cancel
                    </button>
                    <button type="submit" class="px-5 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-dark-900 font-extrabold text-xs transition-all shadow-lg shadow-emerald-500/20">
                        ⚡ Save to Campaign FAQ
                    </button>
                </div>
            </form>
        </div>
    </div>
</div>
@endsection

