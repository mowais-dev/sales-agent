@extends('layouts.app')

@section('title', 'Create Campaign Script & Tasks — Dynamic Solutions SMS')

@section('content')
<div class="max-w-3xl mx-auto space-y-6" x-data="{
    tasks: [
        { goal_name: 'Device Selection', slot_key: 'device', instruction: 'Which phone would you prefer to reserve with the deal, the iPhone 17 Pro or the Samsung S25 Ultra?' },
        { goal_name: 'Customer Name', slot_key: 'name', instruction: 'May I have your full name as it appears on your account? Can you please spell your full name for me letter by letter?' },
        { goal_name: 'Shipping Address', slot_key: 'address', instruction: 'Can you confirm your complete address? First your postal code, then house number and street name.' },
        { goal_name: 'Email Address', slot_key: 'email', instruction: 'And what is the email address associated with your account where you can get the tracking of your parcel?' },
        { goal_name: 'Order Confirmation', slot_key: 'confirmed', instruction: 'Let me read back everything for your final confirmation to make sure our accounts team has it 100% accurate.' }
    ],
    faqs: [
        { question: 'Who gave you my number? / Where did you get my number?', triggers: 'gave you my number, get my number, got my number, who gave you, where from you get my number', answer: 'Your number was randomly selected by our accounts department for this exclusive loyalty promotion.' },
        { question: 'Why are you calling me? / What is this about?', triggers: 'why are you calling, why did you call, reason for call, what is this regarding, what is this about', answer: 'We are reaching out to let you know that your account qualifies for an exclusive 50-dollar smartphone upgrade promotion.' },
        { question: 'Is this a scam or fake?', triggers: 'scam, fake, fraud, trust, legit, real, safe', answer: 'I understand your caution! We are calling directly from Rogers Sales and Promotions, and we never ask for your banking details, credit card, or PIN.' },
        { question: 'What is the monthly cost / Any hidden fees?', triggers: 'cost, price, how much, monthly, hidden fee, total cost, bill', answer: 'The total is just 50 dollars a month, all taxes and charges included, with zero hidden fees.' },
        { question: 'Can I get this deal in a store?', triggers: 'in store, retail, walk in, shop, store', answer: 'This is an exclusive over-the-phone offer for selected customer accounts only, and not available in retail stores.' }
    ],
    addTask() {
        this.tasks.push({ goal_name: '', slot_key: '', instruction: '' });
    },
    removeTask(index) {
        if (this.tasks.length > 1) {
            this.tasks.splice(index, 1);
        }
    },
    addFaq() {
        this.faqs.push({ question: '', triggers: '', answer: '' });
    },
    removeFaq(index) {
        this.faqs.splice(index, 1);
    }
}">
    <div class="flex items-center justify-between">
        <div>
            <h1 class="text-2xl font-extrabold text-white tracking-tight">Create Campaign Script</h1>
            <p class="text-xs text-slate-400 mt-1 font-mono">Define bot opening, sales pitch, and sequential conversational tasks</p>
        </div>
        <a href="{{ route('scripts.index') }}" class="text-xs text-slate-400 hover:text-white transition-colors">
            &larr; Back to Scripts
        </a>
    </div>

    <form method="POST" action="{{ route('scripts.store') }}" class="glass-panel p-6 rounded-2xl border border-white/10 space-y-6">
        @csrf

        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
            <!-- Script Name -->
            <div>
                <label class="block text-xs font-mono uppercase text-slate-400 tracking-wider mb-2">
                    Script Campaign Name
                </label>
                <input 
                    type="text" 
                    name="name" 
                    value="{{ old('name') }}" 
                    placeholder="e.g. Rogers $50 Smart Upgrade Promo" 
                    required 
                    class="w-full bg-dark-800 border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-brand-500"
                />
                @error('name') <p class="text-xs text-rose-400 mt-1">{{ $message }}</p> @enderror
            </div>

            <!-- Company Name -->
            <div>
                <label class="block text-xs font-mono uppercase text-slate-400 tracking-wider mb-2">
                    Company Name
                </label>
                <input 
                    type="text" 
                    name="company_name" 
                    value="{{ old('company_name', 'Rogers Telecom') }}" 
                    required 
                    class="w-full bg-dark-800 border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-brand-500"
                />
                @error('company_name') <p class="text-xs text-rose-400 mt-1">{{ $message }}</p> @enderror
            </div>
        </div>

        <!-- Opening Greeting -->
        <div>
            <label class="block text-xs font-mono uppercase text-slate-400 tracking-wider mb-2">
                Opening Introduction Greeting
            </label>
            <input 
                type="text" 
                name="greeting" 
                value="{{ old('greeting', 'Hi! This is {bot_name} calling you from {company_name}. How are you doing today?') }}" 
                required 
                class="w-full bg-dark-800 border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-brand-500 font-mono text-xs"
            />
            <p class="text-[11px] text-slate-500 mt-1">Use <code class="text-brand-400">{bot_name}</code> and <code class="text-brand-400">{company_name}</code> for dynamic insertion.</p>
            @error('greeting') <p class="text-xs text-rose-400 mt-1">{{ $message }}</p> @enderror
        </div>

        <!-- Main Sales Pitch -->
        <div>
            <label class="block text-xs font-mono uppercase text-slate-400 tracking-wider mb-2">
                Main Promotional Sales Pitch Paragraph
            </label>
            <textarea 
                name="pitch" 
                rows="4" 
                required
                class="w-full bg-dark-800 border border-white/10 rounded-xl p-4 text-xs font-mono text-slate-200 focus:outline-none focus:border-brand-500 leading-relaxed">{{ old('pitch', 'Actually the reason for my call is that to let you know that Rogers is currently running a promotion in which we are offering you a new cell phone, the iPhone 17 Pro and Samsung S25 Ultra, along with a plan that includes unlimited calling and texting in USA, Canada, and Mexico plus 100 GB of data, all for just 50 dollars a month with all taxes and charges included. Which phone would you prefer, the iPhone 17 Pro or the Samsung S25 Ultra?') }}</textarea>
            @error('pitch') <p class="text-xs text-rose-400 mt-1">{{ $message }}</p> @enderror
        </div>

        <!-- System Prompt / Custom Instructions (Optional) -->
        <div>
            <label class="block text-xs font-mono uppercase text-slate-400 tracking-wider mb-2">
                System Prompt / AI Behavior Guidelines <span class="text-slate-500 font-normal lowercase font-sans">(optional)</span>
            </label>
            <textarea 
                name="system_prompt" 
                rows="3" 
                placeholder="Optional overall behavior instructions sent to the AI agent..."
                class="w-full bg-dark-800 border border-white/10 rounded-xl p-4 text-xs font-mono text-slate-200 focus:outline-none focus:border-brand-500 leading-relaxed">{{ old('system_prompt', 'You are an outbound sales agent from Rogers Telecom. Be natural, polite, and persuasive.') }}</textarea>
            @error('system_prompt') <p class="text-xs text-rose-400 mt-1">{{ $message }}</p> @enderror
        </div>

        <!-- Sequential Conversational Tasks Builder -->
        <div class="space-y-4 pt-4 border-t border-white/10">
            <div class="flex items-center justify-between">
                <div>
                    <label class="block text-xs font-mono uppercase text-brand-400 tracking-wider font-bold">
                        📋 Sequential Conversational Tasks & Goals
                    </label>
                    <p class="text-[11px] text-slate-400">Tasks are executed step-by-step in order during the call</p>
                </div>
                <button 
                    type="button" 
                    @click="addTask()" 
                    class="px-3 py-1 rounded-lg bg-indigo-500/10 hover:bg-indigo-500/20 text-indigo-300 border border-indigo-500/20 text-xs font-semibold transition-all">
                    + Add Task
                </button>
            </div>

            <div class="space-y-3">
                <template x-for="(task, index) in tasks" :key="index">
                    <div class="p-4 rounded-xl bg-dark-800/80 border border-white/5 space-y-3 relative group">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-bold text-white font-mono" x-text="'Step ' + (index + 1) + ':'"></span>
                            <button 
                                type="button" 
                                @click="removeTask(index)" 
                                class="text-rose-400/60 hover:text-rose-400 text-xs font-semibold"
                                x-show="tasks.length > 1">
                                Remove
                            </button>
                        </div>
                        <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
                            <div>
                                <label class="text-[10px] text-slate-400 uppercase font-mono block mb-1">Goal / Field Name</label>
                                <input 
                                    type="text" 
                                    :name="'tasks[' + index + '][goal_name]'" 
                                    x-model="task.goal_name" 
                                    placeholder="e.g. Device Selection, Customer Name..." 
                                    required 
                                    class="w-full bg-dark-900 border border-white/10 rounded-lg px-3 py-1.5 text-xs text-white focus:outline-none focus:border-brand-500"
                                />
                            </div>
                            <div>
                                <label class="text-[10px] text-slate-400 uppercase font-mono block mb-1">Target Data Slot Key</label>
                                <input 
                                    type="text" 
                                    :name="'tasks[' + index + '][slot_key]'" 
                                    x-model="task.slot_key" 
                                    placeholder="e.g. device, name, address, email..." 
                                    class="w-full bg-dark-900 border border-white/10 rounded-lg px-3 py-1.5 text-xs text-white font-mono focus:outline-none focus:border-brand-500"
                                />
                            </div>
                        </div>
                        <div>
                            <label class="text-[10px] text-slate-400 uppercase font-mono block mb-1">Agent Question / Spoken Prompt</label>
                            <input 
                                type="text" 
                                :name="'tasks[' + index + '][instruction]'" 
                                x-model="task.instruction" 
                                placeholder="What should the bot ask to collect this field?" 
                                class="w-full bg-dark-900 border border-white/10 rounded-lg px-3 py-1.5 text-xs text-white focus:outline-none focus:border-brand-500"
                            />
                        </div>
                    </div>
                </template>
            </div>
        </div>

        <!-- FAQ & Objection Knowledge Base Builder -->
        <div class="space-y-4 pt-4 border-t border-white/10">
            <div class="flex items-center justify-between">
                <div>
                    <label class="block text-xs font-mono uppercase text-emerald-400 tracking-wider font-bold">
                        🧠 FAQ & Objection Knowledge Base (Local & LLM)
                    </label>
                    <p class="text-[11px] text-slate-400">Rebuttals for customer skepticism, questions, and off-topic queries (e.g. "Who gave you my number?", "Is this a scam?")</p>
                </div>
                <button 
                    type="button" 
                    @click="addFaq()" 
                    class="px-3 py-1 rounded-lg bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-300 border border-emerald-500/20 text-xs font-semibold transition-all">
                    + Add FAQ / Objection
                </button>
            </div>

            <div class="space-y-3">
                <template x-if="faqs.length === 0">
                    <div class="p-4 rounded-xl bg-dark-800/40 border border-white/5 text-center text-xs text-slate-500">
                        No custom FAQs defined yet. Click "+ Add FAQ / Objection" above to add rebuttals.
                    </div>
                </template>

                <template x-for="(faq, index) in faqs" :key="index">
                    <div class="p-4 rounded-xl bg-dark-800/80 border border-emerald-500/20 space-y-3 relative group">
                        <div class="flex items-center justify-between">
                            <span class="text-xs font-bold text-emerald-400 font-mono" x-text="'Objection #' + (index + 1) + ':'"></span>
                            <button 
                                type="button" 
                                @click="removeFaq(index)" 
                                class="text-rose-400/60 hover:text-rose-400 text-xs font-semibold">
                                Remove
                            </button>
                        </div>
                        <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
                            <div>
                                <label class="text-[10px] text-slate-400 uppercase font-mono block mb-1">Customer Question / Objection Topic</label>
                                <input 
                                    type="text" 
                                    :name="'faqs[' + index + '][question]'" 
                                    x-model="faq.question" 
                                    placeholder="e.g. Who gave you my number? / Is this a scam?" 
                                    class="w-full bg-dark-900 border border-white/10 rounded-lg px-3 py-1.5 text-xs text-white focus:outline-none focus:border-brand-500"
                                />
                            </div>
                            <div>
                                <label class="text-[10px] text-slate-400 uppercase font-mono block mb-1">Keywords / Triggers (comma-separated)</label>
                                <input 
                                    type="text" 
                                    :name="'faqs[' + index + '][triggers]'" 
                                    x-model="faq.triggers" 
                                    placeholder="e.g. gave you my number, get my number, where from" 
                                    class="w-full bg-dark-900 border border-white/10 rounded-lg px-3 py-1.5 text-xs text-white font-mono focus:outline-none focus:border-brand-500"
                                />
                            </div>
                        </div>
                        <div>
                            <label class="text-[10px] text-slate-400 uppercase font-mono block mb-1">Bot Spoken Rebuttal / Answer (Concise spoken response)</label>
                            <input 
                                type="text" 
                                :name="'faqs[' + index + '][answer]'" 
                                x-model="faq.answer" 
                                placeholder="What should Jenny say in response before returning to the sales pitch?" 
                                required
                                class="w-full bg-dark-900 border border-white/10 rounded-lg px-3 py-1.5 text-xs text-white focus:outline-none focus:border-brand-500"
                            />
                        </div>
                    </div>
                </template>
            </div>
        </div>

        <!-- Submit Button -->
        <div class="flex items-center justify-end gap-3 pt-4 border-t border-white/10">
            <a href="{{ route('scripts.index') }}" class="px-4 py-2 rounded-xl text-slate-400 hover:text-white text-xs font-semibold transition-colors">
                Cancel
            </a>
            <button type="submit" class="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold transition-all shadow-lg shadow-indigo-600/30">
                Save Campaign Script
            </button>
        </div>
    </form>
</div>
@endsection
