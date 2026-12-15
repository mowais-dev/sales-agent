<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class CallTranscript extends Model
{
    protected $fillable = [
        'call_id',
        'turn_order',
        'speaker',
        'message',
        'latency_ms',
    ];

    protected $casts = [
        'turn_order' => 'integer',
        'latency_ms' => 'integer',
    ];

    public function call(): BelongsTo
    {
        return $this->belongsTo(Call::class, 'call_id');
    }
}
