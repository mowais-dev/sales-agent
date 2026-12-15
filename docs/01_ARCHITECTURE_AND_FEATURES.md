# 01 — Architecture & Core Features

Sarah is a low-latency, **3-tier Voice AI Outbound Sales Closer** engineered for VICIdial browser dialers (and local/WhatsApp simulator testing). It separates browser DOM automation, Windows real-time audio tunneling, and cloud GPU inference into three specialized tiers.

---

## 1. End-to-End Runtime Call Flow

```text
1. Caller picks up in VICIdial (Chrome)
   └─> content.js detects `agc_live_call_on` (2 consecutive 75ms ticks)
   └─> Scrapes lead DOM (`phone_number`, `first_name`, `last_name`, `city`, `lead_id`)
   └─> POST http://127.0.0.1:8765/call_status { status: "on_call", lead_data }

2. Local Windows Agent (`local_agent.py`)
   └─> Fetches Bot & Script bundle from Laravel (`GET /api/bots/{bot_code}`)
   └─> Connects WebSocket to RunPod (`ws://127.0.0.1:8005/ws_call/{call_id}`)
   └─> Sends `{ action: "start_call", lead, greeting, campaign_data }`
   └─> Plays pre-loaded `greeting_{carrier}.wav` from RAM in **0.1ms** (`GREETING_PLAYING_EVENT` protects greeting from barge-in until finished + 0.35s)

3. Customer Speaks -> Smart Turn v3.2 -> RunPod
   └─> `local_agent.py` captures caller audio from `CABLE Output` @ 48kHz -> resamples to 16kHz -> streams PCM frames over WebSocket
   └─> `SmartTurnDetector` (`smart-turn-v3.2-cpu.onnx`, ~40ms CPU) evaluates acoustic turn completion:
       • Turn 1 after greeting: min silence `0.65s` (allows "I am fine... how are you?")
       • Subsequent turns: min silence `0.45s` (`SMART_TURN_MIN_SILENCE`)
       • Max pause cap: `1.20s` (`SMART_TURN_MAX_SILENCE`)
   └─> Sends `{ action: "finalize" }`

4. RunPod GPU Turn Execution (`call_instance_server.py`)
   ├─ Step A (STT): Faster-Whisper `large-v2` (CUDA FP16 + Silero VAD + `TELECOM_INITIAL_PROMPT`)
   ├─ Step B (Guards): Echo filter (`is_speaker_echo`) -> AMD filter (`is_answering_machine`) -> Hesitation filter (`is_hesitation_or_filler`)
   ├─ Step C (0ms Pre-LLM Interjection): `classify_instant_emotion(user_text)` immediately dispatches a 24kHz PCM emotional reaction clip from RAM (~0.2–0.5ms) **in parallel** with vLLM prefill
   ├─ Step D (LLM Streaming): `Qwen2.5-14B-Instruct-AWQ` streams tokens @ ~84.4 tok/s (`max_tokens=140`, `temperature=0.35`, `repetition_penalty=1.08`)
   ├─ Step E (Sentence & Clause Chunker -> F5-TTS): Splits on `. ! ?` and long `, : ;` clauses (>= 6 words), strips duplicate filler phrases, queues into `asyncio.Semaphore(1)` F5-TTS synthesis (`~180–290ms`/chunk) in FIFO order
   └─ Step F (Turn Complete & Action Dispatch): Sends `turn_complete` with `action_tag` (`TRANSFER`, `CALLBACK`, `HANGUP`, `AMD`, `FILLER`)

5. Local Agent Playback & VICIdial Automation
   └─> Resamples 24kHz int16 PCM -> native WASAPI `mouth_sr` (44.1/48kHz float32) -> `Hi-Fi Cable Input` -> VICIdial microphone
   └─> Waits for `AUDIO_PLAYBACK_QUEUE` + `BOT_IS_TALKING` to finish playing (+ `0.8s` buffer), then queues dialer command (`transfer_closer`, `hangup_and_dispo`) & archives call/callback to Laravel
```

---

## 2. Implemented Core Features

### A. Zero-Latency Opening & Pre-LLM 6-Emotion Interjection Engine
To eliminate awkward dead-air gaps after the customer finishes speaking:
- **0ms Pre-Loaded Greeting (`local_agent.py`):** `greeting_rogers.wav` and `greeting_telus.wav` are pre-resampled in RAM at startup and pushed to the WASAPI callback buffer within `0.1ms` of call connect.
- **63 Verified Interjection Clips (`python_app/interjections/manifest.json`):** Loaded into server RAM at startup (`GLOBAL_INTERJECTIONS`).
  - Clips `1–47`: Core acknowledgments, agreements, thinking, curiosity, empathy, transitions, plus attentive prompts (`46`: *"Yes..."*, `47`: *"Go ahead."*).
  - Clips `48–63`: GPT-Voice-inspired expressive emotional clips synthesized at `nfe=20` with trailing carrier-phrase padding so endings never clip.
- **6 Semantic Emotion Pools (`call_instance_server.py`):**

| Tag | Pool Clip IDs | Examples | Trigger Context |
| :--- | :--- | :--- | :--- |
| `[WARM]` | `48, 41, 49` | *"Oh, love to hear that."*, *"Glad to hear that."*, *"That's awesome."* | Greetings, rapport ("I am fine, how are you?") |
| `[EXCITED]` | `50, 51, 36, 39, 38, 37` | *"Nice choice."*, *"I love that one."*, *"Awesome."*, *"Fantastic."* | Brand/color picks, ready to proceed |
| `[CURIOUS]` | `52, 53, 18, 10, 23` | *"Ooh, great question."*, *"Good question."*, *"Let's see..."* | Questions about phones, colors, pricing, delivery |
| `[EMPATHY]` | `54, 55, 56, 57, 25, 45` | *"Oh, totally get it."*, *"No worries at all."*, *"I totally hear you."* | Busy, skeptical, already has plan, objections |
| `[SORRY]` | `58, 59, 60, 4` | *"Oh, my apologies."*, *"Ah, gotcha."*, *"Oh, right, of course."* | Caller corrects or repeats themselves |
| `[CASUAL]` | `62, 63, 40, 8, 35, 30` | *"Oh, for sure."*, *"Totally."*, *"Sounds good."*, *"Got it."* | Neutral acknowledgments & transitions |

- **Two-Stage Dispatch & Anti-Repetition Guards:**
  1. `classify_instant_emotion()` checks the Whisper transcript immediately before calling vLLM (`exit_phrases` suppress interjections on hangup/callback-time/driving turns so goodbye doesn't sound cheerful).
  2. If `classify_instant_emotion()` returns `None` (ambiguous), the LLM's own leading `[EMOTION]` tag or `TEXT_TO_INTERJECTION_MAP` triggers the RAM clip on token 1–4.
  3. `rotate_interjection()` enforces **4-turn anti-repetition**, **Correction Guard** (`"I already told you"` → forces `SORRY`), and **Skeptical Guard** (`"scam"`, `"already have"`, `"busy"` → swaps `WARM`/`EXCITED` for `EMPATHY`).
  4. `strip_filler_words()` + `CLAUSE_VERB_FILLERS` ensures spoken LLM text never echoes the played interjection (while preserving verb phrases like `"I understand your question."` or `"That's great to hear you're..."`).

### B. 100% Dynamic Conversational AI (`Qwen2.5-14B-Instruct-AWQ`)
Every spoken sentence comes dynamically from the LLM (`build_system_prompt()`):
- **Role Boundary:** Opener & Qualifier only. Never processes payments, never asks for the caller's own phone number/email (only asks for a *referral* phone number), and hands off to senior specialist **Danny** (`[TRANSFER]`).
- **Turn-by-Turn Funnel Rules:**
  - **Turn 2 (Immediately post-greeting):** Must always deliver the complete core pitch (brand-new flagship phone from Apple/Samsung/Google + `150 GB` 5G data + `$50/mo` + `$0 down`).
  - **Questions First:** Must answer any question or concern before asking to proceed (even if caller chose a brand/color in the same sentence).
  - **Zero Re-Asking:** Skips brand prompt if brand already stated; never re-lists colors already spoken on the prior turn.
  - **Strict Anti-Sycophancy Color Matrix:** Enforces exact per-model colors across 7 models (e.g., rejects Cosmic Orange on iPhone 18 Pro Max and redirects to iPhone 17 Pro Max; never claims S26 Ultra has Titanium).
- **Dynamic Action Tags:**
  - `[TRANSFER]` — Triggered when device/color or `$20` plan-only is agreed and Sarah's reply contains **no `?`** (`?` is a hard blocker). Includes a `< 5` word fragment safeguard that speaks a clean handoff sentence if LLM stops early.
  - `[CALLBACK]` — Emitted for referral numbers (`Stage 2`), callback times (`"5 PM"`), or `"driving"` turns. Automatically ingests transcript (`POST /api/calls/transcript`) and callback (`POST /api/callbacks` → Teams webhook), then triggers `hangup_and_dispo` (`CALLBK`).
  - `[HANGUP]` — Emitted on firm refusals / DNC / declining family-line pivot → `hangup_and_dispo` (`NI`).

### C. Smart Audio Pipeline & Call Reliability (`local_agent.py`)
- **Dual-Virtual-Cable Isolation:**
  - **AI Ear:** MME/DirectSound `CABLE Output` @ 44.1/48kHz → resampled to 16kHz.
  - **AI Mouth:** Windows WASAPI Exclusive (or Shared fallback) `Hi-Fi Cable Input` (`2ch`, `512`-sample non-blocking callback) for tear-free, click-free audio.
  - **Operator Monitor:** Live jitter-buffered mixer (`MONITOR_BOT_BUF` + `MONITOR_CALLER_BUF`) to `Realtek Speakers`, **muted by default** (`Silent Tunnel Mode`, toggleable via GUI button or `M` hotkey).
- **Smart Barge-In:** While `BOT_IS_TALKING` is set, RMS threshold scales dynamically (`max(0.065, SPEAKER_ENERGY * 0.40 + 0.025)`) to ignore dialer sidetone. Only after `> 0.70s` of bot speech and `>= 4` consecutive speech frames (`~250ms`) does barge-in fire, clearing `AUDIO_PLAYBACK_QUEUE` and sending `{"action": "bargein"}` to abort F5-TTS/vLLM immediately.
- **Dead Air & Presence Watchdog:**
  - Start-of-call silence `>= 8.0s` (with zero verified customer words) → `hangup_and_dispo` (`DAIR`).
  - Mid-call inactivity `>= 6.5s` → plays preloaded `presence_check.wav` (*"Hey, are you still there?"*) in RAM; if another `6.0s` passes silently → `DAIR`.
- **Server-Side & Client-Side AMD (`is_answering_machine`):** ~55 signatures covering carrier intercepts, Call Control (*"press 5"*), voicemail greetings (*"after the tone"*, *"mailbox is full"*), and Whisper variants (*"number you have died"*) → instant hangup + disposition `A`.
- **Non-Word Hesitation Handling (`is_hesitation_or_filler`):** Standalone `"um"`, `"uh"`, `"hmm"`, `"mmm"` play `[46]` *"Yes..."* (75%) or `[47]` *"Go ahead."* (25%) and keep the mic open without advancing the sales script.
