# 00 — Current Project Context & Live State

> **Last Verified State:** December 16, 2026 (`v2.5` deployed & verified live on pod `213.173.109.202:10538`; baseline `v2.4-checkpoint` preserved on Git)
> **Primary Workspace Path:** `E:\laragon\www\python_app (1)` *(Windows directory junction `C:\laragon\www\python_app (1)` ↔ `E:\laragon\www\python_app (1)` active)*

---

## 1. Active Infrastructure & Coordinates

### Tier 2 — RunPod GPU Server
- **SSH Target:** `ssh root@213.173.109.202 -p 10538 -i ~/.ssh/id_ed25519` *(Running & verified live with `v2.5`)*
- **GPU:** NVIDIA GeForce RTX 4090 (`24,564 MiB` VRAM total; `21,528 MiB` used — `16,790 MiB` vLLM, `1,210 MiB` F5-TTS, `3,508 MiB` Call Instance Server)
- **Persistent Storage:** `/workspace` network volume (models, scripts, logs, 63 interjection `.wav` clips)
- **Fast Local Cache:** `/opt/hf_cache` NVMe cache for F5-TTS + Vocos (`HF_HUB_OFFLINE=1` to avoid network FUSE lock stalls)

| Port | Service | Script / Binary | Key Runtime Settings |
| :--- | :--- | :--- | :--- |
| **8000** | **vLLM LLM Engine** | `/workspace/venv_llm/bin/python3 -m vllm.entrypoints.openai.api_server` | Model `/workspace/models/Qwen2.5-14B-Instruct-AWQ`, served as `qwen-llm`, `--gpu-memory-utilization 0.70`, `--max-model-len 8192`, `--enable-prefix-caching`, `--compilation-config '{"cudagraph_capture_sizes":[1,2,4,8]}'` |
| **8004** | **F5-TTS Voice Cloner** | `/workspace/venv_f5/bin/python3 /workspace/f5_server.py` | Offline `/opt/hf_cache`, calm base pace `0.63` (`<=0.55` on `>=2` commas, `<=0.58` `<55` chars), `90ms` ending tail, `22ms` raised-cosine fade-out |
| **8005** | **Call Instance Engine** | `/workspace/venv_tts/bin/python3 /workspace/call_instance_server.py` | Faster-Whisper `large-v2` (CUDA FP16 + VAD), `63` emotional interjections in RAM, `0ms` pre-LLM reaction dispatcher, `asyncio.Semaphore(1)` on F5-TTS (`speed=0.63`), patient Q&A rules, `"zero down payment"`, `"Toronto, Ontario"` postal TTS (`M four W, one G nine`), full `[` hold & `\[[^\]]*\]` strip guard |

> **Important Note on Pod State:** Before running live calls after any pause, verify the RunPod pod (`213.173.109.202:10538`) is still running and ports `8000`, `8004`, and `8005` respond healthy. Note that `/opt/hf_cache` and `/opt/venv_*` live in container storage (unlike `/workspace`), so if a brand-new container restarts on the `/workspace` volume, run `/workspace/setup_remote_venvs.sh` and `/workspace/start_all_services.sh` (which mirrors `/workspace/models/huggingface_cache/hub/*` into `/opt/hf_cache/hub/` and waits strictly up to `500s` for vLLM before starting F5-TTS and Call Instance Server).

### Tier 1 — Laravel CMS
- **Live URL:** `https://sales-agent.developers.ink`
- **Active Default Bot ID:** `720491` (**Sarah — Rogers**)
- **Seeded Campaigns & Bots** (from `BotSystemSeeder.php`):
  - **Rogers & Fido:** `720491` (Sarah), `842915` (Hina), `614205` (Warm Closer)
  - **Bell & Virgin:** `720492` (Sarah), `842916` (Hina), `614206` (Warm Closer)
  - **Telus & Koodo:** `720493` (Sarah), `842917` (Hina), `614207` (Warm Closer)

### Tier 3 — Windows Client & Latest Build
- **Latest Release:** `python_app/dist/SarahAgent_v2.5.zip` (updated Dec 16, 2026)
- **Executable:** `python_app/dist/SarahAgent/SarahAgent.exe` (`42.44 MB`)
- **Pre-Configured for Client PCs:** [config.json](file:///E:/laragon/www/python_app%20(1)/python_app/config.json) (`213.173.109.202:10538`, `Bot #720491`) + `DELL` SSH key [id_ed25519](file:///E:/laragon/www/python_app%20(1)/python_app/id_ed25519) (`F576CB3C...`). Notice `id_ed25519` and `.env` are excluded from Git via `.gitignore`.
  *(If you boot a new RunPod pod with a new IP/port, only update `ssh_host`/`ssh_port` in `config.json` beside `SarahAgent.exe`.)*

---

## 2. Live Verification Benchmarks (Last Run Dec 9, 2026)

1. **10-Turn Deep Stress Call:** **`10 / 10` CLEAN** (0 truncations, 0 HTTP `400` errors)
   - New system prompt size: **`4,977` / `8,192` tokens** (leaving **`3,215` free conversation tokens**, comfortably handling 30+ turns with the `-16` message sliding window).
   - Multi-turn progression verified through greeting → "already have our same plan" family pivot → Caller ID FAQ → Fido/Rogers FAQ → phone model catalog → invalid color rejection (Cosmic Orange on 18 Pro Max) → `512 GB` storage pricing (`$35 + $20 = $55`) → `3–4` day free shipping → Burgundy `[TRANSFER]`.
2. **Full 53-Check Automated QA Suite:** **`52 / 53` PASSED**
   - **26 / 26** Live Laravel FAQs (`100%`)
   - **22 / 22** Multi-Turn Call Scenarios (`100%`)
   - **4 / 5** Abbas CSV FAQs (`CSV01`, `CSV02`, `CSV03`, `CSV05` passed)
3. **F5-TTS Semaphore + Chunking Speed Check:**
   - Chunk 1 wall time reduced from **`2,172ms` → `295ms`** (**7.4x faster**) after adding `_F5_SEMAPHORE = asyncio.Semaphore(1)`.

---

## 3. Open Known Edge Cases / Next Polish Items

These minor items were observed in our last QA pass and are good candidates if further polish is requested:

1. **`CSV04` ("I recently bought an iPhone 17 Pro"):**
   - Occasionally triggers the Laravel FAQ #22 family-member pivot (*"Already has same plan, have a new phone, or recently upgraded"*) instead of the Abbas CSV rule (*"replace old device at no extra cost + lower monthly bill"*).
   - *Cause:* Conflict between live Laravel FAQ #22 wording and the Abbas CSV bullet in `build_system_prompt()`.
2. **Unlisted / Leaked Bracket Tags:** Fixed via streaming `[` hold (`< 180` chars) and `\[[^\]]*\]` strip guard in `call_instance_server.py`.
3. **`is_speaker_echo()` Divergence Between Server & Client:**
   - `python_app/call_instance_server.py` has the upgraded verbatim echo detector (`4`/`7` word sliding checks against both `greeting` and `prev_bot_msg`).
   - `python_app/local_agent.py` still runs its own local `is_speaker_echo()` on `stt_result` (`lines 720–740`) containing `"250 gigs of data"` / `"which phone brand do you normally prefer"`. Keeping both aligned prevents any edge-case false suppressions.
4. **Laravel DB Reseed Caution (`knowledge_bases` vs `scripts.faqs`):**
   - Re-running `BotSystemSeeder` updates `scripts.faqs` to 26 items (with legacy `250GB` strings in `BotSystemSeeder.php`, which `call_instance_server.py` normalizes to `150 GB` at runtime). Any separate rows stored in `knowledge_bases` must not be accidentally wiped without re-importing Abbas's CSV. Therefore, Abbas's key rules (`150 GB`, `5G Plus Unlimited`, `512 GB = $35/$55`, `1 TB = $40/$60`, `$20` plan-only, `3–4` working days, spouse/courier pickup, exact colors) are also baked directly into `call_instance_server.py`.

---

## 4. Checkpoint `v2.4-checkpoint` & Field Testing Review (Dec 16, 2026)

- **Git Checkpoint Tag:** `v2.4-checkpoint` (`main` branch baseline before turn-taking & pacing tuning)
- **Source Feedback:** 7 closer/tester WhatsApp voice notes stored in `clientreview/` (`2026-12-16 8.44.50–52 PM`).

### What Is Working at This Checkpoint
- Opening/greeting (`0ms` RAM playback) and full Turn 2 pitch (`150 GB`, `$50/mo`, `zero down payment`).
- Cooperative/interested customers flow cleanly through brand/color choice → senior specialist `[TRANSFER]` (`52/53` automated QA checks + `10/10` deep call stress test).
- `63` emotional interjections, F5-TTS GPU semaphore stabilization, Rogers Toronto Ontario postal pronunciation (`M four W, one G nine`), and VICIdial auto-transfer/dispo bridge.

### Deployed & Verified in `v2.5` (Pod `213.173.109.202:10538`) vs Remaining Items
1. **Local Client (`local_agent.py`):**
   - `SmartTurnDetector(threshold=0.65)`, `SMART_TURN_MIN_SILENCE = 0.72s`, `SMART_TURN_MAX_SILENCE = 1.85s`, continuous `0.25s` re-check.
   - Faster Turn 2+ barge-in yield (`0.25s` + `3` frames `~190ms`) instead of `0.70s` lockout.
   - Cleaned client `is_speaker_echo()` so questions mentioning `$50 a month`, `Apple or Samsung`, or `calling from Rogers` are never dropped.
   - Added natural silent breathing gaps (`140ms` after interjection, `210ms` between sentence chunks).
2. **Remote Server (`f5_server.py` & `call_instance_server.py` — live on `213.173.109.202:10538`):**
   - Calm F5-TTS base speed `0.63` (`<=0.55` on comma lists, `<=0.58` short phrases); clean digit-by-digit phone formatting in `clean_speech_text()` verified via Whisper (`778-358-4313`, `1-888-764-3771`, `649ms`).
   - Added & verified all new KB & Owais WhatsApp scenarios (`6,077 / 8,192` prompt tokens): existing contract balance waiver (`6–8 months` remaining), moving out of Canada (`#33` duplicate filtered), recently bought phone refund (`3–4 working days` transfer + store refund), 24-month early cancellation (zero penalty, return device), direct callback number (`778-358-4313`) + official support lines (`Rogers 1-888-764-3771`, `Fido 1-888-481-3436`, `Telus 1-866-558-2273`, `Koodo 866-995-6636`), and senior specialist transfer explanation.
   - Re-verified `9 / 9` multi-turn call scenarios cleanly against live `vLLM` + Laravel `720491` / `720493` payloads (strict catalog colors, `M4W 1G9` HQ pronunciation, full-response action tag scanning).
3. **Laravel Seeders & Live DB Sync (`laravel_app/`):**
   - Updated [BotSystemSeeder.php](file:///E:/laragon/www/python_app%20(1)/laravel_app/database/seeders/BotSystemSeeder.php), [LiveKnowledgeBaseSeeder.php](file:///E:/laragon/www/python_app%20(1)/laravel_app/database/seeders/LiveKnowledgeBaseSeeder.php), and [ApiController.php](file:///E:/laragon/www/python_app%20(1)/laravel_app/app/Http/Controllers/ApiController.php) (`php -n -l` clean; live server needs `git pull` + `php artisan db:seed --class=BotSystemSeeder` + `php artisan db:seed --class=LiveKnowledgeBaseSeeder` to sync DB & prune duplicate `#33`).
