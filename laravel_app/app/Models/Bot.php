<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;
use Illuminate\Database\Eloquent\Relations\HasMany;

class Bot extends Model
{
    protected $fillable = [
        'bot_code',
        'name',
        'script_id',
        'voice_persona',
        'status',
        'last_heartbeat_at',
        'current_call_uuid',
        'live_lead_data',
        'live_transcripts',
        'total_calls_count',
        'total_leads_count',
    ];

    protected $casts = [
        'last_heartbeat_at' => 'datetime',
        'live_lead_data' => 'array',
        'live_transcripts' => 'array',
        'total_calls_count' => 'integer',
        'total_leads_count' => 'integer',
    ];

    public function script(): BelongsTo
    {
        return $this->belongsTo(Script::class);
    }

    public function calls(): HasMany
    {
        return $this->hasMany(Call::class);
    }

    /**
     * Cloned voice persona options with display name and preview file path.
     */
    public static function personaList(): array
    {
        return [
            'cloned_hina' => [
                'name' => 'Hina — Cloned Voice (Medium Pitch, Warm & Clear)',
                'audio' => '/audio/personas/cloned_hina.wav',
                'gender' => 'Female',
                'badge' => 'RunPod RTX 4500 GPU • F5-TTS Cloned Voice',
            ],
            'cloned_sarah' => [
                'name' => 'Sarah — Cloned Voice (Natural & Friendly Sales Persona)',
                'audio' => '/audio/personas/cloned_sarah.wav',
                'gender' => 'Female',
                'badge' => 'RunPod RTX 4500 GPU • F5-TTS Cloned Voice',
            ],
            'cloned_female_warm' => [
                'name' => 'Warm Female — Cloned Voice (Calm & Professional Closer)',
                'audio' => '/audio/personas/cloned_female_warm.wav',
                'gender' => 'Female',
                'badge' => 'RunPod RTX 4500 GPU • F5-TTS Cloned Voice',
            ],
        ];
    }

    /**
     * Generates a unique 6-digit random numeric bot code.
     */
    public static function generateUniqueCode(): string
    {
        do {
            $code = str_pad((string) random_int(100000, 999999), 6, '0', STR_PAD_LEFT);
        } while (static::where('bot_code', $code)->exists());

        return $code;
    }

    /**
     * Dynamically determines whether the bot is currently online based on heartbeat.
     */
    public function getEffectiveStatusAttribute(): string
    {
        if (!$this->last_heartbeat_at) {
            return 'offline';
        }

        // If no heartbeat in last 20 seconds, mark as offline
        if ($this->last_heartbeat_at->diffInSeconds(now()) > 20) {
            return 'offline';
        }

        return $this->status ?: 'online';
    }
}
