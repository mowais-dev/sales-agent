<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\HasMany;

class Script extends Model
{
    protected $fillable = [
        'name',
        'company_name',
        'greeting',
        'pitch',
        'system_prompt',
        'faqs',
        'is_active',
    ];

    protected $casts = [
        'faqs' => 'array',
        'is_active' => 'boolean',
    ];

    public function tasks(): HasMany
    {
        return $this->hasMany(ScriptTask::class)->orderBy('step_order');
    }

    public function bots(): HasMany
    {
        return $this->hasMany(Bot::class);
    }
}
