# 03 — Windows Client, Audio Routing & `.exe` Generation

The Windows client lives in `python_app/local_agent.py` and packages cleanly into a standalone portable folder (`SarahAgent.exe` + `_internal/`) via PyInstaller (`SarahAgent.spec`).

---

## 1. Local Client Architecture (`local_agent.py`)

### Configuration Resolution (`config.json` & `active_bot_cache.json`)
- **Executable / Config directory (`get_config_dir()`):** When frozen as `.exe`, resolves to the folder *containing* `SarahAgent.exe` (`os.path.dirname(sys.executable)`). Wait—do **not** rely on editing `config.json` inside `_internal/`; always keep editable `config.json` and `id_ed25519` directly **next to `SarahAgent.exe`**.
- **Bundled Asset directory (`get_asset_dir()`):** Uses `sys._MEIPASS` (`_internal/`) for read-only bundled assets (`smart-turn-v3.2-cpu.onnx`, `greeting_rogers.wav`, `greeting_telus.wav`, `dialer_test.html`, `interjections/presence_check.wav`).
- **Current `python_app/config.json` Schema:**
```json
{
  "laravel_url": "https://sales-agent.developers.ink",
  "runpod_ws_url": "ws://127.0.0.1:8005/ws_call",
  "runpod_tts_url": "http://127.0.0.1:8004/tts",
  "default_bot_id": "720491",
  "vicidial_port": 8765,
  "auto_ssh_tunnel": true,
  "ssh_host": "209.170.80.132",
  "ssh_port": 21513,
  "ssh_user": "root",
  "ssh_key_file": "id_ed25519"
}
```
- **Last Used Bot Persistence:** Switching bots saves the 6-digit code to `active_bot_cache.json` next to `.exe` (remember to keep `active_bot_cache.json` **out** of distributed zip archives so new clients start with `default_bot_id` from `config.json`).

### Auto-SSH Tunnel Manager (`ensure_ssh_tunnel()`)
1. Checks if local port `8005` is already open (allows manual/shared tunnels to reuse seamlessly).
2. Searches for `id_ed25519` in: `.exe` folder → `_MEIPASS` → `~/.ssh/`.
3. Copies key to `~/.ssh/sarah_agent_id_ed25519`, converts `\r\n` → `\n` (OpenSSH rejects CRLF keys), and sets strict Windows ACLs using `icacls`:
   - Grants current `%USERNAME%` write access temporarily → writes key → locks permissions via `icacls ... /inheritance:r /grant:r %USERNAME%:R`.
4. Spawns Windows `C:\Windows\System32\OpenSSH\ssh.exe` with `CREATE_NO_WINDOW`, forwarding `8000`, `8004`, and `8005`, `ExitOnForwardFailure=yes`, `BatchMode=yes`, `ServerAliveInterval=10`, plus a 5s background watchdog thread that auto-reconnects if dropped.

---

## 2. Virtual Audio Drivers & Windows Cable Routing

Required virtual audio drivers are stored under `v8/`:
- `v8/VBCABLE_Driver_Pack45.zip` (VB-Audio Virtual Cable — **CABLE Output / CABLE Input**)
- `v8/hifiv8/HiFiCableAsioBridgeSetup.exe` (VB-Audio Hi-Fi Cable — **Hi-Fi Cable Input / Output**)

### Strict Device Role Mapping (`resolve_audio_tunnels()`)
| Role | Direction | Windows Device Preference | Why |
| :--- | :--- | :--- | :--- |
| **AI Ear (Caller Voice)** | Input → Whisper | **MME** (or DirectSound) `CABLE Output` | Chrome/VICIdial speaker output feeds `CABLE Input`; MME avoids `WdmSyncIoctl` exclusive lock conflicts while Chrome holds the virtual cable |
| **AI Mouth (Sarah Voice)** | Sarah → Dialer | **WASAPI Exclusive** `Hi-Fi Cable Input` (`44100Hz`/`48kHz`, `2ch`, `512` samples, `float32`) | Eliminates MME `waveOut` clock drift & stereo crackle; VICIdial/WebRTC mic reads from `Hi-Fi Cable Output` |
| **Operator Monitor** | Listen-in | **WASAPI** `Realtek / Speakers / Headphones` | Muted by default (`MONITOR_MUTED = True`); mixes AI + Caller through jitter buffers when unmuted (`M` key or UI button) |

### CLI & Hotkeys
```text
SarahAgent.exe [--bot 720491] [--ear "..."] [--mouth "..."] [--monitor "..."] [--listen] [--cli]
```
- **Console / GUI Hotkeys (while active):**
  - `M`: Toggle Operator Monitor Mute/Unmute
  - `T`: Manual Transfer to Closer (`transfer_closer`, `dispo=XFER`, `closer=Danny`)
  - `H`: Manual Hangup & Dispo (`hangup_and_dispo`, `dispo=NI`)

---

## 3. Port `8765` Local Sync Server (`CallSyncHandler`)

Exposes CORS + `Access-Control-Allow-Private-Network: true` (required because VICIdial HTTPS pages fetch `http://127.0.0.1:8765`):

| Method & Path | Purpose |
| :--- | :--- |
| `GET /status` or `/health` | Returns `agent_ready`, `call_active`, `call_id`, `last_event`, `monitor_muted`, pending `command`, and last 10 `transcripts` |
| `GET /extension_command` | Polled every `80ms` by Chrome Extension (`content.js`); returns pending `{id, action, dispo, closer}` or `{"action": "none"}` |
| `POST /extension_command_ack` | Extension acknowledges command ID so Python clears `GLOBAL_STATE["command"]` |
| `POST /call_status` | Triggered by extension on `agc_live_call_on` (`on_call` + `lead_data`) or `dead`/`off` (`hangup`) |
| `GET /POST /toggle_monitor` | Toggles/sets speaker monitoring |
| `GET /` or `/dialer` or `/dialer_test.html` | Serves built-in local call simulator page for testing without VICIdial |

---

## 4. Building `SarahAgent.exe` & Client Zip

### PyInstaller Spec (`python_app/SarahAgent.spec`)
- **Entrypoint:** `local_agent.py`
- **Excluded Heavy Libs:** `torch`, `torchaudio`, `torchvision`, `tensorflow`, `cv2`, `matplotlib` (since Whisper/LLM/F5-TTS run on RunPod, keeping the zip ~171 MB instead of multiple GBs!)
- **Collected Packages:** `onnxruntime`, `sounddevice`, `soundfile`, `transformers` (needed for `WhisperFeatureExtractor` in `smart_turn.py`), `certifi`, `scipy`, `websockets`, `numpy`, `tkinter`
- **Bundled Data:**
  - `models/smart-turn-v3.2-cpu.onnx` → `models/`
  - `greeting_rogers.wav`, `greeting_telus.wav`, `dialer_test.html`, `id_ed25519` → `.`
  - `interjections/` → `interjections/`

### Exact Windows Build & Packaging Commands (PowerShell)
```powershell
Set-Location "E:\laragon\www\python_app (1)\python_app"
python -m PyInstaller --clean --noconfirm SarahAgent.spec
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Copy-Item "config.json" "dist\SarahAgent\config.json" -Force
Copy-Item "id_ed25519"  "dist\SarahAgent\id_ed25519"  -Force

# Remove dev cache if present so new PCs use default_bot_id
Remove-Item "dist\SarahAgent\active_bot_cache.json" -ErrorAction SilentlyContinue

Compress-Archive -Path "dist\SarahAgent\*" -DestinationPath "dist\SarahAgent_v2.4.zip" -CompressionLevel Optimal
```

### Deploying to a Client Operator PC
1. Install VB-Cable & Hi-Fi Cable (one-time) and set browser/dialer mic = `Hi-Fi Cable Output`, speaker = `CABLE Input`.
2. Unzip `SarahAgent_v2.3.zip`.
3. Double-click `SarahAgent.exe` (opens Tkinter login card selector, defaults to `#720491`, auto-connects SSH tunnel to RunPod).
4. **If RunPod pod IP/port changes later:** Just edit `ssh_host` and `ssh_port` in `config.json` next to `SarahAgent.exe` — no rebuild required.
