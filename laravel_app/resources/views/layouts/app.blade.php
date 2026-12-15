<!DOCTYPE html>
<html lang="en" class="dark">
<head>
    <meta charset="UTF-8">
    <title>@yield('title', 'Dynamic Solutions SMS — Sales Management System')</title>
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
                            600: '#e31837', // Rogers Red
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
                radial-gradient(at 0% 0%, rgba(227, 24, 55, 0.10) 0px, transparent 50%),
                radial-gradient(at 100% 0%, rgba(2, 132, 199, 0.08) 0px, transparent 50%),
                radial-gradient(at 50% 100%, rgba(15, 23, 42, 0.6) 0px, transparent 100%);
            background-attachment: fixed;
        }
        .glass-panel {
            background: rgba(13, 19, 34, 0.75);
            backdrop-filter: blur(16px);
            -webkit-backdrop-filter: blur(16px);
            border: 1px solid rgba(255, 255, 255, 0.08);
        }
        .glass-card {
            background: rgba(20, 29, 51, 0.6);
            backdrop-filter: blur(12px);
            border: 1px solid rgba(255, 255, 255, 0.06);
        }
        .glow-red {
            box-shadow: 0 0 25px -5px rgba(227, 24, 55, 0.4);
        }
        .glow-emerald {
            box-shadow: 0 0 25px -5px rgba(16, 185, 129, 0.4);
        }
        [x-cloak] { display: none !important; }
    </style>
</head>
<body class="text-slate-200 antialiased min-h-screen flex flex-col font-sans selection:bg-brand-600 selection:text-white">

    <!-- Top Navigation Bar -->
    <nav class="sticky top-0 z-40 glass-panel border-b border-white/10 px-6 py-3.5">
        <div class="max-w-7xl mx-auto flex items-center justify-between">
            <div class="flex items-center gap-8">
                <!-- Brand Logo -->
                <a href="{{ route('dashboard') }}" class="flex items-center gap-3 group">
                    <img src="/icons/icon-48.png" alt="Dynamic Solutions SMS" class="w-10 h-10 rounded-xl shadow-lg shadow-brand-600/30 group-hover:scale-105 transition-all object-contain">
                    <div>
                        <div class="flex items-center gap-2">
                            <span class="text-lg font-extrabold tracking-tight text-white">Dynamic Solutions <span class="text-brand-500 font-black">SMS</span></span>
                            <span class="text-[10px] font-bold px-2 py-0.5 rounded-full bg-brand-500/10 text-brand-400 border border-brand-500/20">SALES SYSTEM</span>
                        </div>
                        <p class="text-[11px] text-slate-400 font-mono">Sales Management System</p>
                    </div>
                </a>

            </div>

            <!-- Right Controls: Consolidated Navigation Dropdown & User Auth -->
            <div class="flex items-center gap-4">
                @php
                    $pendingCbCount = \App\Models\Callback::where('status', 'pending')->count();
                    $pendingUqCount = \App\Models\UnansweredQuestion::where('status', 'pending')->count();
                @endphp

                <!-- Unified Navigation Dropdown -->
                <div class="relative" x-data="{ navDropdownOpen: false }" @click.away="navDropdownOpen = false">
                    <button 
                        type="button" 
                        @click="navDropdownOpen = !navDropdownOpen" 
                        class="flex items-center gap-2.5 px-3.5 py-2 rounded-xl bg-dark-800/90 hover:bg-dark-700 text-slate-200 border border-white/10 hover:border-white/20 text-xs font-semibold transition-all shadow-sm focus:outline-none focus:ring-1 focus:ring-brand-500">
                        <svg class="w-4 h-4 text-brand-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h16"></path></svg>
                        <span class="tracking-wide">Navigation</span>

                        @if(($pendingCbCount + $pendingUqCount) > 0)
                            <span class="px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-amber-400 text-dark-900 leading-none" title="{{ $pendingCbCount }} callbacks, {{ $pendingUqCount }} questions">
                                {{ $pendingCbCount + $pendingUqCount }}
                            </span>
                        @endif

                        <svg class="w-3.5 h-3.5 text-slate-400 transition-transform duration-200" :class="{ 'rotate-180': navDropdownOpen }" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"></path></svg>
                    </button>

                    <!-- Dropdown Menu Panel -->
                    <div 
                        x-show="navDropdownOpen" 
                        x-cloak 
                        x-transition:enter="transition ease-out duration-150"
                        x-transition:enter-start="opacity-0 scale-95 translate-y-1"
                        x-transition:enter-end="opacity-100 scale-100 translate-y-0"
                        x-transition:leave="transition ease-in duration-100"
                        x-transition:leave-start="opacity-100 scale-100 translate-y-0"
                        x-transition:leave-end="opacity-0 scale-95 translate-y-1"
                        class="absolute right-0 mt-2 w-72 rounded-2xl glass-panel p-2 shadow-2xl border border-white/10 z-50 divide-y divide-white/5 space-y-1">
                        
                        <!-- Section: System Modules -->
                        <div class="space-y-1 pb-1.5">
                            <div class="px-3 py-1.5 text-[10px] font-mono uppercase tracking-wider text-slate-400 font-bold">
                                System Workspaces
                            </div>

                            <!-- 1. Live Control Room -->
                            <a href="{{ route('dashboard') }}" class="flex items-center justify-between p-2.5 rounded-xl transition-all {{ request()->routeIs('dashboard') ? 'bg-brand-600/15 border border-brand-500/30 text-white' : 'text-slate-300 hover:text-white hover:bg-white/5' }}">
                                <div class="flex items-center gap-3">
                                    <div class="w-7 h-7 rounded-lg bg-brand-500/10 text-brand-400 flex items-center justify-center shrink-0">
                                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"></path></svg>
                                    </div>
                                    <div>
                                        <p class="text-xs font-semibold leading-tight">Live Control Room</p>
                                        <p class="text-[10px] text-slate-400 font-mono">Real-time calls & spectator</p>
                                    </div>
                                </div>
                                @if(request()->routeIs('dashboard'))
                                    <span class="w-2 h-2 rounded-full bg-brand-500"></span>
                                @endif
                            </a>

                            <!-- 2. Bots Management -->
                            <a href="{{ route('bots.index') }}" class="flex items-center justify-between p-2.5 rounded-xl transition-all {{ request()->routeIs('bots.*') ? 'bg-brand-600/15 border border-brand-500/30 text-white' : 'text-slate-300 hover:text-white hover:bg-white/5' }}">
                                <div class="flex items-center gap-3">
                                    <div class="w-7 h-7 rounded-lg bg-sky-500/10 text-sky-400 flex items-center justify-center shrink-0">
                                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z"></path></svg>
                                    </div>
                                    <div>
                                        <p class="text-xs font-semibold leading-tight">Bots Management</p>
                                        <p class="text-[10px] text-slate-400 font-mono">Multi-bot fleet & 6-digit codes</p>
                                    </div>
                                </div>
                                @if(request()->routeIs('bots.*'))
                                    <span class="w-2 h-2 rounded-full bg-brand-500"></span>
                                @endif
                            </a>

                            <!-- 3. Campaign Scripts & Tasks -->
                            <a href="{{ route('scripts.index') }}" class="flex items-center justify-between p-2.5 rounded-xl transition-all {{ request()->routeIs('scripts.*') ? 'bg-brand-600/15 border border-brand-500/30 text-white' : 'text-slate-300 hover:text-white hover:bg-white/5' }}">
                                <div class="flex items-center gap-3">
                                    <div class="w-7 h-7 rounded-lg bg-indigo-500/10 text-indigo-400 flex items-center justify-center shrink-0">
                                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"></path></svg>
                                    </div>
                                    <div>
                                        <p class="text-xs font-semibold leading-tight">Campaign Scripts & Tasks</p>
                                        <p class="text-[10px] text-slate-400 font-mono">Pitches, tasks & FAQ knowledge</p>
                                    </div>
                                </div>
                                @if(request()->routeIs('scripts.*'))
                                    <span class="w-2 h-2 rounded-full bg-brand-500"></span>
                                @endif
                            </a>

                            <!-- 4. Awaiting Answers / Knowledge Gaps -->
                            <a href="{{ route('unanswered-questions.index') }}" class="flex items-center justify-between p-2.5 rounded-xl transition-all {{ request()->routeIs('unanswered-questions.*') ? 'bg-brand-600/15 border border-brand-500/30 text-white' : 'text-slate-300 hover:text-white hover:bg-white/5' }}">
                                <div class="flex items-center gap-3">
                                    <div class="w-7 h-7 rounded-lg bg-rose-500/10 text-rose-400 flex items-center justify-center shrink-0">
                                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8.228 9c.549-1.165 2.03-2 3.772-2 2.21 0 4 1.343 4 3 0 1.4-1.278 2.575-3.006 2.907-.542.104-.994.54-.994 1.093m0 3h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg>
                                    </div>
                                    <div>
                                        <p class="text-xs font-semibold leading-tight">Awaiting Answers</p>
                                        <p class="text-[10px] text-slate-400 font-mono">Missed customer questions & FAQs</p>
                                    </div>
                                </div>
                                <div class="flex items-center gap-2">
                                    @if($pendingUqCount > 0)
                                        <span class="px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-rose-500 text-white leading-none">
                                            {{ $pendingUqCount }}
                                        </span>
                                    @endif
                                    @if(request()->routeIs('unanswered-questions.*'))
                                        <span class="w-2 h-2 rounded-full bg-brand-500"></span>
                                    @endif
                                </div>
                            </a>

                            <!-- 5. Team Knowledge Base -->
                            <a href="{{ route('knowledge-base.index') }}" class="flex items-center justify-between p-2.5 rounded-xl transition-all {{ request()->routeIs('knowledge-base.*') ? 'bg-brand-600/15 border border-brand-500/30 text-white' : 'text-slate-300 hover:text-white hover:bg-white/5' }}">
                                <div class="flex items-center gap-3">
                                    <div class="w-7 h-7 rounded-lg bg-emerald-500/10 text-emerald-400 flex items-center justify-center shrink-0">
                                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253"></path></svg>
                                    </div>
                                    <div>
                                        <p class="text-xs font-semibold leading-tight">Knowledge Base</p>
                                        <p class="text-[10px] text-slate-400 font-mono">Team Q&A collection & dataset</p>
                                    </div>
                                </div>
                                @if(request()->routeIs('knowledge-base.*'))
                                    <span class="w-2 h-2 rounded-full bg-brand-500"></span>
                                @endif
                            </a>

                            <!-- 5. Scheduled Callbacks -->
                            <a href="{{ route('callbacks.index') }}" class="flex items-center justify-between p-2.5 rounded-xl transition-all {{ request()->routeIs('callbacks.*') ? 'bg-brand-600/15 border border-brand-500/30 text-white' : 'text-slate-300 hover:text-white hover:bg-white/5' }}">
                                <div class="flex items-center gap-3">
                                    <div class="w-7 h-7 rounded-lg bg-amber-500/10 text-amber-400 flex items-center justify-center shrink-0">
                                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"></path></svg>
                                    </div>
                                    <div>
                                        <p class="text-xs font-semibold leading-tight">Scheduled Callbacks</p>
                                        <p class="text-[10px] text-slate-400 font-mono">Prospect follow-ups & dates</p>
                                    </div>
                                </div>
                                <div class="flex items-center gap-2">
                                    @if($pendingCbCount > 0)
                                        <span class="px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-amber-400 text-dark-900 leading-none">
                                            {{ $pendingCbCount }}
                                        </span>
                                    @endif
                                    @if(request()->routeIs('callbacks.*'))
                                        <span class="w-2 h-2 rounded-full bg-brand-500"></span>
                                    @endif
                                </div>
                            </a>
                        </div>

                        <!-- Section: Quick Actions -->
                        <div class="pt-2 px-1 space-y-1">
                            <div class="px-2 py-1 text-[10px] font-mono uppercase tracking-wider text-slate-500 font-bold">
                                Quick Creation
                            </div>
                            <div class="grid grid-cols-2 gap-1.5">
                                <a href="{{ route('bots.create') }}" class="flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-lg bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border border-emerald-500/20 text-[11px] font-semibold transition-all">
                                    <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"></path></svg>
                                    <span>New Bot</span>
                                </a>
                                <a href="{{ route('scripts.create') }}" class="flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-lg bg-indigo-500/10 hover:bg-indigo-500/20 text-indigo-400 border border-indigo-500/20 text-[11px] font-semibold transition-all">
                                    <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"></path></svg>
                                    <span>New Script</span>
                                </a>
                            </div>
                        </div>
                    </div>
                </div>

                @auth
                    <!-- User Profile & Logout -->
                    <div class="h-5 w-px bg-white/10 hidden sm:block"></div>
                    <div class="flex items-center gap-2">
                        <div class="hidden lg:flex items-center gap-2 bg-dark-800/80 px-3 py-1 rounded-xl border border-white/5">
                            <div class="w-6 h-6 rounded-full bg-brand-600/30 border border-brand-500/40 text-brand-300 flex items-center justify-center text-[11px] font-bold">
                                {{ strtoupper(substr(Auth::user()->name ?? 'A', 0, 1)) }}
                            </div>
                            <div class="text-left">
                                <p class="text-xs font-semibold text-white leading-none">{{ Auth::user()->name }}</p>
                                <p class="text-[10px] text-slate-400 font-mono leading-none mt-0.5">{{ Auth::user()->email }}</p>
                            </div>
                        </div>

                        <form method="POST" action="{{ route('logout') }}" class="inline">
                            @csrf
                            <button type="submit" title="Sign out" class="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-dark-800 hover:bg-rose-500/10 text-slate-400 hover:text-rose-400 border border-white/10 hover:border-rose-500/20 text-xs font-semibold transition-all">
                                <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1"></path></svg>
                                <span class="hidden sm:inline">Logout</span>
                            </button>
                        </form>
                    </div>
                @endauth
                @guest
                    <a href="{{ route('login') }}" class="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-brand-600 hover:bg-brand-500 text-white text-xs font-semibold transition-all shadow-sm">
                        <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 16l-4-4m0 0l4-4m-4 4h14m-5 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h7a3 3 0 013 3v1"></path></svg>
                        <span>Admin Login</span>
                    </a>
                @endguest
            </div>
        </div>
    </nav>

    <!-- Main Content Area -->
    <main class="flex-1 max-w-7xl w-full mx-auto p-6 md:p-8 space-y-8">
        <!-- Flash Alerts -->
        @if(session('success'))
            <div x-data="{ show: true }" x-show="show" class="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 flex items-center justify-between shadow-lg">
                <div class="flex items-center gap-3">
                    <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg>
                    <span class="text-sm font-medium">{{ session('success') }}</span>
                </div>
                <button @click="show = false" class="text-emerald-400/60 hover:text-emerald-400">&times;</button>
            </div>
        @endif

        @if(session('error'))
            <div x-data="{ show: true }" x-show="show" class="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-400 flex items-center justify-between shadow-lg">
                <div class="flex items-center gap-3">
                    <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg>
                    <span class="text-sm font-medium">{{ session('error') }}</span>
                </div>
                <button @click="show = false" class="text-rose-400/60 hover:text-rose-400">&times;</button>
            </div>
        @endif

        @yield('content')
    </main>

    <!-- Global Audio Preview Player -->
    <audio id="globalAudioPreview" preload="none"></audio>
    <script>
        let currentAudioSrc = '';
        const globalPlayer = document.getElementById('globalAudioPreview');

        function playPersonaPreview(src, btnId) {
            const btn = document.getElementById(btnId);
            if (!btn) return;

            if (currentAudioSrc === src && !globalPlayer.paused) {
                globalPlayer.pause();
                btn.innerHTML = '▶️ Play Preview';
                btn.classList.remove('bg-emerald-500/30', 'text-emerald-300');
                return;
            }

            // Reset all buttons
            document.querySelectorAll('.persona-play-btn').forEach(b => {
                b.innerHTML = '▶️ Play Preview';
                b.classList.remove('bg-emerald-500/30', 'text-emerald-300');
            });

            currentAudioSrc = src;
            globalPlayer.src = src;
            globalPlayer.play();
            btn.innerHTML = '⏸️ Pause';
            btn.classList.add('bg-emerald-500/30', 'text-emerald-300');

            globalPlayer.onended = () => {
                btn.innerHTML = '▶️ Play Preview';
                btn.classList.remove('bg-emerald-500/30', 'text-emerald-300');
            };
        }

        function copyToClipboard(text, elemId) {
            navigator.clipboard.writeText(text).then(() => {
                const el = document.getElementById(elemId);
                if (el) {
                    const orig = el.innerHTML;
                    el.innerHTML = '✓ Copied!';
                    setTimeout(() => { el.innerHTML = orig; }, 1500);
                }
            });
        }
    </script>
</body>
</html>
