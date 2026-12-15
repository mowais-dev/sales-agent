<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Database\Eloquent\Model;

class Callback extends Model
{
    use HasFactory;

    protected $fillable = [
        'call_id',
        'phone_number',
        'customer_name',
        'campaign_name',
        'bot_name',
        'bot_code',
        'callback_time_slot',
        'scheduled_at',
        'customer_request',
        'status',
        'assigned_agent',
        'agent_notes',
    ];

    protected $casts = [
        'scheduled_at' => 'datetime',
    ];

    /**
     * The associated call session (if ingested).
     */
    public function call(): \Illuminate\Database\Eloquent\Relations\BelongsTo
    {
        return $this->belongsTo(Call::class);
    }

    /**
     * Scope for pending callbacks.
     */
    public function scopePending($query)
    {
        return $query->where('status', 'pending');
    }
}
