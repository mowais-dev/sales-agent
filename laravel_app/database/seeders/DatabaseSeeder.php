<?php

namespace Database\Seeders;

use App\Models\User;
use Illuminate\Database\Console\Seeds\WithoutModelEvents;
use Illuminate\Database\Seeder;

class DatabaseSeeder extends Seeder
{
    use WithoutModelEvents;

    /**
     * Seed the application's database.
     */
    public function run(): void
    {
        User::updateOrCreate(
            ['email' => 'abbas@dynamicsolutions.com'],
            [
                'name' => 'Abbas',
                'password' => bcrypt('DynamicAdmin2026!#'),
            ]
        );

        $this->call([
            BotSystemSeeder::class,
            VoiceSystemSeeder::class
        ]);
    }
}
