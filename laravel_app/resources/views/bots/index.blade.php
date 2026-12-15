@extends('layouts.app')

@section('title', 'Bots Fleet Management — Dynamic Solutions SMS')

@section('content')
<div class="space-y-6">
    <div class="flex items-center justify-between">
        <div>
            <h1 class="text-2xl font-extrabold text-white tracking-tight">AI Bots Management</h1>
            <p class="text-xs text-slate-400 mt-1 font-mono">Create and deploy agents with assigned voice personas and campaign scripts</p>
        </div>
        <a href="{{ route('bots.create') }}" class="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold transition-all shadow-lg shadow-emerald-600/30 flex items-center gap-2">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M12 4v16m8-8H4"></path></svg>
            Create New Bot
        </a>
    </div>

    <div class="glass-panel rounded-2xl p-6 border border-white/10 space-y-4">
        <div class="overflow-x-auto">
            <table class="w-full text-left text-xs">
                <thead>
                    <tr class="border-b border-white/10 text-slate-400 uppercase tracking-wider text-[11px] font-mono">
                        <th class="py-3 px-4">Bot Name</th>
                        <th class="py-3 px-4">6-Digit Activation Code</th>
                        <th class="py-3 px-4">Voice Persona</th>
                        <th class="py-3 px-4">Assigned Campaign Script</th>
                        <th class="py-3 px-4">Status</th>
                        <th class="py-3 px-4 text-right">Actions</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-white/5">
                    @forelse($bots as $bot)
                        @php
                            $persona = $personas[$bot->voice_persona] ?? null;
                            $status = $bot->effective_status;
                        @endphp
                        <tr class="hover:bg-white/[0.02] transition-colors">
                            <td class="py-3.5 px-4 font-bold text-white flex items-center gap-3">
                                <div class="w-9 h-9 rounded-xl bg-gradient-to-tr from-brand-600 to-indigo-600 flex items-center justify-center font-extrabold text-white text-sm shadow-md">
                                    {{ substr($bot->name, 0, 1) }}
                                </div>
                                <div>
                                    <div class="font-bold text-white text-sm">{{ $bot->name }}</div>
                                    <div class="text-[10px] text-slate-400 font-mono">ID: #{{ $bot->id }}</div>
                                </div>
                            </td>

                            <td class="py-3.5 px-4 font-mono">
                                <button 
                                    id="btn-code-{{ $bot->id }}"
                                    onclick="copyToClipboard('{{ $bot->bot_code }}', 'btn-code-{{ $bot->id }}')" 
                                    class="px-3 py-1 rounded bg-dark-700 hover:bg-dark-600 border border-white/10 text-brand-300 font-bold tracking-widest text-xs flex items-center gap-2">
                                    <span>{{ $bot->bot_code }}</span>
                                    <svg class="w-3.5 h-3.5 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 5H6a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2v-1M8 5a2 2 0 002 2h2a2 2 0 002-2M8 5a2 2 0 012-2h2a2 2 0 012 2m0 0h2a2 2 0 012 2v3m2 4H10m0 0l3-3m-3 3l3 3"></path></svg>
                                </button>
                            </td>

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

                            <td class="py-3.5 px-4">
                                @if($bot->script)
                                    <span class="text-indigo-300 font-semibold">{{ $bot->script->name }}</span>
                                @else
                                    <span class="text-slate-500 italic">No script</span>
                                @endif
                            </td>

                            <td class="py-3.5 px-4">
                                @if($status === 'on_call')
                                    <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-blue-500/10 text-blue-400 border border-blue-500/20 animate-pulse">
                                        <span class="w-1.5 h-1.5 rounded-full bg-blue-400"></span> ON CALL
                                    </span>
                                @elseif($status === 'online')
                                    <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                                        <span class="w-1.5 h-1.5 rounded-full bg-emerald-400"></span> ONLINE
                                    </span>
                                @else
                                    <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold bg-slate-700/30 text-slate-400 border border-slate-700/40">
                                        <span class="w-1.5 h-1.5 rounded-full bg-slate-500"></span> OFFLINE
                                    </span>
                                @endif
                            </td>

                            <td class="py-3.5 px-4 text-right">
                                <div class="flex items-center justify-end gap-2">
                                    <a href="{{ route('bots.edit', $bot) }}" class="px-2.5 py-1 rounded bg-white/5 hover:bg-white/10 text-slate-300 font-medium text-xs transition-colors">
                                        Edit
                                    </a>
                                    <form method="POST" action="{{ route('bots.destroy', $bot) }}" onsubmit="return confirm('Are you sure you want to delete this bot?');">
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
                                No bots found. Deploy your first bot!
                            </td>
                        </tr>
                    @endforelse
                </tbody>
            </table>
        </div>
    </div>
</div>
@endsection
