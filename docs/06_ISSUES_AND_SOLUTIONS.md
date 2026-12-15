# 06 — Issues Encountered & Verified Solutions (Playbook)

A chronological, root-cause-verified log of every major issue resolved across the stack so future agents do **not** re-introduce fixed bugs or waste time rediscovering platform quirks.

---

## 1. LLM Brain, Prompting & Dynamic Flow

### Issue 1.1: vLLM Context Overflow (`400 BadRequestError`) & Turn 5 Sentence Cutoff
- **Symptom:** Mid-call on Turn 5, Sarah stopped mid-sentence (`"Apple, Samsung, or"`), and Turns 6–9 repeatedly failed into the emergency fallback (`"The reason for my call is..."`).
- **Root Cause:** The system prompt + 26 FAQs + keyword tags was **5,737 tokens** while vLLM had `--max-model-len 6144` (only `407` tokens for the entire call). On top of that, the Python `400`-retry block (`async with client.stream(...) as retry_resp: response = retry_resp`) exited its inner `with` block immediately, closing `response` before streaming!
- **Solution:**
  1. Dropped redundant `[Keywords: ...]` tags and duplicate FAQ `0a` from `build_system_prompt()` (`5,737` → **`4,977` tokens**).
  2. Restarted vLLM with **`--max-model-len 8192`** (giving `~3,215` free conversation tokens).
  3. Refactored vLLM request loop in `call_instance_server.py` (`attempt_list`) so context-trimmed retries run inside their own open `async with client.stream(...)` context.

### Issue 1.2: 7B LLM Color Hallucinations, Model Cross-Wiring & Sycophancy
- **Symptom:** Sarah invented non-existent colors (`Cosmic Orange` / `Black Titanium` / `Natural Titanium` on iPhone 18 Pro Max, or `Titanium` on Samsung S26 Ultra) and agreed when callers asked *"Do you have Cosmic Orange for iPhone 18 Pro Max?"*.
- **Root Cause:** `Qwen2.5-7B-Instruct-AWQ` mixed up duplicate color lists in Laravel FAQs vs system prompt (`Black Titanium` from legacy 16 Pro Max lingered in stale FAQs) and tended toward sycophancy.
- **Solution:**
  1. Upgraded LLM from `7B` → **`Qwen2.5-14B-Instruct-AWQ`**.
  2. Filtered out stale legacy color strings & duplicate *"What colors do you have available?"* FAQs in `build_system_prompt()` so the authoritative catalog appears **only once**.
  3. Added the explicit **STRICT COLOR ACCURACY RULE** instructing Sarah to politely say No to invalid model+color pairings and redirect to the model that actually carries that color.

### Issue 1.3: Non-Dynamic Hardcoded Bypasses
- **Symptom:** User rejected earlier hardcoded fast-path functions (`detect_chosen_color`, `is_transfer_confirmation`, `is_family_pivot_refusal`): *"BRO YOU ARE MAKING IN NONDYNAMIC THE ai SHOULD RESPOND DYNAMICALLY"*.
- **Solution:** Deleted all canned-speech bypasses. Replaced with a tiny dynamic closing hint appended to the *last user message copy* (`closing_note` in `call_instance_server.py` lines 990–995) so vLLM retains 100% prefix cache while generating dynamic spoken responses.

### Issue 1.4: Premature Transfers & Blocked Transfers
- **Symptom A:** Caller said *"I like black, but what will happen with my previous phone?"* and Sarah immediately transferred without answering!
- **Symptom B:** Later fix blocked transfer whenever *the user's text* had a question word—so *"Yes, how can we proceed?"* failed to transfer.
- **Solution:**
  1. Prompt Rule #2 explicitly prioritizes answering all questions even when brand/color are mentioned in the same sentence, forbidding `[TRANSFER]` until questions are resolved.
  2. Removed `turn_has_question` blocker on post-LLM `[TRANSFER]` detection; now **only** blocks `[TRANSFER]` if `?` appears in *Sarah's own reply* (`"?" in full_bot_reply`), plus a `< 5` word guard that completes any short fragment into a clean specialist-handoff sentence.

### Issue 1.5: "I'm with Rogers" Triggering Family-Member Loop & Provider Confusion
- **Symptom:** Caller said *"I'm with Roger, my cell phone with Roger."* and Sarah repeated *"Who is your current provider?"* or *"Do you have any family members..."* 5 turns in a row.
- **Symptom 2 (opposite case):** Caller said *"Yes, but I already have the same plan."* and Sarah argued instead of pivoting to family/secondary lines.
- **Solution:** Strictly separated the two states in Rule #4:
  - *"I'm with Rogers"* → qualify directly as an existing Rogers customer (`Who is your provider` & family pivot **forbidden**).
  - *"I already have the same plan"* → ALWAYS empathize and ask **once** about family/secondary lines (never re-pitching phone); if declined (`"just me"`, `"no one"`), immediately close with `[HANGUP]` (never pivot to trade-in/cashback).

### Issue 1.6: Callback Exits (`Driving` & `"5 PM"`) Asking Extra Questions
- **Symptom:** On `"Call me back at 5 PM."`, Qwen asked *"Is there a specific phone number I should use?"* (blocking `[CALLBACK]`). On `"I am driving..."`, Qwen asked *"When would be a good time?"*. Also fallback `[CALLBACK]` regex only matched `"schedule a callback"`, missing past-tense `"scheduled a callback"`.
- **Solution:** Added explicit instructions never to ask for the caller's own phone number (we already dialed it!) and to emit `[CALLBACK]` immediately for driving callers + past-tense `"scheduled a callback"` / `"callback for you"` in the fallback detector.

---

## 2. Latency, Streaming & F5-TTS Voice Quality

### Issue 2.1: 6-Way F5-TTS GPU Contention (`2172ms` Chunk 1 Spike)
- **Symptom:** When vLLM streamed 6 short comma/sentence chunks at ~84 tok/s, launching 6 concurrent `POST /tts` requests forced F5-TTS on Port `8004` to run 6 CUDA inferences simultaneously—spiking Chunk 1 from `~220ms` to **`2172ms`**!
- **Solution:** Added `_F5_SEMAPHORE = asyncio.Semaphore(1)` inside `_fetch_tts_pcm()` in `call_instance_server.py`. Chunk 1 gets 100% of the RTX 4090 alone (`~295ms`), while Chunks 2–N synthesize sequentially in the background at `~180ms` each while Chunk 1 plays in the caller's ear.

### Issue 2.2: vLLM Slow Generation (`18.3 tok/s`) & Slow First Response
- **Root Cause:** Running vLLM with `--enforce-eager` disabled CUDA graph capture.
- **Solution:** Enabled CUDA graphs `--compilation-config '{"cudagraph_capture_sizes":[1,2,4,8]}'` (**`18.3` → `84.4 tok/s`**, **`50ms` warm TTFT**) + persistent global `httpx.AsyncClient` keep-alive pools + `0ms` pre-LLM `classify_instant_emotion()`.

### Issue 2.3: F5-TTS Rushing Colors (`"Boht teez bol rahi"`) & Clipped Consonants
- **Symptom:** Color lists like *"Burgundy, Glacier, Silver, and Black."* rushed at robotic speed, and short phrases/interjections clipped final `-t`/`-s`/`-ce` sounds.
- **Root Cause:** F5-TTS estimates output duration from character length `/ speed`, compressing dense multi-syllable names, while tight `0.03s` trimming cut consonant tails.
- **Solution:**
  1. `f5_server.py` `_compute_effective_speed()`: slows automatically to `min(speed, 0.56)` when `comma_cnt >= 2` and `min(speed, 0.62)` when `len < 55` chars.
  2. Increased post-VAD tail padding to **`90ms`** (`threshold = 0.006 * max_amp`) + **`22ms` raised-cosine fade-out** (`cos²`).
  3. Regenerated 14 clipped interjection WAVs using **phrase-at-the-end carrier synthesis** + `110ms` tail (and rebuilt clips `49, 50, 51` cleanly at `nfe=20` after `"Aw,"`/`"Ooh,"` artifacts sounded weird).

### Issue 2.4: F5-TTS FUSE Lock Deadlock & HuggingFace 429 on Boot
- **Symptom:** `f5_server.py` hung indefinitely on `flock` or failed with HF rate-limit errors when booting inside `/workspace/models/huggingface_cache`.
- **Root Cause:** RunPod `/workspace` network FUSE storage stalls file locks during `huggingface_hub` checks.
- **Solution:** Cached F5-TTS + Vocos weights onto local NVMe `/opt/hf_cache` and set `HF_HUB_OFFLINE=1` in `f5_server.py` (`4.8s` cold boot).

### Issue 2.5: 1-Word Sentence Chunking Trap & Concatenated Digits
- **Symptom A:** Leading 1-word vocatives (`"Payne."`, `"Alright."`) trapped 3–4 long sentences together, OR tiny tokens hit F5-TTS too fast.
- **Symptom B:** Qwen occasionally emitted missing spaces (`with150`, `of5G`).
- **Solution:** Added `pending_prefix` holding fragments `< 2` words / `< 10` chars + comma/clause splitting (`>= 6` words) across all chunks, and `re.sub(r'([a-z]{2,})(\d)', r'\1 \2', t)` in `clean_speech_text()` (fixes `with150` → `with 150` while preserving `S26`/`S25`).

### Issue 2.6: Mid-Clause Filler Stripping (`"your question."` / `"you're already..."`)
- **Symptom:** Sarah output `"I understand your question."` or `"That's great to hear you're already..."`, and the filler stripper removed `"I understand"` / `"That's great to hear"` right out of the middle of the clause!
- **Root Cause:** `TEXT_TO_INTERJECTION_MAP` matched during streaming *before* checking trailing punctuation, and `CLAUSE_VERB_FILLERS` was missing `"that's great to hear"`, `"glad to hear that"`, etc.
- **Solution:** Expanded `CLAUSE_VERB_FILLERS` and added a regex check both during streaming (`call_instance_server.py` line 1142) and post-stream (`line 429`) requiring trailing `[.,!?:;]` before stripping verb/clause openers.

---

### Issue 2.7: Address Pronunciation (`Toronto, ON M4W1G9`), Missing `Ontario`, Leaked `[...]` Notes & `"Absolutely."` on Questions (`Dec 15, 2026`)
- **Symptoms:**
  1. Caller asked *"Where are you calling from?"* and Qwen leaked an internal bracketed note `[I am calling ... Where are you located?]` across two TTS chunks + hallucinated *"Are you based in Calgary?"*.
  2. Pre-LLM interjection `[10]` (*"Absolutely."*) was inside `EMOTION_POOLS["CURIOUS"]` and sounded unnatural right after *"Where are you calling from?"*.
  3. F5-TTS slurred `Toronto, M4W1G9` and dropped `Ontario` when paraphrasing `"in Ontario at 333 Bloor Street East, Toronto,..."`. Testing `M 4 W` in live F5-TTS produced `"M4-Bubu-1-G9"`.
- **Solutions (`call_instance_server.py`, `BotSystemSeeder.php`, `ApiController.php`):**
  1. Removed `"10"` from `EMOTION_POOLS["CURIOUS"]` (now strictly `["52", "53", "18", "23"]`).
  2. Held sentence-splitting whenever `[` is open (`< 180` chars) and stripped `\[[^\]]*\]` before F5-TTS so no bracketed thought can cross chunks into audio.
  3. Moved `Ontario` directly after `Toronto` (`333 Bloor Street East in Toronto, Ontario, M4W 1G9`), added a comma-split guard for city/province/postal prefixes, and normalized `M4W 1G9` → `"M four W, one G nine"` inside `clean_speech_text()` (verified clean by Whisper).
  4. Unified `"zero down"` / `"$0 down"` → `"zero down payment"` across prompt rules, FAQs, and fallbacks.

---

## 3. Audio Hardware, Echo, Extension & Infra Gotchas

### Issue 3.1: Sidetone Self-Echo vs Legitimate Caller Speech Suppressed
- **Symptom A:** Phone sidetone echoed Sarah's question (*"So who is your current provider?"*), causing Sarah to answer her own echo.
- **Symptom B (earlier):** Overly broad echo phrases (`"calling from rogers"`, 80% overlap) suppressed real customer questions (*"Are you calling from Fido?"*).
- **Solution:** Refined `is_speaker_echo()` in `call_instance_server.py` (lines 448–492): checks explicit self-identities, `>= 7` word greeting echoes, and `>= 4` word verbatim echoes of Sarah's immediately preceding turn (raising threshold to `>= 7` words whenever device/color keywords appear so real choices are never dropped).

### Issue 3.2: MME `waveOut` Clock Drift Crackle & Windows `WdmSyncIoctl` Error
- **Symptom:** Noticeable crackle on Sarah's outbound voice (`Hi-Fi Cable Input`), and opening `CABLE Output` via WASAPI failed with `WdmSyncIoctl` when Chrome held the device.
- **Solution:** Forced **WASAPI Exclusive** for `Hi-Fi Cable Input` (`2ch`, `float32`, `blocksize=512`), while keeping **MME** (with DirectSound fallback loop in `_mic_streaming_loop`) for `CABLE Output` (`AI Ear`).

### Issue 3.3: Windows OpenSSH Key Rejection (`UNPROTECTED PRIVATE KEY FILE` / CRLF)
- **Symptom:** Client PCs failed to auto-tunnel on Windows due to NTFS inherited permissions on `id_ed25519` or `\r\n` line endings.
- **Solution:** `_prepare_ssh_key()` in `local_agent.py` normalizes `\r\n` → `\n` into `~/.ssh/sarah_agent_id_ed25519` and runs `icacls /inheritance:r /grant:r %USERNAME%:R`.

### Issue 3.4: Windows SSL Antivirus Error Fetching Laravel HTTPS
- **Symptom:** Packaged `.exe` failed `urlopen("https://sales-agent.developers.ink/...")` on some operator PCs.
- **Solution:** Bundled `certifi` in `SarahAgent.spec` (`SSL_CERT_FILE`) + added `_safe_urlopen()` fallback in `local_agent.py`.

### Issue 3.5: Windows PowerShell & SSH Tooling Pitfalls
- **PowerShell 5.1:** Does **not** support `&&` / `||` — use `;` and check `$LASTEXITCODE`.
- **Quoting over SSH:** PowerShell strips inner double quotes when passing strings to `ssh`; for multi-line Python/Bash scripts over SSH, always Base64-encode cleanly (`[Convert]::ToBase64String(...)` → `echo $b64 | base64 -d | bash`).
- **Workspace Drive Shift:** Project was originally on `C:\laragon\www\python_app (1)` (`My PC`) and is currently opened on `E:\laragon\www\python_app (1)` (`DELL`). Keep relative config paths in code (`os.path.dirname(__file__)`, `get_config_dir()`).
