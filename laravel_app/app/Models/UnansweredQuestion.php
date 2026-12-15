<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class UnansweredQuestion extends Model
{
    protected $fillable = [
        'script_id',
        'campaign_id',
        'lead_phone',
        'call_id',
        'question',
        'normalized_question',
        'asked_count',
        'status',
        'approved_answer',
        'last_asked_at',
    ];

    protected $casts = [
        'asked_count' => 'integer',
        'last_asked_at' => 'datetime',
    ];

    public function script(): BelongsTo
    {
        return $this->belongsTo(Script::class);
    }

    public static function normalize(string $text): string
    {
        $clean = mb_strtolower(trim($text));
        $clean = preg_replace('/[^\p{L}\p{N}\s]/u', ' ', $clean);
        $clean = preg_replace('/\s+/', ' ', $clean);
        return trim(substr($clean, 0, 250));
    }
}

