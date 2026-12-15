@extends('layouts.app')

@section('title', 'Knowledge Base Q&A Library — Dynamic Solutions')

@section('content')
<div class="space-y-6" x-data="{ 
    addModalOpen: false, 
    editModalOpen: false,
    editId: null,
    editQuestion: '',
    editAnswer: '',
    editCategory: 'General',
    openEdit(item) {
        this.editId = item.id;
        this.editQuestion = item.question;
        this.editAnswer = item.answer;
        this.editCategory = item.category || 'General';
        this.editModalOpen = true;
    }
}">
    <!-- Top Header -->
    <div class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
            <h1 class="text-2xl font-extrabold text-white tracking-tight flex items-center gap-3">
                <div class="w-8 h-8 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 flex items-center justify-center shrink-0">
                    <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253"></path></svg>
                </div>
                <span>Knowledge Base</span>
                <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                    {{ $totalCount }} Q&As Collected
                </span>
            </h1>
            <p class="text-xs text-slate-400 font-mono mt-1">Team library to collect, refine, and export Q&A data for training and response improvements</p>
        </div>
        <div class="flex items-center gap-3">
            <button @click="addModalOpen = true" class="flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white text-xs font-bold transition-all shadow-md shadow-emerald-500/20 active:scale-95">
                <svg class="w-4 h-4 text-emerald-200" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"></path></svg>
                <span>Add Question & Answer</span>
            </button>
            <a href="{{ route('knowledge-base.export-csv', request()->query()) }}" class="flex items-center gap-2 px-4 py-2 rounded-xl bg-dark-800 hover:bg-dark-700 text-emerald-300 border border-emerald-500/30 text-xs font-bold transition-all shadow-sm active:scale-95" title="Export all Knowledge Base records to CSV">
                <svg class="w-4 h-4 text-emerald-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"></path></svg>
                <span>Export CSV</span>
            </a>
        </div>
    </div>

    <!-- Filter & Search Toolbar -->
    <div class="glass-panel p-4 rounded-2xl border border-white/5 bg-dark-800/40">
        <form method="GET" action="{{ route('knowledge-base.index') }}" class="flex flex-col sm:flex-row items-center justify-between gap-3">
            <div class="flex-1 w-full relative">
                <svg class="w-4 h-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"></path></svg>
                <input type="text" name="search" value="{{ $search }}" placeholder="Search questions or answers..." class="w-full pl-9 pr-4 py-2 text-xs rounded-xl bg-dark-900/60 border border-white/10 text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500/50">
            </div>
            <div class="flex items-center gap-2 w-full sm:w-auto">
                <select name="category" onchange="this.form.submit()" class="px-3 py-2 text-xs rounded-xl bg-dark-900/60 border border-white/10 text-white focus:outline-none focus:border-emerald-500/50">
                    <option value="all">All Categories</option>
                    @foreach($categories as $cat)
                        <option value="{{ $cat }}" {{ $category === $cat ? 'selected' : '' }}>{{ $cat }}</option>
                    @endforeach
                </select>
                <button type="submit" class="px-3.5 py-2 text-xs rounded-xl bg-dark-700 hover:bg-dark-600 text-white font-medium border border-white/10">Filter</button>
                @if($search || ($category && $category !== 'all'))
                    <a href="{{ route('knowledge-base.index') }}" class="px-3 py-2 text-xs text-slate-400 hover:text-white">Clear</a>
                @endif
            </div>
        </form>
    </div>

    <!-- Items Listing -->
    @if($items->isEmpty())
        <div class="glass-panel p-12 rounded-2xl border border-white/5 text-center space-y-4">
            <div class="w-12 h-12 rounded-2xl bg-dark-800 text-slate-500 flex items-center justify-center mx-auto border border-white/5">
                <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253"></path></svg>
            </div>
            <div>
                <p class="text-sm font-semibold text-white">No Knowledge Base Questions Found</p>
                <p class="text-xs text-slate-400 mt-1">Start collecting questions and standard answers to build your team knowledge library.</p>
            </div>
            <button @click="addModalOpen = true" class="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold shadow-md shadow-emerald-500/20">
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"></path></svg>
                <span>Add First Question</span>
            </button>
        </div>
    @else
        <div class="space-y-3">
            @foreach($items as $item)
                <div class="glass-panel p-5 rounded-2xl border border-white/5 bg-dark-800/30 hover:border-emerald-500/20 transition-all space-y-3">
                    <div class="flex items-start justify-between gap-4">
                        <div class="space-y-1.5 flex-1">
                            <div class="flex items-center gap-2 flex-wrap">
                                <span class="px-2 py-0.5 rounded-md text-[10px] font-mono font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                                    {{ $item->category ?: 'General' }}
                                </span>
                                <span class="text-[10px] font-mono text-slate-500">
                                    Added by {{ $item->added_by ?: 'Team' }} • {{ $item->created_at?->diffForHumans() }}
                                </span>
                            </div>
                            <h3 class="text-sm font-bold text-white leading-snug">
                                {{ $item->question }}
                            </h3>
                        </div>
                        <div class="flex items-center gap-1.5 shrink-0">
                            <button @click="openEdit({{ json_encode($item) }})" class="p-2 rounded-lg bg-dark-700 hover:bg-dark-600 text-slate-300 hover:text-white transition-colors" title="Edit Q&A">
                                <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"></path></svg>
                            </button>
                            <form action="{{ route('knowledge-base.destroy', $item) }}" method="POST" onsubmit="return confirm('Delete this question and answer from Knowledge Base?');" class="inline">
                                @csrf
                                @method('DELETE')
                                <button type="submit" class="p-2 rounded-lg bg-dark-700 hover:bg-rose-500/20 text-slate-400 hover:text-rose-400 transition-colors" title="Delete">
                                    <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"></path></svg>
                                </button>
                            </form>
                        </div>
                    </div>

                    <!-- Answer Box -->
                    <div class="p-3.5 rounded-xl bg-dark-900/60 border border-white/5 text-xs text-slate-300 leading-relaxed font-mono whitespace-pre-wrap">
                        {{ $item->answer }}
                    </div>
                </div>
            @endforeach
        </div>

        <div class="mt-4">
            {{ $items->links() }}
        </div>
    @endif

    <!-- Add Modal -->
    <div x-show="addModalOpen" x-cloak class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-dark-950/80 backdrop-blur-sm">
        <div @click.away="addModalOpen = false" class="glass-panel w-full max-w-lg p-6 rounded-2xl border border-white/10 bg-dark-900 shadow-2xl space-y-4">
            <div class="flex items-center justify-between pb-3 border-b border-white/5">
                <h3 class="text-base font-bold text-white flex items-center gap-2">
                    <span class="w-2 h-2 rounded-full bg-emerald-400"></span>
                    <span>Add New Knowledge Base Q&A</span>
                </h3>
                <button @click="addModalOpen = false" class="text-slate-400 hover:text-white">
                    <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"></path></svg>
                </button>
            </div>
            <form action="{{ route('knowledge-base.store') }}" method="POST" class="space-y-4">
                @csrf
                <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                        <label class="block text-xs font-semibold text-slate-300 mb-1">Category</label>
                        <input type="text" name="category" placeholder="e.g. Plans, Pricing, Delivery, General" class="w-full px-3 py-2 text-xs rounded-xl bg-dark-800 border border-white/10 text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500/50">
                    </div>
                    <div>
                        <label class="block text-xs font-semibold text-slate-300 mb-1">Your Name / Agent ID (Optional)</label>
                        <input type="text" name="added_by" value="{{ Auth::user()?->name ?? '' }}" placeholder="e.g. Sarah, Agent 5" class="w-full px-3 py-2 text-xs rounded-xl bg-dark-800 border border-white/10 text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500/50">
                    </div>
                </div>
                <div>
                    <label class="block text-xs font-semibold text-slate-300 mb-1">Question <span class="text-rose-400">*</span></label>
                    <textarea name="question" rows="2" required placeholder="Enter customer question..." class="w-full px-3 py-2 text-xs rounded-xl bg-dark-800 border border-white/10 text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500/50"></textarea>
                </div>
                <div>
                    <label class="block text-xs font-semibold text-slate-300 mb-1">Answer / Response <span class="text-rose-400">*</span></label>
                    <textarea name="answer" rows="4" required placeholder="Enter the recommended, factual answer..." class="w-full px-3 py-2 text-xs rounded-xl bg-dark-800 border border-white/10 text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500/50"></textarea>
                </div>
                <div class="flex items-center justify-end gap-3 pt-2">
                    <button type="button" @click="addModalOpen = false" class="px-4 py-2 text-xs rounded-xl bg-dark-800 hover:bg-dark-700 text-slate-300 font-semibold border border-white/10">Cancel</button>
                    <button type="submit" class="px-4 py-2 text-xs rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold shadow-md shadow-emerald-500/20">Save Q&A</button>
                </div>
            </form>
        </div>
    </div>

    <!-- Edit Modal -->
    <div x-show="editModalOpen" x-cloak class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-dark-950/80 backdrop-blur-sm">
        <div @click.away="editModalOpen = false" class="glass-panel w-full max-w-lg p-6 rounded-2xl border border-white/10 bg-dark-900 shadow-2xl space-y-4">
            <div class="flex items-center justify-between pb-3 border-b border-white/5">
                <h3 class="text-base font-bold text-white flex items-center gap-2">
                    <span class="w-2 h-2 rounded-full bg-indigo-400"></span>
                    <span>Edit Knowledge Base Q&A</span>
                </h3>
                <button @click="editModalOpen = false" class="text-slate-400 hover:text-white">
                    <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"></path></svg>
                </button>
            </div>
            <form :action="'/knowledge-base/' + editId" method="POST" class="space-y-4">
                @csrf
                @method('PUT')
                <div>
                    <label class="block text-xs font-semibold text-slate-300 mb-1">Category</label>
                    <input type="text" name="category" x-model="editCategory" class="w-full px-3 py-2 text-xs rounded-xl bg-dark-800 border border-white/10 text-white focus:outline-none focus:border-indigo-500/50">
                </div>
                <div>
                    <label class="block text-xs font-semibold text-slate-300 mb-1">Question <span class="text-rose-400">*</span></label>
                    <textarea name="question" rows="2" required x-model="editQuestion" class="w-full px-3 py-2 text-xs rounded-xl bg-dark-800 border border-white/10 text-white focus:outline-none focus:border-indigo-500/50"></textarea>
                </div>
                <div>
                    <label class="block text-xs font-semibold text-slate-300 mb-1">Answer / Response <span class="text-rose-400">*</span></label>
                    <textarea name="answer" rows="4" required x-model="editAnswer" class="w-full px-3 py-2 text-xs rounded-xl bg-dark-800 border border-white/10 text-white focus:outline-none focus:border-indigo-500/50"></textarea>
                </div>
                <div class="flex items-center justify-end gap-3 pt-2">
                    <button type="button" @click="editModalOpen = false" class="px-4 py-2 text-xs rounded-xl bg-dark-800 hover:bg-dark-700 text-slate-300 font-semibold border border-white/10">Cancel</button>
                    <button type="submit" class="px-4 py-2 text-xs rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold shadow-md shadow-indigo-500/20">Update Q&A</button>
                </div>
            </form>
        </div>
    </div>
</div>
@endsection
