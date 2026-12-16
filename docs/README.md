# Sarah 3-Tier Voice AI Sales Agent — Developer & Agent Documentation

> **Start here.** This `docs/` folder is the single source of truth for future engineers and AI coding agents working on the Sarah Voice AI Outbound Sales System.

---

## Read Order for New Agents

1. **[00_CURRENT_CONTEXT.md](./00_CURRENT_CONTEXT.md)** — Live RunPod server coordinates, running services/PIDs/ports, Laravel CMS status, latest `.exe` package (`SarahAgent_v2.4.zip`), QA scorecard, and active known edge cases.
2. **[01_ARCHITECTURE_AND_FEATURES.md](./01_ARCHITECTURE_AND_FEATURES.md)** — End-to-end 3-tier pipeline (`Chrome Extension` ↔ `local_agent.py` ↔ `RunPod GPU` ↔ `Laravel CMS`), `0ms` greeting & 6-emotion 63-clip interjection engine, dynamic LLM flow, Smart Turn v3.2, AMD, and barge-in.
3. **[02_SERVER_SETUP_RUNPOD.md](./02_SERVER_SETUP_RUNPOD.md)** — RunPod RTX 4090 setup: vLLM (`Qwen2.5-14B-AWQ`, CUDA Graphs `[1,2,4,8]`, `8192` context), offline F5-TTS (`/opt/hf_cache`), Faster-Whisper `large-v2`, safe process restarts, and QA stress tests.
4. **[03_WINDOWS_CLIENT_AND_EXE_BUILD.md](./03_WINDOWS_CLIENT_AND_EXE_BUILD.md)** — Windows client (`local_agent.py`), VB-Cable / Hi-Fi Cable WASAPI Exclusive routing, auto-SSH tunnel, Tkinter UI, `config.json` hot-swaps, and PyInstaller build (`SarahAgent.spec`).
5. **[04_LARAVEL_BACKEND_AND_FAQS.md](./04_LARAVEL_BACKEND_AND_FAQS.md)** — Laravel CMS, API/Web routes, database schema, bot codes (`720491`–`614207`), post-call transcript auditor, Abbas CSV rules, and the authoritative device/color/pricing catalog.
6. **[05_CHROME_EXTENSION_VICIDIAL.md](./05_CHROME_EXTENSION_VICIDIAL.md)** — Manifest V3 VICIdial bridge (`bridge_main.js`, `content.js`, `popup.html`/`popup.js`), DOM status polling, lead scraping, native closer transfers, dispositions, and snapshot diagnostics.
7. **[06_ISSUES_AND_SOLUTIONS.md](./06_ISSUES_AND_SOLUTIONS.md)** — Complete post-mortem playbook of real bugs faced and their verified fixes (token overflow, GPU contention, FUSE locks, filler stripping, color hallucinations, echo suppression, Windows/PowerShell pitfalls).

---

## Non-Negotiable Architecture Rules

- **100% Dynamic LLM Spoken Dialogue:** Never add hardcoded canned-speech bypasses (`detect_chosen_color`, `is_family_pivot_refusal`, etc.) that bypass vLLM. Instant `0ms` emotional interjections (`1–3` word RAM clips) play *before* the LLM response, while 100% of spoken sentences come dynamically from `Qwen2.5-14B-Instruct-AWQ`.
- **Transfer Gate Rule:** Do not block `[TRANSFER]` simply because the customer asked a question earlier in the call; trust the LLM's `[TRANSFER]` tag and **only** block transfer if *Sarah's own generated reply* contains `?`.
- **No Unnecessary `.exe` Rebuilds:** When only RunPod server logic (`call_instance_server.py`, `f5_server.py`, `vLLM`) changes, client PCs do **not** need a new `.exe`—only when `local_agent.py`, `smart_turn.py`, `config.json`, or `interjections/` WAVs change (or when shipping a pre-pointed IP in `config.json`).
- **Config-Only Server Migration:** If the RunPod pod IP or SSH port changes, updating `ssh_host` and `ssh_port` in `config.json` next to `SarahAgent.exe` is sufficient—no code change or `.exe` rebuild is needed.

---

## 60-Second System Map

```text
┌────────────────────────────────────────────────────────────────────────────┐
│ TIER 3: Windows Operator PC                                                │
│                                                                            │
│  [Chrome VICIdial Tab] ──(http://127.0.0.1:8765)──> [SarahAgent.exe]       │
│   • content.js (ISOLATED)     /call_status            • local_agent.py     │
│   • bridge_main.js (MAIN)     /extension_command      • Smart Turn v3.2    │
│   • WebRTC Phone Line ───> CABLE Output (AI Ear)      • 0ms RAM Greeting   │
│                       <─── Hi-Fi Cable Input (Mouth)  • Auto-SSH Tunnel    │
└────────────────────────────────────┬───────────────────────────────────────┘
                                     │ SSH Port Forward (8000, 8004, 8005)
                                     ▼
┌────────────────────────────────────────────────────────────────────────────┐
│ TIER 2: RunPod GPU Server (RTX 4090) — 149.36.0.35:33233                  │
│                                                                            │
│  • Port 8005: call_instance_server.py (Whisper large-v2 + 63 RAM clips)    │
│  • Port 8000: vLLM Qwen2.5-14B-Instruct-AWQ (CUDA Graphs, 8192 ctx)        │
│  • Port 8004: f5_server.py (F5-TTS CUDA offline /opt/hf_cache, smart pace) │
└────────────────────────────────────┬───────────────────────────────────────┘
                                     │ HTTPS REST JSON
                                     ▼
┌────────────────────────────────────────────────────────────────────────────┐
│ TIER 1: Laravel CMS — https://sales-agent.developers.ink                   │
│                                                                            │
│  • GET  /api/bots/{bot_code}      (Persona, Prompt, 26+ FAQs)              │
│  • POST /api/calls/transcript     (Call archive + AI CallAuditService)     │
│  • POST /api/callbacks            (Scheduled callbacks + Teams webhook)    │
│  • /knowledge-base & /callbacks   (Team Q&A editor + Callback CRM)         │
└────────────────────────────────────────────────────────────────────────────┘
```

---

## Repository Root Layout (`E:\laragon\www\python_app (1)`)

| Folder / File | Purpose |
| :--- | :--- |
| `python_app/` | Windows client (`local_agent.py`, `smart_turn.py`), RunPod servers (`call_instance_server.py`, `f5_server.py`), interjection WAVs (`interjections/`), PyInstaller build (`SarahAgent.spec`, `dist/`) |
| `laravel_app/` | Laravel 11+ backend CMS, SQLite/DB migrations, `BotSystemSeeder.php`, controllers, Blade views, and `CallAuditService.php` |
| `chrome_extension/chrome_extension/` | Manifest V3 extension (`manifest.json`, `bridge_main.js`, `content.js`, `popup.html`, `popup.js`) |
| `v8/` | Virtual audio drivers (`VBCABLE_Driver_Pack45.zip`, `hifiv8/HiFiCableAsioBridgeSetup.exe`) |
| `clientreview/` | Field tester / closer WhatsApp audio reviews (`Dec 16, 2026` feedback recordings) |
| `docs/` | This developer & agent documentation suite |
