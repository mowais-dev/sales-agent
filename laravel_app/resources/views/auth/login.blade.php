<!DOCTYPE html>
<html lang="en" class="dark">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Sign In — Dynamic Solutions SMS</title>
    <link rel="icon" type="image/png" href="/icons/icon-48.png">
    
    <!-- Fonts -->
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
    
    <!-- Tailwind CSS -->
    <script src="https://cdn.tailwindcss.com"></script>
    <script>
        tailwind.config = {
            darkMode: 'class',
            theme: {
                extend: {
                    fontFamily: {
                        sans: ['"Plus Jakarta Sans"', 'sans-serif'],
                        mono: ['"JetBrains Mono"', 'monospace'],
                    },
                    colors: {
                        brand: {
                            50: '#fef2f2',
                            100: '#fee2e2',
                            500: '#ef4444',
                            600: '#e31837',
                            700: '#b91c1c',
                        },
                        dark: {
                            900: '#070b14',
                            800: '#0d1322',
                            700: '#141d33',
                            600: '#1e2942',
                            500: '#2b3956',
                        }
                    }
                }
            }
        }
    </script>
    <!-- Alpine.js -->
    <script defer src="https://cdn.jsdelivr.net/npm/alpinejs@3.x.x/dist/cdn.min.js"></script>
    <style>
        body {
            background-color: #070b14;
            background-image: 
                radial-gradient(at 0% 0%, rgba(227, 24, 55, 0.15) 0px, transparent 50%),
                radial-gradient(at 100% 0%, rgba(2, 132, 199, 0.10) 0px, transparent 50%),
                radial-gradient(at 50% 100%, rgba(15, 23, 42, 0.8) 0px, transparent 100%);
            background-attachment: fixed;
        }
        .glass-panel {
            background: rgba(13, 19, 34, 0.80);
            backdrop-filter: blur(20px);
            -webkit-backdrop-filter: blur(20px);
            border: 1px solid rgba(255, 255, 255, 0.10);
        }
        .glow-red {
            box-shadow: 0 0 30px -5px rgba(227, 24, 55, 0.35);
        }
        [x-cloak] { display: none !important; }
    </style>
</head>
<body class="text-slate-200 antialiased min-h-screen flex items-center justify-center p-4 font-sans selection:bg-brand-600 selection:text-white" x-data="{ showPassword: false }">

    <div class="w-full max-w-md space-y-6">
        <!-- Logo and Branding Header -->
        <div class="text-center space-y-3">
            <div class="inline-flex items-center justify-center p-3 rounded-2xl bg-dark-800/80 border border-white/10 shadow-xl glow-red">
                <img src="/icons/icon-48.png" alt="Dynamic Solutions SMS" class="w-12 h-12 rounded-xl object-contain">
            </div>
            <div>
                <h1 class="text-2xl font-extrabold text-white tracking-tight flex items-center justify-center gap-2">
                    Dynamic Solutions <span class="text-brand-500 font-black">SMS</span>
                </h1>
                <p class="text-xs text-slate-400 font-mono mt-1">Autonomous AI Sales System & Control Room</p>
            </div>
        </div>

        <!-- Login Card -->
        <div class="glass-panel p-8 rounded-3xl shadow-2xl relative overflow-hidden">
            <!-- Subtle accent top bar -->
            <div class="absolute top-0 left-0 right-0 h-1 bg-gradient-to-r from-brand-600 via-rose-500 to-indigo-600"></div>

            <div class="mb-6">
                <h2 class="text-lg font-bold text-white tracking-tight">System Sign In</h2>
                <p class="text-xs text-slate-400 mt-0.5">Enter your administrative credentials to access the control room</p>
            </div>

            <!-- Flash Error Message -->
            @if ($errors->any())
                <div class="mb-5 p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-start gap-2.5">
                    <svg class="w-4 h-4 text-rose-400 shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg>
                    <span>{{ $errors->first() }}</span>
                </div>
            @endif

            <!-- Success Message -->
            @if (session('success'))
                <div class="mb-5 p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex items-start gap-2.5">
                    <svg class="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"></path></svg>
                    <span>{{ session('success') }}</span>
                </div>
            @endif

            <form method="POST" action="{{ route('login') }}" class="space-y-4">
                @csrf

                <!-- Email Input -->
                <div>
                    <label class="block text-xs font-mono uppercase text-slate-400 tracking-wider mb-1.5" for="email">
                        Administrator Email
                    </label>
                    <div class="relative">
                        <div class="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-500">
                            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 12a4 4 0 10-8 0 4 4 0 008 0zm0 0v1.5a2.5 2.5 0 005 0V12a9 9 0 10-9 9m4.5-1.206a8.959 8.959 0 01-4.5 1.207"></path></svg>
                        </div>
                        <input 
                            id="email"
                            type="email" 
                            name="email" 
                            value="{{ old('email', 'abbas@dynamicsolutions.com') }}" 
                            required 
                            autofocus 
                            autocomplete="username"
                            placeholder="name@company.com"
                            class="w-full bg-dark-900/90 border border-white/10 rounded-xl pl-10 pr-4 py-2.5 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-brand-500 focus:ring-1 focus:ring-brand-500 transition-all font-mono text-xs"
                        />
                    </div>
                </div>

                <!-- Password Input -->
                <div>
                    <label class="block text-xs font-mono uppercase text-slate-400 tracking-wider mb-1.5" for="password">
                        Password
                    </label>
                    <div class="relative">
                        <div class="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-500">
                            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"></path></svg>
                        </div>
                        <input 
                            id="password"
                            :type="showPassword ? 'text' : 'password'" 
                            name="password" 
                            required 
                            autocomplete="current-password"
                            placeholder="••••••••••••••••"
                            class="w-full bg-dark-900/90 border border-white/10 rounded-xl pl-10 pr-11 py-2.5 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-brand-500 focus:ring-1 focus:ring-brand-500 transition-all"
                        />
                        <button 
                            type="button" 
                            @click="showPassword = !showPassword"
                            class="absolute inset-y-0 right-0 pr-3.5 flex items-center text-slate-400 hover:text-white transition-colors"
                            tabindex="-1">
                            <svg x-show="!showPassword" class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"></path><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"></path></svg>
                            <svg x-show="showPassword" x-cloak class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l18 18"></path></svg>
                        </button>
                    </div>
                </div>

                <!-- Remember Me & Forgot -->
                <div class="flex items-center justify-between pt-1">
                    <label class="flex items-center gap-2 cursor-pointer select-none">
                        <input 
                            type="checkbox" 
                            name="remember" 
                            checked
                            class="w-4 h-4 rounded bg-dark-900 border-white/20 text-brand-600 focus:ring-brand-500 focus:ring-offset-dark-900 cursor-pointer"
                        />
                        <span class="text-xs text-slate-400">Remember session</span>
                    </label>
                    <span class="text-[11px] font-mono text-slate-500">Authorized Personnel Only</span>
                </div>

                <!-- Submit Button -->
                <button 
                    type="submit" 
                    class="w-full mt-3 py-3 rounded-xl bg-gradient-to-r from-brand-600 to-rose-600 hover:from-brand-500 hover:to-rose-500 text-white font-bold text-xs uppercase tracking-wider transition-all shadow-lg shadow-brand-600/30 hover:shadow-brand-600/50 flex items-center justify-center gap-2">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 16l-4-4m0 0l4-4m-4 4h14m-5 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h7a3 3 0 013 3v1"></path></svg>
                    <span>Sign In to Control Room</span>
                </button>
            </form>

            <!-- Admin Notice Card -->
            <div class="mt-6 pt-5 border-t border-white/5 text-center">
                <div class="p-3 rounded-xl bg-dark-900/60 border border-white/5 text-left space-y-1">
                    <div class="flex items-center justify-between">
                        <span class="text-[10px] uppercase font-mono tracking-wider text-slate-400 font-bold">Admin Account</span>
                        <span class="text-[10px] font-mono px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">Active</span>
                    </div>
                    <div class="text-xs text-slate-300 font-mono flex items-center justify-between">
                        <span>abbas@dynamicsolutions.com</span>
                    </div>
                </div>
            </div>
        </div>

        <!-- Footer -->
        <div class="text-center text-[11px] text-slate-500 font-mono">
            &copy; {{ date('Y') }} Dynamic Solutions SMS &bull; All Rights Reserved
        </div>
    </div>

</body>
</html>
