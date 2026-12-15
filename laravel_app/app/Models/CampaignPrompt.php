<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\HasMany;

class CampaignPrompt extends Model
{
    protected $fillable = [
        'campaign_name',
        'bot_name',
        'company_name',
        'system_prompt',
        'temperature',
        'max_tokens',
        'version',
        'is_active',
    ];

    protected $casts = [
        'temperature' => 'float',
        'max_tokens' => 'integer',
        'version' => 'integer',
        'is_active' => 'boolean',
    ];

    public function calls(): HasMany
    {
        return $this->hasMany(Call::class, 'campaign_id');
    }

    public static function getActive(): ?self
    {
        return static::where('is_active', true)->latest()->first();
    }
}
