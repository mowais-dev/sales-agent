@extends('layouts.app')

@section('title', 'Deploy New AI Bot — Dynamic Solutions SMS')

@section('content')
<div class="max-w-2xl mx-auto space-y-6">
    <div class="flex items-center justify-between">
        <div>
            <h1 class="text-2xl font-extrabold text-white tracking-tight">Deploy New Voice Bot</h1>
            <p class="text-xs text-slate-400 mt-1 font-mono">Assign identity, voice persona, and campaign script</p>
        </div>
        <a href="{{ route('bots.index') }}" class="text-xs text-slate-400 hover:text-white transition-colors">
            &larr; Back to Bots
        </a>
    </div>

    <form method="POST" action="{{ route('bots.store') }}" class="glass-panel p-6 rounded-2xl border border-white/10 space-y-6">
        @csrf

        <!-- 6-Digit Activation Code -->
        <div>
            <label class="block text-xs font-mono uppercase text-slate-400 tracking-wider mb-2">
                6-Digit Bot Activation Code
            </label>
            <div class="flex items-center gap-3">
                <input 
                    type="text" 
                    name="bot_code" 
                    value="{{ old('bot_code', $suggestedCode) }}" 
                    required 
                    maxlength="6"
                    class="bg-dark-800 border border-white/10 rounded-xl px-4 py-2.5 text-base font-mono font-bold tracking-widest text-brand-300 w-44 focus:outline-none focus:border-brand-500"
                />
                <span class="text-xs text-slate-400">
                    Paste this 6-digit code into Python when launching this bot.
                </span>
            </div>
            @error('bot_code') <p class="text-xs text-rose-400 mt-1">{{ $message }}</p> @enderror
        </div>

        <!-- Bot Name -->
        <div>
            <label class="block text-xs font-mono uppercase text-slate-400 tracking-wider mb-2">
                Bot Persona Name
            </label>
            <input 
                type="text" 
                name="name" 
                value="{{ old('name') }}" 
                placeholder="e.g. Jenny, Christopher, Arthur..." 
                required 
                class="w-full bg-dark-800 border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-brand-500"
            />
            @error('name') <p class="text-xs text-rose-400 mt-1">{{ $message }}</p> @enderror
        </div>

        <!-- Voice Persona Selection with Audio Previews -->
        <div>
            <label class="block text-xs font-mono uppercase text-slate-400 tracking-wider mb-2">
                Select Client Voice Persona
            </label>
            <div class="space-y-3">
                @foreach($personas as $key => $p)
                    <label class="flex items-center justify-between p-3.5 rounded-xl bg-dark-800/80 border border-white/5 hover:border-brand-500/40 cursor-pointer transition-all">
                        <div class="flex items-center gap-3">
                            <input 
                                type="radio" 
                                name="voice_persona" 
                                value="{{ $key }}" 
                                {{ (old('voice_persona', 'cloned_hina') === $key) ? 'checked' : '' }}
                                class="w-4 h-4 text-brand-600 focus:ring-brand-500 border-white/20 bg-dark-700"
                            />
                            <div>
                                <span class="text-sm font-bold text-white block">{{ $p['name'] }}</span>
                                <span class="text-[11px] text-slate-400 font-mono">{{ $p['gender'] }} • {{ $p['badge'] }}</span>
                            </div>
                        </div>
                        @if(!empty($p['audio']))
                            <button 
                                type="button"
                                id="create-preview-{{ $loop->index }}"
                                onclick="playPersonaPreview('{{ $p['audio'] }}', 'create-preview-{{ $loop->index }}')"
                                class="persona-play-btn text-xs px-3 py-1 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-slate-300 transition-colors">
                                ▶️ Play Preview
                            </button>
                        @endif
                    </label>
                @endforeach
            </div>
            @error('voice_persona') <p class="text-xs text-rose-400 mt-1">{{ $message }}</p> @enderror
        </div>

        <!-- Assigned Campaign Script -->
        <div>
            <label class="block text-xs font-mono uppercase text-slate-400 tracking-wider mb-2">
                Assigned Campaign Script
            </label>
            <select 
                name="script_id" 
                class="w-full bg-dark-800 border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-brand-500">
                <option value="">-- No Script Assigned (Idle) --</option>
                @foreach($scripts as $script)
                    <option value="{{ $script->id }}" {{ old('script_id') == $script->id ? 'selected' : '' }}>
                        {{ $script->name }} ({{ $script->tasks->count() }} tasks)
                    </option>
                @endforeach
            </select>
            @error('script_id') <p class="text-xs text-rose-400 mt-1">{{ $message }}</p> @enderror
        </div>

        <!-- Submit Button -->
        <div class="flex items-center justify-end gap-3 pt-4 border-t border-white/10">
            <a href="{{ route('bots.index') }}" class="px-4 py-2 rounded-xl text-slate-400 hover:text-white text-xs font-semibold transition-colors">
                Cancel
            </a>
            <button type="submit" class="px-5 py-2.5 rounded-xl bg-brand-600 hover:bg-brand-700 text-white text-xs font-bold transition-all shadow-lg shadow-brand-600/30">
                Save & Deploy Bot
            </button>
        </div>
    </form>
</div>
@endsection
