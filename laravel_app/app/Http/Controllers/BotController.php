<?php

namespace App\Http\Controllers;

use Illuminate\Http\Request;
use App\Models\Bot;
use App\Models\Script;

class BotController extends Controller
{
    public function index()
    {
        $bots = Bot::with('script')->latest()->get();
        return view('bots.index', [
            'bots' => $bots,
            'personas' => Bot::personaList(),
        ]);
    }

    public function create()
    {
        $scripts = Script::where('is_active', true)->get();
        $suggestedCode = Bot::generateUniqueCode();
        $personas = Bot::personaList();

        return view('bots.create', [
            'scripts' => $scripts,
            'suggestedCode' => $suggestedCode,
            'personas' => $personas,
        ]);
    }

    public function store(Request $request)
    {
        $validated = $request->validate([
            'bot_code' => 'required|string|size:6|unique:bots,bot_code',
            'name' => 'required|string|max:100',
            'script_id' => 'nullable|exists:scripts,id',
            'voice_persona' => 'required|string',
        ]);

        $bot = Bot::create([
            'bot_code' => $validated['bot_code'],
            'name' => $validated['name'],
            'script_id' => $validated['script_id'] ?? null,
            'voice_persona' => $validated['voice_persona'],
            'status' => 'offline',
        ]);

        return redirect()->route('bots.index')
            ->with('success', "Bot '{$bot->name}' created successfully with 6-digit ID: {$bot->bot_code}!");
    }

    public function edit(Bot $bot)
    {
        $scripts = Script::where('is_active', true)->get();
        $personas = Bot::personaList();

        return view('bots.edit', [
            'bot' => $bot,
            'scripts' => $scripts,
            'personas' => $personas,
        ]);
    }

    public function update(Request $request, Bot $bot)
    {
        $validated = $request->validate([
            'name' => 'required|string|max:100',
            'script_id' => 'nullable|exists:scripts,id',
            'voice_persona' => 'required|string',
        ]);

        $bot->update($validated);

        return redirect()->route('bots.index')
            ->with('success', "Bot '{$bot->name}' updated successfully!");
    }

    public function destroy(Bot $bot)
    {
        $name = $bot->name;
        $bot->delete();

        return redirect()->route('bots.index')
            ->with('success', "Bot '{$name}' deleted successfully!");
    }
}
