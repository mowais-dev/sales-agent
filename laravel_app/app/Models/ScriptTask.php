<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class ScriptTask extends Model
{
    protected $fillable = [
        'script_id',
        'step_order',
        'goal_name',
        'slot_key',
        'instruction',
    ];

    protected $casts = [
        'step_order' => 'integer',
    ];

    public function script(): BelongsTo
    {
        return $this->belongsTo(Script::class);
    }
}
