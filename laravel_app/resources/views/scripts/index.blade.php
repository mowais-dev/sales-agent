@extends('layouts.app')

@section('title', 'Campaign Scripts & Tasks — Dynamic Solutions SMS')

@section('content')
<div class="space-y-6">
    <div class="flex items-center justify-between">
        <div>
            <h1 class="text-2xl font-extrabold text-white tracking-tight">Campaign Scripts & Goals</h1>
            <p class="text-xs text-slate-400 mt-1 font-mono">Design sales pitches, objection handling FAQs, and sequential conversational tasks</p>
        </div>
        <a href="{{ route('scripts.create') }}" class="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold transition-all shadow-lg shadow-indigo-600/30 flex items-center gap-2">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M12 4v16m8-8H4"></path></svg>
            Create New Script
        </a>
    </div>

    <div class="glass-panel rounded-2xl p-6 border border-white/10 space-y-4">
        <div class="overflow-x-auto">
            <table class="w-full text-left text-xs">
                <thead>
                    <tr class="border-b border-white/10 text-slate-400 uppercase tracking-wider text-[11px] font-mono">
                        <th class="py-3 px-4">Campaign Name</th>
                        <th class="py-3 px-4">Company Entity</th>
                        <th class="py-3 px-4">Sequential Tasks</th>
                        <th class="py-3 px-4">Assigned Bots</th>
                        <th class="py-3 px-4">Objection FAQs</th>
                        <th class="py-3 px-4 text-right">Actions</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-white/5">
                    @forelse($scripts as $script)
                        <tr class="hover:bg-white/[0.02] transition-colors">
                            <td class="py-3.5 px-4 font-bold text-white">
                                <div class="font-bold text-white text-sm">{{ $script->name }}</div>
                                <div class="text-[10px] text-slate-400 font-mono">Script ID: #{{ $script->id }}</div>
                            </td>

                            <td class="py-3.5 px-4 font-semibold text-slate-300">
                                {{ $script->company_name }}
                            </td>

                            <td class="py-3.5 px-4">
                                <span class="px-2.5 py-1 rounded bg-indigo-500/10 text-indigo-400 border border-indigo-500/20 font-bold font-mono text-[11px]">
                                    {{ $script->tasks_count }} Tasks
                                </span>
                            </td>

                            <td class="py-3.5 px-4">
                                <span class="px-2.5 py-1 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 font-bold font-mono text-[11px]">
                                    {{ $script->bots_count }} {{ Str::plural('Bot', $script->bots_count) }}
                                </span>
                            </td>

                            <td class="py-3.5 px-4 font-mono text-slate-400 text-[11px]">
                                {{ is_array($script->faqs) ? count($script->faqs) : 0 }} objection rules
                            </td>

                            <td class="py-3.5 px-4 text-right">
                                <div class="flex items-center justify-end gap-2">
                                    <a href="{{ route('scripts.edit', $script) }}" class="px-2.5 py-1 rounded bg-white/5 hover:bg-white/10 text-slate-300 font-medium text-xs transition-colors">
                                        Edit
                                    </a>
                                    <form method="POST" action="{{ route('scripts.destroy', $script) }}" onsubmit="return confirm('Delete this script? Bots assigned to it will be unassigned.');">
                                        @csrf
                                        @method('DELETE')
                                        <button type="submit" class="px-2.5 py-1 rounded bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 font-medium text-xs transition-colors">
                                            Delete
                                        </button>
                                    </form>
                                </div>
                            </td>
                        </tr>
                    @empty
                        <tr>
                            <td colspan="6" class="py-8 text-center text-slate-500">
                                No campaign scripts found. Create your first campaign script!
                            </td>
                        </tr>
                    @endforelse
                </tbody>
            </table>
        </div>
    </div>
</div>
@endsection
