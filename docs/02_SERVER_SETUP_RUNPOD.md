# 02 — RunPod GPU Server Setup & Operations

All heavy AI inference runs co-located on a single **RunPod NVIDIA RTX 4090 (24 GB VRAM)** pod so network hops stay within localhost (`127.0.0.1`), eliminating inter-service latency.

- **Current Pod Coordinates:** `root@209.170.80.132 -p 21513 -i ~/.ssh/id_ed25519`
- **OS / Python:** Ubuntu Linux, Python `3.12.3`
- **Persistent Volume:** `/workspace`

---

## 1. Python Environments & Directory Structure on `/workspace`

| Path | Role |
| :--- | :--- |
| `/workspace/venv_llm` | Dedicated vLLM virtual environment serving Port `8000` |
| `/workspace/venv_f5` | Dedicated F5-TTS + Vocos environment serving Port `8004` |
| `/workspace/venv_tts` | Orchestrator environment (`fastapi`, `uvicorn`, `faster-whisper`, `httpx`, `soundfile`, `scipy`, `numpy`) serving Port `8005` |
| `/workspace/models/Qwen2.5-14B-Instruct-AWQ` | Quantized 14B LLM weights |
| `/workspace/models/huggingface_cache` | Backup HuggingFace cache on `/workspace` (also mirrored to NVMe `/opt/hf_cache` for speed) |
| `/workspace/f5_server.py` | F5-TTS FastAPI server (`Port 8004`) |
| `/workspace/call_instance_server.py` | Main WebSocket orchestrator (`Port 8005`) |
| `/workspace/clones/` | Reference voice cloning audio (`cloned_sarah_4s.wav`, `cloned_hina.wav`, `cloned_sarah.wav`) |
| `/workspace/interjections/` | All `63` `.wav` interjections + `manifest.json` (plus `presence_check.wav`) |
| `/workspace/logs/` | `vllm.log`, `f5_tts.log`, `call_instance.log` |

---

## 2. Port-by-Port Launch Commands

### Port 8000 — vLLM (`Qwen2.5-14B-Instruct-AWQ`)
Key optimizations:
- **CUDA Graphs (`--compilation-config '{"cudagraph_capture_sizes":[1,2,4,8]}'`):** Removing `--enforce-eager` jumped throughput from **`18.3 tok/s` → `84.4 tok/s`** (**4.6x faster**), yielding **`~50ms` warm TTFT**.
- **Prefix Caching (`--enable-prefix-caching`):** Reuses the KV cache for the ~4,977-token system prompt across turns and calls (only the newest user turn needs prefill!).
- **Context Length (`--max-model-len 8192`):** Provides `~3,215` tokens for live conversation history beyond the system prompt.
- **VRAM Allocation (`--gpu-memory-utilization 0.70`):** Leaves ~7 GB for Faster-Whisper `large-v2` + F5-TTS (~21.5 GB total used out of 24.5 GB).

```bash
nohup /workspace/venv_llm/bin/python3 -m vllm.entrypoints.openai.api_server \
  --model /workspace/models/Qwen2.5-14B-Instruct-AWQ \
  --served-model-name qwen-llm \
  --port 8000 --host 0.0.0.0 \
  --gpu-memory-utilization 0.70 \
  --max-model-len 8192 \
  --enable-prefix-caching \
  --compilation-config '{"cudagraph_capture_sizes":[1,2,4,8]}' \
  </dev/null >/workspace/logs/vllm.log 2>&1 &
```

### Port 8004 — F5-TTS (`f5_server.py`)
**Critical Storage Note:** RunPod `/workspace` uses a network FUSE filesystem whose file locking (`flock`) can deadlock HuggingFace downloads, and repeated boots can hit HuggingFace 429 rate limits. Always copy model caches to fast local NVMe (`/opt/hf_cache`) once per container boot:
```bash
mkdir -p /opt/hf_cache/hub
cp -ru /workspace/models/huggingface_cache/hub/* /opt/hf_cache/hub/ 2>/dev/null || true
```
`f5_server.py` automatically detects `/opt/hf_cache/hub` and forces `HF_HUB_OFFLINE=1` (boots in **~4.8s**).

Start command:
```bash
cd /workspace
nohup /workspace/venv_f5/bin/python3 /workspace/f5_server.py \
  </dev/null >/workspace/logs/f5_tts.log 2>&1 &
```

### Port 8005 — Call Instance Engine (`call_instance_server.py`)
Loads Faster-Whisper `large-v2` (CUDA FP16, warms up 0.5s dummy array on startup) and caches all `63` interjection WAVs into RAM.

Start command:
```bash
cd /workspace
nohup /workspace/venv_tts/bin/python3 /workspace/call_instance_server.py \
  </dev/null >/workspace/logs/call_instance.log 2>&1 &
```

---

## 3. Safe Health Checks & Restart Rules

### Health Endpoints
```bash
curl -s http://127.0.0.1:8000/v1/models
curl -s http://127.0.0.1:8004/health
curl -s http://127.0.0.1:8005/health
# Expected Port 8005 output:
# {"status":"healthy","engine":"Call-Instance-Server","active_sessions":0,"whisper_loaded":true,"interjections_cached":63}
```

### Safe Restart Pattern (Never Self-Kill SSH Wrapper)
> **WARNING:** Never run `pkill -9 -f call_instance_server` inside the same `ssh "bash -c '...'"` command that starts `call_instance_server.py` — `pkill -f` matches the SSH `bash -c` command line itself and kills your restart script!

Always fetch exact PIDs using the `[x]name` bracket trick first:
```bash
OLD_PIDS=$(ps -eo pid,args | grep "[c]all_instance_server.py" | awk '{print $1}')
if [ -n "$OLD_PIDS" ]; then
    kill -9 $OLD_PIDS 2>/dev/null || true
    sleep 1
fi
nohup /workspace/venv_tts/bin/python3 /workspace/call_instance_server.py </dev/null >/workspace/logs/call_instance.log 2>&1 &
```
To stop vLLM cleanly, kill **both** `vllm.entrypoints` and `VLLM::EngineCore` PIDs (captured via `[v]llm` and `[V]LLM::EngineCore`) so VRAM frees completely before relaunching.

---

## 4. Client PC Tunneling & Deployment

- Client PCs do **not** talk directly to public ports `8000`/`8004`/`8005`.
- `local_agent.py` automatically launches an invisible `ssh.exe` port-forwarding daemon mapping `127.0.0.1:8000`, `8004`, and `8005` → `209.170.80.132:21513`.
- **When changing only server code (`call_instance_server.py` or `f5_server.py`):**
  1. `python -m py_compile call_instance_server.py` locally
  2. `scp -P 21513 -i ~/.ssh/id_ed25519 call_instance_server.py root@209.170.80.132:/workspace/call_instance_server.py`
  3. Restart Port `8005` (~10s). **No `.exe` rebuild or client config update needed.**
- **When spinning up a new RunPod pod (IP/port changes):**
  - Update `"ssh_host"` and `"ssh_port"` in `config.json` beside `SarahAgent.exe` on client PCs. No `.exe` rebuild needed unless bundling a fresh release.
