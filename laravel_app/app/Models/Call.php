<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;
use Illuminate\Database\Eloquent\Relations\HasMany;

class Call extends Model
{
    protected $fillable = [
        'call_uuid',
        'campaign_id',
        'bot_id',
        'agent_name',
        'dialer_source',
        'started_at',
        'ended_at',
        'duration_seconds',
        'status',
        'disposition',
        'audit_status',
        'unanswered_count',
        'audited_at',
        'audit_notes',
        'lead_data',
        'total_turns',
    ];

    protected $casts = [
        'started_at' => 'datetime',
        'ended_at' => 'datetime',
        'audited_at' => 'datetime',
        'duration_seconds' => 'integer',
        'total_turns' => 'integer',
        'unanswered_count' => 'integer',
        'lead_data' => 'array',
    ];

    public function bot(): BelongsTo
    {
        return $this->belongsTo(Bot::class);
    }

    public function campaign(): BelongsTo
    {
        return $this->belongsTo(CampaignPrompt::class, 'campaign_id');
    }

    public function transcripts(): HasMany
    {
        return $this->hasMany(CallTranscript::class, 'call_id')->orderBy('turn_order', 'asc');
    }

    public function unansweredQuestions(): HasMany
    {
        return $this->hasMany(UnansweredQuestion::class, 'call_id');
    }
}
