<?php

namespace Database\Seeders;

use Illuminate\Database\Seeder;
use App\Models\CampaignPrompt;
use App\Models\Call;
use App\Models\CallTranscript;

class VoiceSystemSeeder extends Seeder
{
    public function run(): void
    {
        // 1. Create Default Active Campaign Prompt
        $campaign = CampaignPrompt::create([
            'campaign_name' => 'Rogers Telecom - Q4 Device Loyalty Campaign',
            'bot_name' => 'Jenny',
            'company_name' => 'Rogers Telecom',
            'system_prompt' => "You are Jenny, a friendly outbound sales agent calling from Rogers Telecom. Rogers is currently running a loyalty promotion offering either the new iPhone 17 Pro or Samsung S25 Ultra, along with unlimited calling & texting in USA, Canada, and Mexico plus 100 GB of data, all for $50/month. Your goal is to guide the user naturally through choosing a device, collecting their full name, mailing address, and email address for delivery confirmation. Keep all responses spoken out loud, natural, polite, and under 25 words per turn.",
            'temperature' => 0.50,
            'max_tokens' => 45,
            'version' => 1,
            'is_active' => true,
        ]);

        // 2. Demo Call 1: Successful Device Booking
        $call1 = Call::create([
            'call_uuid' => 'call_' . date('Ymd') . '_a91b2c',
            'campaign_id' => $campaign->id,
            'agent_name' => 'Jenny',
            'dialer_source' => 'VICIdial_Web_Desk1',
            'started_at' => now()->subMinutes(25),
            'ended_at' => now()->subMinutes(22),
            'duration_seconds' => 180,
            'status' => 'completed',
            'total_turns' => 6,
        ]);

        $transcripts1 = [
            ['turn_order' => 1, 'speaker' => 'bot', 'message' => "Hi there! This is Jenny calling from Rogers Telecom loyalty rewards. Am I speaking with the account holder?", 'latency_ms' => 68],
            ['turn_order' => 2, 'speaker' => 'user', 'message' => "Yes, this is him. What is this call about?", 'latency_ms' => 240],
            ['turn_order' => 3, 'speaker' => 'bot', 'message' => "We are reaching out with an exclusive promotion! You're eligible for a brand new iPhone 17 Pro or Galaxy S25 with 100GB of 5G data for just $50 a month.", 'latency_ms' => 115],
            ['turn_order' => 4, 'speaker' => 'user', 'message' => "That sounds pretty good actually. Is the iPhone in black?", 'latency_ms' => 310],
            ['turn_order' => 5, 'speaker' => 'bot', 'message' => "Yes! We have Space Black available. Would you like me to reserve that device and confirm your delivery details?", 'latency_ms' => 92],
            ['turn_order' => 6, 'speaker' => 'user', 'message' => "Yes please, my name is David Miller.", 'latency_ms' => 285],
        ];

        foreach ($transcripts1 as $t) {
            CallTranscript::create(array_merge($t, ['call_id' => $call1->id]));
        }

        // 3. Demo Call 2: Quick Objection & Polite Close
        $call2 = Call::create([
            'call_uuid' => 'call_' . date('Ymd') . '_d83e4f',
            'campaign_id' => $campaign->id,
            'agent_name' => 'Jenny',
            'dialer_source' => 'VICIdial_Web_Desk2',
            'started_at' => now()->subMinutes(14),
            'ended_at' => now()->subMinutes(13),
            'duration_seconds' => 65,
            'status' => 'completed',
            'total_turns' => 4,
        ]);

        $transcripts2 = [
            ['turn_order' => 1, 'speaker' => 'bot', 'message' => "Hello! This is Jenny from Rogers Telecom. How are you doing today?", 'latency_ms' => 74],
            ['turn_order' => 2, 'speaker' => 'user', 'message' => "I am busy driving right now, please take me off your calling list.", 'latency_ms' => 295],
            ['turn_order' => 3, 'speaker' => 'bot', 'message' => "I completely understand and apologize for the interruption. Drive safely and I will remove your number right away.", 'latency_ms' => 88],
            ['turn_order' => 4, 'speaker' => 'user', 'message' => "Thanks, bye.", 'latency_ms' => 180],
        ];

        foreach ($transcripts2 as $t) {
            CallTranscript::create(array_merge($t, ['call_id' => $call2->id]));
        }

        // 4. Demo Call 3: Plan Inquiry
        $call3 = Call::create([
            'call_uuid' => 'call_' . date('Ymd') . '_f12c9a',
            'campaign_id' => $campaign->id,
            'agent_name' => 'Jenny',
            'dialer_source' => 'VICIdial_Web_Desk1',
            'started_at' => now()->subMinutes(5),
            'ended_at' => now()->subMinutes(3),
            'duration_seconds' => 120,
            'status' => 'completed',
            'total_turns' => 4,
        ]);

        $transcripts3 = [
            ['turn_order' => 1, 'speaker' => 'bot', 'message' => "Hi! My name is Jenny from Rogers Telecom loyalty care. Do you have a quick moment?", 'latency_ms' => 71],
            ['turn_order' => 2, 'speaker' => 'user', 'message' => "Does your $50 loyalty plan include free roaming in the United States?", 'latency_ms' => 265],
            ['turn_order' => 3, 'speaker' => 'bot', 'message' => "Yes, absolutely! It includes full unlimited calling, texting, and 5G data across the US, Canada, and Mexico without extra roaming fees.", 'latency_ms' => 104],
            ['turn_order' => 4, 'speaker' => 'user', 'message' => "Great, send me an email with the contract overview.", 'latency_ms' => 230],
        ];

        foreach ($transcripts3 as $t) {
            CallTranscript::create(array_merge($t, ['call_id' => $call3->id]));
        }
    }
}
