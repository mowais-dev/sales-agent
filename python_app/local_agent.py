"""
=============================================================================
SARAH 3-TIER VOICE AI SALES AGENT - RUNTIME & VICIDIAL BRIDGE
=============================================================================
Tier 1: Laravel Backend (Port 8001)   -> Bot persona, System prompt & 22 FAQs
Tier 2: RunPod GPU Engine (Port 8005) -> CUDA Faster-Whisper, vLLM, 34 RAM Clips, F5-TTS
Tier 3: Local Agent & UI (Port 8765)  -> Virtual Audio Tunnels, Vicidial Extension, UI Dashboard
=============================================================================
"""

import os
import sys
import time
import json
import uuid
import queue
import collections
import re
import math
import concurrent.futures
import asyncio
import threading
import subprocess
import atexit
import shutil
from pathlib import Path
import http.server
import ssl
from urllib.request import urlopen, Request
from urllib.error import URLError
try:
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())
except ImportError:
    certifi = None

AGENT_VERSION = "v2.6"
LAST_LARAVEL_ERROR = ""

def _safe_urlopen(req, timeout=10.0):
    """Opens HTTP/HTTPS requests reliably on any Windows PC (bundled certifi + antivirus SSL fallback)."""
    if isinstance(req, Request) and not req.has_header("User-agent"):
        req.add_header("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SarahAgent/2.1")
    ctx = None
    try:
        if certifi is not None and os.path.exists(certifi.where()):
            ctx = ssl.create_default_context(cafile=certifi.where())
        else:
            ctx = ssl.create_default_context()
    except Exception:
        ctx = None
    try:
        return urlopen(req, timeout=timeout, context=ctx)
    except Exception as e:
        err_str = str(e).upper()
        if (
            "CERTIFICATE" in err_str
            or "SSL" in err_str
            or isinstance(e, ssl.SSLError)
            or isinstance(getattr(e, "reason", None), ssl.SSLError)
        ):
            unverified_ctx = ssl._create_unverified_context()
            return urlopen(req, timeout=timeout, context=unverified_ctx)
        raise
import numpy as np
from scipy.signal import resample_poly
import sounddevice as sd
import websockets

# Ensure UTF-8 output on Windows consoles to prevent charmap / cp1252 emoji encoding errors
if sys.platform == "win32":
    try:
        if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if sys.stderr is not None and hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Windows optional non-blocking keyboard input
try:
    import msvcrt
    HAS_MSVCRT = True
except ImportError:
    HAS_MSVCRT = False

# ---------------------------------------------------------------------------
# ASSET & CONFIG DIRECTORY HELPERS (PYINSTALLER STANDALONE COMPATIBILITY)
# ---------------------------------------------------------------------------
def get_asset_dir():
    """Returns directory where bundled assets (models, wavs, html) are stored."""
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))

def get_config_dir():
    """Returns directory where user config and caches should be persisted (next to .exe)."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------------
VICIDIAL_PORT = 8765
LARAVEL_BASE_URL = os.environ.get("LARAVEL_URL", "https://sales-agent.developers.ink")
DEFAULT_BOT_ID = "720491"
RUNPOD_WS_URL = os.environ.get("RUNPOD_WS_URL", "ws://127.0.0.1:8005/ws_call")
RUNPOD_TTS_URL = os.environ.get("RUNPOD_TTS_URL", "http://127.0.0.1:8004/tts")
AUTO_SSH_TUNNEL = True
SSH_HOST = os.environ.get("RUNPOD_SSH_HOST", "203.57.40.65")
SSH_PORT = int(os.environ.get("RUNPOD_SSH_PORT", "10066"))
SSH_USER = os.environ.get("RUNPOD_SSH_USER", "root")
SSH_KEY_FILE = os.environ.get("RUNPOD_SSH_KEY", "id_ed25519")
WASAPI_EXCLUSIVE_MODE = "auto"
AUDIO_BLOCKSIZE = 0
SMART_TURN_CHECK_INTERVAL = 0.35 if (os.cpu_count() or 4) <= 2 else 0.25

print(f"🚀 SarahAgent {AGENT_VERSION} starting...", flush=True)

CONFIG_FILE = os.path.join(get_config_dir(), "config.json")
if os.path.exists(CONFIG_FILE):
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as _f:
            _cfg = json.load(_f)
            LARAVEL_BASE_URL = _cfg.get("laravel_url") or _cfg.get("laravel_endpoint") or LARAVEL_BASE_URL
            RUNPOD_WS_URL = _cfg.get("runpod_ws_url") or RUNPOD_WS_URL
            RUNPOD_TTS_URL = _cfg.get("runpod_tts_url") or RUNPOD_TTS_URL
            DEFAULT_BOT_ID = str(_cfg.get("default_bot_id") or _cfg.get("bot_code") or DEFAULT_BOT_ID)
            VICIDIAL_PORT = int(_cfg.get("vicidial_port") or _cfg.get("call_sync_port") or VICIDIAL_PORT)
            if "auto_ssh_tunnel" in _cfg:
                AUTO_SSH_TUNNEL = bool(_cfg.get("auto_ssh_tunnel"))
            if "wasapi_exclusive" in _cfg:
                WASAPI_EXCLUSIVE_MODE = _cfg.get("wasapi_exclusive")
            if _cfg.get("audio_blocksize"):
                AUDIO_BLOCKSIZE = int(_cfg.get("audio_blocksize"))
            if _cfg.get("ssh_host"):
                SSH_HOST = str(_cfg.get("ssh_host")).strip()
            if _cfg.get("ssh_port"):
                SSH_PORT = int(_cfg.get("ssh_port"))
            if _cfg.get("ssh_user"):
                SSH_USER = str(_cfg.get("ssh_user")).strip()
            if _cfg.get("ssh_key_file"):
                SSH_KEY_FILE = str(_cfg.get("ssh_key_file")).strip()
            
            # Normalize Laravel URL (strip trailing /knowledge-base, /api, or slashes)
            if LARAVEL_BASE_URL:
                LARAVEL_BASE_URL = re.sub(r'/(knowledge-base|api)?/?$', '', LARAVEL_BASE_URL.strip().rstrip('/'))
                
            print(f"✓ Loaded config.json: Laravel={LARAVEL_BASE_URL}, WS={RUNPOD_WS_URL}, SSH={SSH_USER}@{SSH_HOST}:{SSH_PORT}", flush=True)
    except Exception as _e:
        print(f"Warning reading config.json: {_e}", flush=True)

# ---------------------------------------------------------------------------
# BUILT-IN AUTO-SSH TUNNEL MANAGER (ZERO-CONFIG CLIENT ACCESS TO RUNPOD GPU)
# ---------------------------------------------------------------------------
_SSH_TUNNEL_PROC = None
_SSH_TUNNEL_STOP = threading.Event()

def _is_local_port_open(port=8005, timeout=0.25):
    import socket
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except Exception:
        return False

def _is_gpu_tunnel_healthy(timeout=4.0):
    if not _is_local_port_open(8005, timeout=0.25):
        return False
    try:
        req = Request("http://127.0.0.1:8005/health", headers={"Accept": "application/json"})
        with urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False

def _prepare_ssh_key():
    """Finds bundled or local SSH key and copies it to ~/.ssh/sarah_agent_key with strict ACLs."""
    candidates = []
    if os.path.isabs(SSH_KEY_FILE):
        candidates.append(SSH_KEY_FILE)
    else:
        candidates.append(os.path.join(get_config_dir(), SSH_KEY_FILE))
        candidates.append(os.path.join(get_asset_dir(), SSH_KEY_FILE))
        candidates.append(os.path.join(str(Path.home()), ".ssh", SSH_KEY_FILE))

    src_key = None
    for c in candidates:
        if os.path.exists(c):
            src_key = c
            break

    if not src_key:
        print(f"⚠️ [SSH Tunnel] Private key '{SSH_KEY_FILE}' not found in app folder or ~/.ssh/", flush=True)
        return None

    try:
        ssh_dir = Path.home() / ".ssh"
        ssh_dir.mkdir(parents=True, exist_ok=True)
        dest_key = ssh_dir / "sarah_agent_id_ed25519"

        # Copy key content cleanly with LF endings (OpenSSH requires LF, not CRLF)
        with open(src_key, "rb") as f_in:
            raw_key = f_in.read().replace(b"\r\n", b"\n")
        if dest_key.exists():
            try:
                # Ensure writable temporarily before overwriting
                if os.name == "nt":
                    user = os.environ.get("USERNAME") or os.getlogin()
                    subprocess.run(["icacls", str(dest_key), "/grant", f"{user}:F"], capture_output=True)
            except Exception:
                pass
        with open(dest_key, "wb") as f_out:
            f_out.write(raw_key)

        if os.name == "nt":
            user = os.environ.get("USERNAME") or os.getlogin()
            subprocess.run(
                ["icacls", str(dest_key), "/inheritance:r", "/grant:r", f"{user}:R"],
                capture_output=True
            )
        else:
            os.chmod(str(dest_key), 0o600)

        return str(dest_key)
    except Exception as e:
        print(f"⚠️ [SSH Tunnel] Could not prepare SSH key permissions: {e}", flush=True)
        return src_key

def _stop_ssh_tunnel():
    global _SSH_TUNNEL_PROC
    _SSH_TUNNEL_STOP.set()
    if _SSH_TUNNEL_PROC is not None:
        try:
            _SSH_TUNNEL_PROC.terminate()
            _SSH_TUNNEL_PROC.wait(timeout=2)
        except Exception:
            try:
                _SSH_TUNNEL_PROC.kill()
            except Exception:
                pass
        _SSH_TUNNEL_PROC = None

atexit.register(_stop_ssh_tunnel)

def ensure_ssh_tunnel():
    """Automatically starts and maintains the RunPod GPU SSH tunnel if not already running."""
    global _SSH_TUNNEL_PROC
    if not AUTO_SSH_TUNNEL or not SSH_HOST:
        return

    # Only tunnel when RUNPOD_WS_URL points to localhost/127.0.0.1
    if "127.0.0.1" not in RUNPOD_WS_URL and "localhost" not in RUNPOD_WS_URL:
        return

    if _is_local_port_open(8005, timeout=0.25):
        print(f"✓ [SSH Tunnel] RunPod GPU bridge already active on 127.0.0.1:8005", flush=True)
        return

    key_path = _prepare_ssh_key()
    if not key_path:
        return

    ssh_bin = "ssh"
    if os.name == "nt":
        win_ssh = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "OpenSSH" / "ssh.exe"
        if win_ssh.exists():
            ssh_bin = str(win_ssh)

    null_hosts = "NUL" if os.name == "nt" else "/dev/null"
    ssh_cmd = [
        ssh_bin,
        "-N",
        "-L", "8000:127.0.0.1:8000",
        "-L", "8004:127.0.0.1:8004",
        "-L", "8005:127.0.0.1:8005",
        "-p", str(SSH_PORT),
        "-i", key_path,
        "-o", "StrictHostKeyChecking=no",
        "-o", f"UserKnownHostsFile={null_hosts}",
        "-o", "BatchMode=yes",
        "-o", "ServerAliveInterval=10",
        "-o", "ServerAliveCountMax=3",
        "-o", "ExitOnForwardFailure=yes",
        f"{SSH_USER}@{SSH_HOST}",
    ]

    def _spawn():
        global _SSH_TUNNEL_PROC
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        _SSH_TUNNEL_PROC = subprocess.Popen(
            ssh_cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            creationflags=flags
        )

    print(f"🔌 [SSH Tunnel] Connecting to RunPod GPU ({SSH_USER}@{SSH_HOST}:{SSH_PORT})...", flush=True)
    try:
        _spawn()
    except Exception as e:
        print(f"⚠️ [SSH Tunnel] Failed to launch ssh: {e}", flush=True)
        return

    # Wait up to 8 seconds for OpenSSH to bind local port 8005
    connected = False
    for _ in range(25):
        time.sleep(0.3)
        if _SSH_TUNNEL_PROC and _SSH_TUNNEL_PROC.poll() is not None:
            err_out = ""
            try:
                err_out = _SSH_TUNNEL_PROC.stderr.read().decode("utf-8", errors="ignore").strip()
            except Exception:
                pass
            print(f"⚠️ [SSH Tunnel] Exited immediately: {err_out}", flush=True)
            break
        if _is_local_port_open(8005, timeout=0.25):
            connected = True
            break

    if connected:
        print(f"✓ [SSH Tunnel] Connected to RunPod GPU ({SSH_HOST}:{SSH_PORT}) -> Ports 8000, 8004, 8005 Ready!", flush=True)
    else:
        print(f"⚠️ [SSH Tunnel] Tunnel started, waiting for GPU services on {SSH_HOST}:{SSH_PORT}...", flush=True)

    # Background auto-reconnect watchdog
    def _watchdog():
        global _SSH_TUNNEL_PROC
        while not _SSH_TUNNEL_STOP.is_set():
            time.sleep(5)
            if _SSH_TUNNEL_STOP.is_set():
                break
            if _SSH_TUNNEL_PROC is not None and _SSH_TUNNEL_PROC.poll() is not None:
                if not _is_gpu_tunnel_healthy(timeout=1.5):
                    print(f"🔄 [SSH Tunnel] Connection dropped. Reconnecting to {SSH_HOST}:{SSH_PORT}...", flush=True)
                    try:
                        _spawn()
                    except Exception:
                        pass

    t = threading.Thread(target=_watchdog, daemon=True)
    t.start()

CACHE_BOT_FILE = os.path.join(get_config_dir(), "active_bot_cache.json")

def load_cached_bot_id():
    try:
        if os.path.exists(CACHE_BOT_FILE):
            with open(CACHE_BOT_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                return str(d.get("bot_code", DEFAULT_BOT_ID))
    except Exception:
        pass
    return DEFAULT_BOT_ID

def save_cached_bot_id(bot_code):
    try:
        with open(CACHE_BOT_FILE, "w", encoding="utf-8") as f:
            json.dump({"bot_code": str(bot_code)}, f, indent=2)
    except Exception:
        pass

ACTIVE_BOT = {
    "bot_code": load_cached_bot_id(),
    "bot_name": "Sarah",
    "company_name": "Rogers",
    "voice_persona": "cloned_sarah",
    "greeting": "",
    "script_bundle": {}
}

SAMPLE_RATE_IN = 16000    # 16kHz for Whisper
SAMPLE_RATE_OUT = 48000   # Native 48kHz for WASAPI & WebRTC phone line
CHUNK_SIZE_IN = 1024      # chunk size
VAD_ENERGY_THRESHOLD = 0.012  # Sensitive RMS threshold for telephone caller audio (cable noise floor ~0.006-0.008)
VAD_SILENCE_TIMEOUT = 0.90    # Fallback timeout if Smart Turn is unavailable
SMART_TURN_MIN_SILENCE = 0.72 # 720ms minimum pause before Smart Turn check so callers finish multi-part questions
SMART_TURN_MAX_SILENCE = 1.85 # 1.85s patient grace window when Smart Turn sees caller paused mid-thought

# Load Smart Turn v3.2 ONNX for intelligent conversational turn detection
try:
    from smart_turn import SmartTurnDetector
    SMART_TURN_DETECTOR = SmartTurnDetector(threshold=0.65)
except Exception as _st_err:
    print(f"⚠️ [Smart Turn] Could not load SmartTurnDetector: {_st_err}. Falling back to standard VAD.")
    SMART_TURN_DETECTOR = None

# ---------------------------------------------------------------------------
# GLOBAL STATE & AUDIO TUNNELS
# ---------------------------------------------------------------------------
GLOBAL_STATE = {
    "call_active": False,
    "call_id": None,
    "lead_data": {},
    "call_start_time": 0.0,
    "last_event": "idle",
    "transcripts": [],
    "command": None,
    "command_lock": threading.Lock()
}

AUDIO_CONFIG = {
    "ear_idx": None,      # Input from Vicidial/Chrome phone line (CABLE Output)
    "mouth_idx": None,    # Output to Vicidial/Chrome phone line (Hi-Fi Cable Input)
    "mon_idx": None,      # Output to Operator Physical Speakers (Realtek)
    "ear_name": "None",
    "mouth_name": "None",
    "mon_name": "None",
    "ear_sr": 48000,
    "mouth_sr": 48000,
    "mouth_channels": 2,
    "mon_sr": 48000,
    "mon_channels": 2
}

MONITOR_MUTED = True  # Default: Silent Tunnel Mode (0 sound on physical PC speakers)
MONITOR_LOCK = threading.Lock()

class _MonitorSourceBuffer:
    """Per-source (AI / Caller) jitter buffer with stateful linear resampler."""
    def __init__(self, prime_ms=60, max_ms=300):
        self.lock = threading.Lock()
        self.buf = np.zeros(0, dtype=np.float32)
        self.primed = False
        self.prime_ms = prime_ms
        self.max_ms = max_ms
        self._src_sr = None
        self._phase = 0.0
        self._last = 0.0

    def reset(self):
        with self.lock:
            self.buf = np.zeros(0, dtype=np.float32)
            self.primed = False
            self._phase = 0.0
            self._last = 0.0

    def _resample(self, arr, src_sr, dst_sr):
        if len(arr) == 0:
            return arr
        if src_sr == dst_sr:
            self._last = float(arr[-1])
            return arr
        if self._src_sr != src_sr:
            self._src_sr = src_sr
            self._phase = 0.0
        step = src_sr / float(dst_sr)
        ext = np.concatenate(([self._last], arr)).astype(np.float32)
        n_avail = len(ext) - 1
        positions = np.arange(self._phase, n_avail, step, dtype=np.float64)
        self._last = float(arr[-1])
        if len(positions) == 0:
            self._phase -= n_avail
            return np.zeros(0, dtype=np.float32)
        idx = positions.astype(np.int64)
        frac = (positions - idx).astype(np.float32)
        out = ext[idx] * (1.0 - frac) + ext[idx + 1] * frac
        self._phase = positions[-1] + step - n_avail
        return out.astype(np.float32)

    def push(self, arr, src_sr, dst_sr):
        res = self._resample(arr, int(src_sr), int(dst_sr))
        if len(res) == 0:
            return
        with self.lock:
            self.buf = np.concatenate((self.buf, res))
            max_len = int(dst_sr * self.max_ms / 1000.0)
            if len(self.buf) > max_len:
                keep = int(dst_sr * self.prime_ms / 1000.0)
                self.buf = self.buf[-keep:]

    def pull(self, frames, dst_sr):
        with self.lock:
            if not self.primed:
                if len(self.buf) >= int(dst_sr * self.prime_ms / 1000.0):
                    self.primed = True
                else:
                    return None
            if len(self.buf) >= frames:
                out = self.buf[:frames].copy()
                self.buf = self.buf[frames:]
                return out
            # Underflow: play remaining samples with a smooth fade-out, then re-prime
            out = np.zeros(frames, dtype=np.float32)
            n = len(self.buf)
            if n:
                tail = self.buf.copy()
                fade = min(n, 64)
                tail[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
                out[:n] = tail
            self.buf = np.zeros(0, dtype=np.float32)
            self.primed = False
            return out

MONITOR_BOT_BUF = _MonitorSourceBuffer(prime_ms=40, max_ms=300)
MONITOR_CALLER_BUF = _MonitorSourceBuffer(prime_ms=40, max_ms=300)
MONITOR_STREAM_SR = 44100
CURRENT_MOUTH_BUFFER = [np.zeros(0, dtype=np.float32), 0]  # [buffer_array, read_pos]

AUDIO_PLAYBACK_QUEUE = queue.Queue()  # Mouth stream to phone line
MONITOR_QUEUE = queue.Queue(maxsize=150)  # Operator speaker stream
GUI_EVENT_QUEUE = queue.Queue()  # Events pushed to Tkinter GUI

STOP_PLAYBACK_EVENT = threading.Event()
CALL_STOP_EVENT = threading.Event()
BOT_SPEECH_TIMESTAMP = {"start": 0.0}
BOT_IS_TALKING = threading.Event()
GREETING_PLAYING_EVENT = threading.Event()
GREETING_END_TIME = [0.0]
CUSTOMER_VERIFIED_SPEECH = [False]  # Strictly True only when customer speaks actual words transcribed by Whisper
GLOBAL_STREAMS = {"mouth": None, "mon": None}

# 0ms RAM Cache for Turn 1 Greetings and Dead Air Presence Check (Stored at native WASAPI float32)
GREETING_RAM_CACHE = {}
PRESENCE_CHECK_RAM_CACHE = [None]

def preload_greetings(target_sr=48000):
    """Pre-loads Turn 1 greeting and presence check audio into RAM resampled cleanly to target_sr float32."""
    global GREETING_RAM_CACHE, PRESENCE_CHECK_RAM_CACHE
    try:
        import soundfile as sf
        base_dir = get_asset_dir()
        for cname in ["rogers", "telus"]:
            fpath = os.path.join(base_dir, f"greeting_{cname}.wav")
            if os.path.exists(fpath):
                data_arr, orig_sr = sf.read(fpath, dtype="float32")
                if data_arr.ndim > 1:
                    data_arr = data_arr[:, 0]
                if orig_sr != target_sr:
                    g = math.gcd(target_sr, orig_sr)
                    up = target_sr // g
                    down = orig_sr // g
                    data_arr = resample_poly(data_arr, up, down).astype(np.float32)
                peak = float(np.max(np.abs(data_arr)))
                if peak > 0.95:
                    data_arr = data_arr * (0.92 / peak)
                GREETING_RAM_CACHE[cname] = data_arr
                print(f"✓ Preloaded {cname.capitalize()} greeting into RAM ({len(data_arr)/target_sr:.1f}s @ {target_sr}Hz float32)", flush=True)

        # Preload Presence Check ("Hey, are you still there?")
        p_path = os.path.join(base_dir, "interjections", "presence_check.wav")
        if os.path.exists(p_path):
            p_arr, orig_sr = sf.read(p_path, dtype="float32")
            if p_arr.ndim > 1:
                p_arr = p_arr[:, 0]
            if orig_sr != target_sr:
                g = math.gcd(target_sr, orig_sr)
                up = target_sr // g
                down = orig_sr // g
                p_arr = resample_poly(p_arr, up, down).astype(np.float32)
            peak = float(np.max(np.abs(p_arr)))
            if peak > 0.95:
                p_arr = p_arr * (0.92 / peak)
            PRESENCE_CHECK_RAM_CACHE[0] = p_arr
            print(f"✓ Preloaded Presence Check into RAM ({len(p_arr)/target_sr:.1f}s @ {target_sr}Hz float32)", flush=True)
    except Exception as e:
        print(f"Note loading greeting cache: {e}", flush=True)

# ---------------------------------------------------------------------------
# AUDIO ROUTING RESOLVER (PREFERS WINDOWS WASAPI FOR 0-JITTER TEAR-FREE PIPELINE)
# ---------------------------------------------------------------------------
def resolve_audio_tunnels(ear_arg=None, mouth_arg=None, mon_arg=None):
    """
    Auto-detects and binds dedicated audio cables:
    - Prioritizes Windows WASAPI Host API to eliminate MME waveOut clock slip and crackle.
    - Ear (Customer voice): Strictly 'CABLE Output' (where dialer/WhatsApp outputs caller audio)
    - Mouth (AI voice): Strictly 'Hi-Fi Cable Input' (where dialer/WhatsApp captures agent mic)
    - Monitor: Speakers (Realtek) for live operator listen-in (Muted by default)
    """
    devices = sd.query_devices()
    hostapis = sd.query_hostapis()

    def get_api_name(dev):
        try:
            return hostapis[dev['hostapi']]['name'].lower()
        except Exception:
            return ""

    def is_virtual(name):
        nm = name.lower()
        return any(k in nm for k in ['cable', 'blackhole', 'virtual', 'vb-audio', 'voicemeeter'])

    def is_hifi(name):
        nm = name.lower()
        return 'hi-fi' in nm or 'hifi' in nm

    def pick_device(is_input, checks):
        """Return first device index matching the highest-priority predicate in checks."""
        ch_key = 'max_input_channels' if is_input else 'max_output_channels'
        for pred in checks:
            for i, d in enumerate(devices):
                if d.get(ch_key, 0) > 0:
                    nm = (d.get('name') or '').lower()
                    api = get_api_name(d)
                    if pred(nm, api):
                        return i
        return None

    # Ear (Input from WhatsApp/Vicidial): Prefer MME 'CABLE Output', fallback DirectSound/any/VB-Audio Virtual Cable
    ear_cand = pick_device(True, [
        lambda nm, api: 'cable output' in nm and not is_hifi(nm) and '16 ch' not in nm and 'mme' in api,
        lambda nm, api: 'cable output' in nm and not is_hifi(nm) and '16 ch' not in nm and 'directsound' in api,
        lambda nm, api: 'cable output' in nm and not is_hifi(nm) and '16 ch' not in nm,
        lambda nm, api: 'vb-audio virtual cable' in nm and not is_hifi(nm) and '16 ch' not in nm,
    ])

    # Mouth (Output to WhatsApp/Vicidial mic): Prefer WASAPI Hi-Fi Cable ('Hi-Fi Cable Input' OR 'Speakers (VB-Audio Hi-Fi Cable)')
    mouth_cand = pick_device(False, [
        lambda nm, api: is_hifi(nm) and '16 ch' not in nm and 'wasapi' in api,
        lambda nm, api: is_hifi(nm) and '16 ch' not in nm,
        lambda nm, api: 'cable input' in nm and '16 ch' not in nm and 'wasapi' in api,
        lambda nm, api: 'cable input' in nm and '16 ch' not in nm,
    ])

    # Monitor (Physical Speakers for operator): Prefer WASAPI Realtek / Speakers
    mon_cand = pick_device(False, [
        lambda nm, api: not is_virtual(nm) and any(k in nm for k in ['speaker', 'headphone', 'realtek', 'built-in']) and 'wasapi' in api,
        lambda nm, api: not is_virtual(nm) and any(k in nm for k in ['speaker', 'headphone', 'realtek', 'built-in']),
    ])

    def match_arg(val, is_input=True):
        if val is None:
            return None
        val_str = str(val).strip().lower()
        if val_str.isdigit():
            idx = int(val_str)
            if idx < len(devices):
                ch = devices[idx]['max_input_channels'] if is_input else devices[idx]['max_output_channels']
                if ch > 0:
                    return idx
        for i, d in enumerate(devices):
            ch = d['max_input_channels'] if is_input else d['max_output_channels']
            if ch > 0 and val_str in d['name'].lower():
                return i
        return None

    ear_idx = match_arg(ear_arg, is_input=True) or ear_cand or sd.default.device[0]
    mouth_idx = match_arg(mouth_arg, is_input=False) or mouth_cand or sd.default.device[1]
    mon_idx = match_arg(mon_arg, is_input=False) or mon_cand

    ear_dev = devices[ear_idx] if ear_idx is not None else {}
    mouth_dev = devices[mouth_idx] if mouth_idx is not None else {}
    mon_dev = devices[mon_idx] if mon_idx is not None else {}

    # Configure Hi-Fi Cable Input via WASAPI (Exclusive on multi-core desktop; Buffered Shared on low-core VPS/RDP)
    mouth_extra_settings = None
    mouth_sr = int(mouth_dev.get("default_samplerate", 48000))
    mouth_ch = max(1, min(2, mouth_dev.get("max_output_channels", 2)))
    if isinstance(WASAPI_EXCLUSIVE_MODE, bool):
        use_exclusive = WASAPI_EXCLUSIVE_MODE
    elif isinstance(WASAPI_EXCLUSIVE_MODE, str) and WASAPI_EXCLUSIVE_MODE.strip().lower() in ("true", "false"):
        use_exclusive = (WASAPI_EXCLUSIVE_MODE.strip().lower() == "true")
    else:
        use_exclusive = ((os.cpu_count() or 4) > 4 and AUTO_SSH_TUNNEL)
    eff_blocksize = AUDIO_BLOCKSIZE if AUDIO_BLOCKSIZE > 0 else (512 if use_exclusive else 2048)

    mouth_dev_name = (mouth_dev.get("name") or "").lower()
    if is_hifi(mouth_dev_name) and hasattr(sd, "WasapiSettings"):
        target_sr = 44100
        wasapi_out_idx = None
        for idx, d in enumerate(devices):
            api_name = get_api_name(d)
            if "wasapi" in api_name:
                nm = (d.get("name") or "").lower()
                if is_hifi(nm) and "16 ch" not in nm and d.get("max_input_channels", 0) > 0:
                    target_sr = int(d.get("default_samplerate", 44100))
                elif is_hifi(nm) and "16 ch" not in nm and d.get("max_output_channels", 0) > 0:
                    wasapi_out_idx = idx
        if wasapi_out_idx is not None:
            actual_mouth_name = devices[wasapi_out_idx].get("name", "Hi-Fi Cable Input")
            if use_exclusive:
                try:
                    ws_ex = sd.WasapiSettings(exclusive=True)
                    sd.check_output_settings(
                        device=wasapi_out_idx,
                        samplerate=target_sr,
                        channels=2,
                        dtype='float32',
                        extra_settings=ws_ex
                    )
                    mouth_idx = wasapi_out_idx
                    mouth_sr = target_sr
                    mouth_ch = 2
                    mouth_extra_settings = ws_ex
                    print(f"✓ Locked {actual_mouth_name} to WASAPI Exclusive @ {mouth_sr}Hz 2ch (blocksize={eff_blocksize})", flush=True)
                except Exception as e:
                    use_exclusive = False
                    eff_blocksize = AUDIO_BLOCKSIZE if AUDIO_BLOCKSIZE > 0 else 2048
                    print(f"Note: WASAPI Exclusive fallback to Shared: {e}", flush=True)
            if not use_exclusive:
                mouth_idx = wasapi_out_idx
                mouth_sr = int(devices[wasapi_out_idx].get("default_samplerate", target_sr))
                mouth_ch = 2
                mouth_extra_settings = None
                print(f"✓ Bound {actual_mouth_name} to WASAPI Shared @ {mouth_sr}Hz 2ch (blocksize={eff_blocksize}, VPS-Safe Buffer)", flush=True)
            mouth_dev = devices[mouth_idx]

    AUDIO_CONFIG["ear_idx"] = ear_idx
    AUDIO_CONFIG["mouth_idx"] = mouth_idx
    AUDIO_CONFIG["mon_idx"] = mon_idx
    AUDIO_CONFIG["ear_name"] = ear_dev.get("name", "None")
    AUDIO_CONFIG["mouth_name"] = mouth_dev.get("name", "None")
    AUDIO_CONFIG["mon_name"] = mon_dev.get("name", "None")

    AUDIO_CONFIG["ear_sr"] = int(ear_dev.get("default_samplerate", 48000))
    AUDIO_CONFIG["mouth_sr"] = mouth_sr
    AUDIO_CONFIG["mouth_channels"] = mouth_ch
    AUDIO_CONFIG["mouth_extra_settings"] = mouth_extra_settings
    AUDIO_CONFIG["mouth_blocksize"] = eff_blocksize
    AUDIO_CONFIG["mon_sr"] = int(mon_dev.get("default_samplerate", 48000))
    AUDIO_CONFIG["mon_channels"] = max(1, min(2, mon_dev.get("max_output_channels", 2)))

    return ear_idx, mouth_idx, mon_idx

def is_speaker_echo(transcribed_text: str) -> bool:
    """Detects only unambiguous verbatim Sarah/Hina self-echo leaked from dialer sidetone (never suppresses caller questions about $50, Apple/Samsung, or Rogers)."""
    if not transcribed_text:
        return False
    t = re.sub(r'[^a-zA-Z0-9\s]', '', transcribed_text.lower()).strip()
    self_phrases = [
        "this is sarah", "my name is sarah",
        "this is hina", "my name is hina",
        "this is haina", "my name is haina",
        "ok so my name is sarah", "okay so my name is sarah",
        "ok so my name is hina", "okay so my name is hina",
        "the reason for my call is that rogers is offering",
        "the reason for my call is rogers exclusive",
        "exclusive loyalty promotion a brand new cell phone",
        "connect your line to our senior specialist to finalize"
    ]
    return any(p in t for p in self_phrases)

def is_answering_machine(text: str) -> bool:
    """Detects if incoming speech is an automated voicemail, answering machine, or operator intercept."""
    if not text:
        return False
    t = text.lower().strip()
    t_norm = re.sub(r"[^a-z0-9\s'?]", " ", t)
    t_norm = re.sub(r"\s+", " ", t_norm).strip()

    # Unambiguous automated voicemail, IVR Call Control, and carrier intercept signatures
    hard_am_signatures = [
        # Carrier Call Control & IVR screening
        "call control", "had control", "has call control", "call controlling",
        "prove you are not", "automated caller", "to prove you are", "to be connected",
        "press five", "press 5", "press one", "press 1", "press two", "press 2",
        "press three", "press 3", "press four", "press 4", "press pound",

        # Unambiguous voicemail & recording prompts
        "voicemail", "voice mail", "mailbox", "mailbox is full",
        "reach the voicemail", "reached the voicemail",
        "after the tone", "after the beep", "at the tone", "at the beep",
        "at the sound of the tone", "at the sound of the beep",
        "sound of the tone", "sound of the beep",
        "start of the tone", "start of the beep",
        "record at the tone", "record at the beep",
        "leave a message", "leave your message", "please leave a message",
        "please record your message", "record your message",
        "leave a detailed message", "leave a brief message",
        "leave your name", "please leave your name",
        "name and number", "name and message",
        "can't come to the phone", "cannot come to the phone", "unable to come to the phone",
        "unable to take your call", "unable to take the call",
        "not available to answer", "not available to take your call", "not available to take",
        "cannot take your call", "call has been forwarded",
        "temporarily unavailable", "temporary unavailable",
        "away from my desk", "out of the office",

        # Carrier / telco / SIT intercept recordings
        "the person you are calling", "party you are calling", "party is not answering",
        "is not answering", "cannot be reached", "is not reachable",
        "switched off", "out of coverage", "power off", "subscriber",
        "number you have dialed", "number you dialed", "number you have called",
        "number you have died",  # Common Whisper transcription of "number you have dialed"
        "call could not be completed", "unallocated number",
        "has been disconnected", "number is disconnected",
        "no longer in service", "is not in service", "not in service", "out of service",
        "line is busy", "busy at the moment", "try calling later", "try again later",
        "please try later", "system message", "automated system", "automated operator",
        "check the number and try again", "check the number and dial again",
        "please check the number", "service please check",
    ]
    for sig in hard_am_signatures:
        if sig in t:
            return True

    # Live human question / callback-number request guard: never treat a caller asking
    # for our callback number or asking a direct question as an answering machine.
    human_question_or_cb_cues = (
        "?", "your number", "any number", "phone number", "callback number", "call back number",
        "what is ", "what's ", "whats ", "do you have", "can i ", "could i ", "should i ",
        "so i can ", "so that i can ", "to call you back",
        "i will call you back", "i'll call you back", "i can call you back", "let me call you back",
    )
    if any(cue in t_norm for cue in human_question_or_cb_cues):
        return False

    # Secondary voicemail availability phrases (only evaluated on non-question utterances)
    soft_am_signatures = [
        "try later", "please try again", "not answering", "currently busy",
        "call failed", "no one is available", "away from the phone", "not available right now",
        "leave your number", "check the number",
        "call you back as soon as", "call you back shortly", "call back as soon as",
        "get back to you as soon as", "will get back to you",
        "will return your call", "return your call as soon as", "back as soon as",
    ]
    return any(sig in t_norm for sig in soft_am_signatures)

def reset_call_state():
    """Resets all call flags, clears audio playback queue and buffers for clean call-to-call isolation."""
    CALL_STOP_EVENT.clear()
    STOP_PLAYBACK_EVENT.clear()
    GREETING_PLAYING_EVENT.clear()
    BOT_IS_TALKING.clear()
    CUSTOMER_VERIFIED_SPEECH[0] = False
    GREETING_END_TIME[0] = 0.0
    while not AUDIO_PLAYBACK_QUEUE.empty():
        try:
            AUDIO_PLAYBACK_QUEUE.get_nowait()
        except queue.Empty:
            break
    CURRENT_MOUTH_BUFFER[0] = np.zeros(0, dtype=np.float32)
    CURRENT_MOUTH_BUFFER[1] = 0
    MONITOR_BOT_BUF.reset()
    MONITOR_CALLER_BUF.reset()
    LAST_MOUTH_SAMPLE[0] = 0.0
    SPEAKER_ENERGY[0] = 0.0
    GLOBAL_STATE["last_transfer_comment"] = ""
    GLOBAL_STATE["call_transcript_start_idx"] = len(GLOBAL_STATE.get("transcripts", []))

# ---------------------------------------------------------------------------
# MUTE / UNMUTE OPERATOR MONITOR
# ---------------------------------------------------------------------------
def set_monitor_muted(muted: bool):
    global MONITOR_MUTED
    with MONITOR_LOCK:
        MONITOR_MUTED = bool(muted)
        if MONITOR_MUTED:
            MONITOR_BOT_BUF.reset()
            MONITOR_CALLER_BUF.reset()

    GUI_EVENT_QUEUE.put({"type": "monitor_muted", "muted": MONITOR_MUTED})
    status = "🔇 MUTED (Silent Tunnel Mode)" if MONITOR_MUTED else f"🔊 UNMUTED — Hearing Caller + AI on {AUDIO_CONFIG['mon_name']}"
    print(f"\n🎧 [Monitor Audio] {status}", flush=True)
    return MONITOR_MUTED

def toggle_monitor_mute():
    return set_monitor_muted(not MONITOR_MUTED)

# ---------------------------------------------------------------------------
# DIALER COMMAND QUEUE (100% VICIDIAL PARITY)
# ---------------------------------------------------------------------------
_LOCAL_MOBILE_PATTERNS = [
    (re.compile(r"\b(?:apple\s+)?i\s*[- ]?\s*phone\s*(?:18|eighteen)\s*pro\s*max\b", re.I), "Apple iPhone 18 Pro Max"),
    (re.compile(r"\b(?:apple\s+)?i\s*[- ]?\s*phone\s*(?:18|eighteen)\s*pro\b", re.I), "Apple iPhone 18 Pro"),
    (re.compile(r"\b(?:apple\s+)?i\s*[- ]?\s*phone\s*(?:17|seventeen)\s*pro\s*max\b", re.I), "Apple iPhone 17 Pro Max"),
    (re.compile(r"\b(?:apple\s+)?i\s*[- ]?\s*phone\s*(?:17|seventeen)\s*pro\b", re.I), "Apple iPhone 17 Pro"),
    (re.compile(r"\b(?:apple\s+)?i\s*[- ]?\s*phone\s*(?:16|sixteen)\s*pro\s*max\b", re.I), "Apple iPhone 16 Pro Max"),
    (re.compile(r"\b(?:apple\s+)?i\s*[- ]?\s*phone\s*(?:16|sixteen)\s*pro\b", re.I), "Apple iPhone 16 Pro"),
    (re.compile(r"\b(?:apple\s+)?i\s*[- ]?\s*phone\s*(?:18|eighteen)\b", re.I), "Apple iPhone 18"),
    (re.compile(r"\b(?:apple\s+)?i\s*[- ]?\s*phone\s*(?:17|seventeen)\b", re.I), "Apple iPhone 17"),
    (re.compile(r"\b(?:apple\s+)?i\s*[- ]?\s*phone\s*(?:16|sixteen)\b", re.I), "Apple iPhone 16"),
    (re.compile(r"\b(?:18|eighteen)\s*pro\s*max\b", re.I), "Apple iPhone 18 Pro Max"),
    (re.compile(r"\b(?:18|eighteen)\s*pro\b", re.I), "Apple iPhone 18 Pro"),
    (re.compile(r"\b(?:17|seventeen)\s*pro\s*max\b", re.I), "Apple iPhone 17 Pro Max"),
    (re.compile(r"\b(?:17|seventeen)\s*pro\b", re.I), "Apple iPhone 17 Pro"),
    (re.compile(r"\b(?:samsung\s+)?(?:galaxy\s+)?s\s*[- ]?\s*26\s*ultra\b", re.I), "Samsung Galaxy S26 Ultra"),
    (re.compile(r"\b(?:samsung\s+)?(?:galaxy\s+)?s\s*[- ]?\s*25\s*ultra\b", re.I), "Samsung Galaxy S25 Ultra"),
    (re.compile(r"\b(?:samsung\s+)?(?:galaxy\s+)?s\s*[- ]?\s*24\s*ultra\b", re.I), "Samsung Galaxy S24 Ultra"),
    (re.compile(r"\b(?:samsung\s+)?(?:galaxy\s+)?s\s*[- ]?\s*26\s*(?:\+|plus)?\b", re.I), "Samsung Galaxy S26"),
    (re.compile(r"\b(?:samsung\s+)?(?:galaxy\s+)?s\s*[- ]?\s*25\s*(?:\+|plus)?\b", re.I), "Samsung Galaxy S25"),
    (re.compile(r"\b(?:samsung\s+)?(?:galaxy\s+)?s\s*[- ]?\s*24\s*(?:\+|plus)?\b", re.I), "Samsung Galaxy S24"),
    (re.compile(r"\b(?:google\s+)?pixel\s*(?:11|eleven)\s*pro\s*xl\b", re.I), "Google Pixel 11 Pro XL"),
    (re.compile(r"\b(?:google\s+)?pixel\s*(?:10|ten)\s*pro\s*xl\b", re.I), "Google Pixel 10 Pro XL"),
    (re.compile(r"\b(?:google\s+)?pixel\s*(?:11|eleven)\s*pro\b", re.I), "Google Pixel 11 Pro"),
    (re.compile(r"\b(?:google\s+)?pixel\s*(?:10|ten)\s*pro\b", re.I), "Google Pixel 10 Pro"),
    (re.compile(r"\b(?:google\s+)?pixel\s*(?:11|eleven)\b", re.I), "Google Pixel 11"),
    (re.compile(r"\b(?:google\s+)?pixel\s*(?:10|ten)\b", re.I), "Google Pixel 10"),
    (re.compile(r"\b(?:google\s+)?pixel\s*(?:9|nine)\s*pro\b", re.I), "Google Pixel 9 Pro"),
    (re.compile(r"\b(?:google\s+)?pixel\s*(?:9|nine)\b", re.I), "Google Pixel 9"),
]
_LOCAL_MOBILE_BRAND_FALLBACKS = [
    (re.compile(r"\b(?:apple\s+)?i\s*[- ]?\s*phone\b|\bapple\b", re.I), "Apple iPhone"),
    (re.compile(r"\bsamsung(?:\s+galaxy)?\b|\bgalaxy\b", re.I), "Samsung Galaxy"),
    (re.compile(r"\b(?:google\s+)?pixel\b|\bgoogle\b", re.I), "Google Pixel"),
]
_LOCAL_COLOR_PATTERNS = [
    (re.compile(r"\btitanium\s+silver\s+blue\b", re.I), "Titanium Silver Blue"),
    (re.compile(r"\btitanium\s+white\s+silver\b", re.I), "Titanium White Silver"),
    (re.compile(r"\btitanium\s+gray\b|\btitanium\s+grey\b", re.I), "Titanium Gray"),
    (re.compile(r"\btitanium\s+black\b", re.I), "Titanium Black"),
    (re.compile(r"\bdesert\s+titanium\b", re.I), "Desert Titanium"),
    (re.compile(r"\bnatural\s+titanium\b", re.I), "Natural Titanium"),
    (re.compile(r"\bcosmic\s+orange\b", re.I), "Cosmic Orange"),
    (re.compile(r"\bdeep\s+blue\b", re.I), "Deep Blue"),
    (re.compile(r"\bcobalt\s+violet\b", re.I), "Cobalt Violet"),
    (re.compile(r"\bsky\s+blue\b", re.I), "Sky Blue"),
    (re.compile(r"\bburgundy\b", re.I), "Burgundy"),
    (re.compile(r"\bglacier\b", re.I), "Glacier"),
    (re.compile(r"\bsilver\b", re.I), "Silver"),
    (re.compile(r"\bblack\b", re.I), "Black"),
    (re.compile(r"\bwhite\b", re.I), "White"),
    (re.compile(r"\bobsidian\b", re.I), "Obsidian"),
    (re.compile(r"\bcanyon\b", re.I), "Canyon"),
    (re.compile(r"\bolive\b", re.I), "Olive"),
    (re.compile(r"\bfog\b", re.I), "Fog"),
    (re.compile(r"\bmoonstone\b", re.I), "Moonstone"),
    (re.compile(r"\bjade\b", re.I), "Jade"),
    (re.compile(r"\bporcelain\b", re.I), "Porcelain"),
    (re.compile(r"\bblue\b", re.I), "Blue"),
    (re.compile(r"\bviolet\b", re.I), "Violet"),
    (re.compile(r"\borange\b", re.I), "Orange"),
    (re.compile(r"\bred\b", re.I), "Red"),
    (re.compile(r"\bgreen\b", re.I), "Green"),
    (re.compile(r"\bpurple\b", re.I), "Purple"),
    (re.compile(r"\bpink\b", re.I), "Pink"),
    (re.compile(r"\bgold\b", re.I), "Gold"),
    (re.compile(r"\bgr[ae]y\b", re.I), "Gray"),
    (re.compile(r"\bhazel\b", re.I), "Hazel"),
]
_LOCAL_CARRIER_PATTERNS = [
    (re.compile(r"\bvirgin\s*(?:plus|mobile)?\b", re.I), "Virgin Plus"),
    (re.compile(r"\bpublic\s+mobile\b", re.I), "Public Mobile"),
    (re.compile(r"\blucky\s+mobile\b|\blucky\b", re.I), "Lucky Mobile"),
    (re.compile(r"\bfreedom(?:\s+mobile)?\b", re.I), "Freedom Mobile"),
    (re.compile(r"\bpetro[- ]?canada\b", re.I), "Petro-Canada Mobility"),
    (re.compile(r"\bpc\s+mobile\b", re.I), "PC Mobile"),
    (re.compile(r"\brogers\b", re.I), "Rogers"),
    (re.compile(r"\bfido\b", re.I), "Fido"),
    (re.compile(r"\btelus\b", re.I), "Telus"),
    (re.compile(r"\bkoodo\b", re.I), "Koodo"),
    (re.compile(r"\bbell\b", re.I), "Bell"),
    (re.compile(r"\bchatr\b", re.I), "Chatr"),
    (re.compile(r"\bsasktel\b", re.I), "SaskTel"),
    (re.compile(r"\bvideotron\b", re.I), "Videotron"),
    (re.compile(r"\bfizz\b", re.I), "Fizz"),
    (re.compile(r"\bshaw\b", re.I), "Shaw"),
    (re.compile(r"\beastlink\b", re.I), "Eastlink"),
]
_LOCAL_CALLER_ID_Q_RE = re.compile(
    r"\b(?:calling\s+from|who\s+is\s+this|are\s+you\s+(?:with|from)|is\s+this|this\s+is)\b",
    re.I,
)


def extract_transfer_comment_local(transcripts: list) -> str:
    """Fallback local extractor for customer-stated Mobile, Color, GB, and Carrier."""
    details = {}
    specific_mobile_found = False
    prev_bot_lower = ""
    for entry in transcripts or []:
        if not isinstance(entry, dict):
            continue
        speaker = entry.get("speaker")
        text = (entry.get("text") or "").strip()
        if not text:
            continue
        if speaker == "bot":
            prev_bot_lower = text.lower()
            continue
        if speaker != "user":
            continue

        matched_specific = False
        for pat, label in _LOCAL_MOBILE_PATTERNS:
            if pat.search(text):
                details["Mobile"] = label
                specific_mobile_found = True
                matched_specific = True
                break
        if not matched_specific and not specific_mobile_found:
            for pat, label in _LOCAL_MOBILE_BRAND_FALLBACKS:
                if pat.search(text):
                    details["Mobile"] = label
                    break

        for pat, label in _LOCAL_COLOR_PATTERNS:
            m = pat.search(text)
            if m:
                prefix = text[max(0, m.start() - 12):m.start()].lower()
                if re.search(r"\b(?:not|no|don't want|except)\s+$", prefix):
                    continue
                details["Color"] = label
                break

        bot_asked_storage = any(
            k in prev_bot_lower for k in ("storage", "256", "512", "1 tb", "1tb", "terabyte", "gb", "gig")
        )
        tb_match = re.search(r"\b([12])\s*(?:tb|terabytes?)\b|\b(one|two)\s+terabytes?\b", text, re.I)
        gb_explicit = re.search(
            r"(?<!\$)\b(64|100|128|150|200|256|300|512|1024)\s*(?:gb|gigs?|gigabytes?)\b",
            text,
            re.I,
        )
        gb_words = None
        if bot_asked_storage or any(w in text.lower() for w in ("storage", "memory", "gb", "gig", "tb", "terabyte")):
            if re.search(r"\btwo\s+(?:hundred\s+(?:and\s+)?)?fifty[- ]?six\b", text, re.I):
                gb_words = "256 GB"
            elif re.search(r"\bfive\s+(?:hundred\s+(?:and\s+)?)?twelve\b", text, re.I):
                gb_words = "512 GB"
            elif re.search(r"\bone\s+twenty[- ]?eight\b", text, re.I):
                gb_words = "128 GB"
        if tb_match:
            raw_num = (tb_match.group(1) or tb_match.group(2) or "1").lower()
            details["GB"] = f"{ {'one': '1', 'two': '2'}.get(raw_num, raw_num) } TB"
        elif gb_explicit:
            details["GB"] = f"{gb_explicit.group(1)} GB"
        elif gb_words:
            details["GB"] = gb_words
        elif bot_asked_storage:
            bare_gb = re.search(r"(?<![\d\$-])\b(128|256|512)\b(?![\d-])", text)
            if bare_gb:
                details["GB"] = f"{bare_gb.group(1)} GB"

        bot_asked_carrier = any(
            k in prev_bot_lower for k in ("carrier", "provider", "who are you with", "currently with", "network")
        )
        is_caller_id_question = "?" in text and bool(_LOCAL_CALLER_ID_Q_RE.search(text))
        for pat, label in _LOCAL_CARRIER_PATTERNS:
            if pat.search(text):
                if is_caller_id_question and label == "Rogers" and not bot_asked_carrier:
                    continue
                if (
                    label == "Rogers"
                    and _LOCAL_CALLER_ID_Q_RE.search(text)
                    and not re.search(r"\b(?:i'm|i am|im|currently|already|stay|with)\s+rogers\b", text, re.I)
                    and not bot_asked_carrier
                ):
                    continue
                details["Carrier"] = label
                break

    parts = [f"{k}: {details[k]}" for k in ("Mobile", "Color", "GB", "Carrier") if details.get(k)]
    return " | ".join(parts)


def queue_command(action: str, dispo: str = "NI", closer: str = "Danny", comment: str = None):
    if comment is None and action == "transfer_closer":
        start_idx = GLOBAL_STATE.get("call_transcript_start_idx", 0)
        comment = (GLOBAL_STATE.get("last_transfer_comment") or "").strip() or extract_transfer_comment_local(
            GLOBAL_STATE.get("transcripts", [])[start_idx:]
        )
    clean_comment = (comment or "").strip()
    with GLOBAL_STATE["command_lock"]:
        GLOBAL_STATE["command"] = {
            "id": f"{action}_{int(time.time()*1000)}_{str(uuid.uuid4())[:6]}",
            "action": action,
            "dispo": dispo,
            "closer": closer,
            "comment": clean_comment,
            "timestamp": time.time()
        }
    GUI_EVENT_QUEUE.put({"type": "command_queued", "action": action, "dispo": dispo, "closer": closer, "comment": clean_comment})
    if clean_comment:
        print(f"\n⚡ [Dialer Queue] Dispatched command: {action} (dispo: {dispo}, closer: {closer}) | Comment: {clean_comment}", flush=True)
    else:
        print(f"\n⚡ [Dialer Queue] Dispatched command: {action} (dispo: {dispo}, closer: {closer})", flush=True)

# ---------------------------------------------------------------------------
# HTTP SYNC SERVER (PORT 8765 - VICIDIAL EXTENSION & SIMULATOR)
# ---------------------------------------------------------------------------
class CallSyncHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, format, *args):
        pass  # Suppress internal access logs

    def send_cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Access-Control-Allow-Private-Network', 'true')
        self.send_header('Connection', 'close')

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_cors()
        self.end_headers()

    def do_GET(self):
        path = self.path.split('?')[0].rstrip('/')
        if not path:
            path = '/'

        if path in ['/status', '/health']:
            with GLOBAL_STATE["command_lock"]:
                cmd = GLOBAL_STATE["command"]
            resp = {
                "agent_ready": True,
                "call_active": GLOBAL_STATE["call_active"],
                "call_id": GLOBAL_STATE["call_id"],
                "last_event": GLOBAL_STATE["last_event"],
                "monitor_muted": MONITOR_MUTED,
                "monitor_device": AUDIO_CONFIG.get("mon_name", "Speakers"),
                "command": cmd,
                "transcripts": GLOBAL_STATE["transcripts"][-10:]
            }
            body = json.dumps(resp).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.send_cors()
            self.end_headers()
            self.wfile.write(body)

        elif path == '/extension_command':
            with GLOBAL_STATE["command_lock"]:
                cmd = GLOBAL_STATE["command"] or {"action": "none"}
            body = json.dumps(cmd).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.send_cors()
            self.end_headers()
            self.wfile.write(body)

        elif path == '/toggle_monitor':
            new_muted = toggle_monitor_mute()
            resp = {
                "ok": True,
                "monitor_muted": new_muted,
                "monitor_device": AUDIO_CONFIG.get("mon_name", "Speakers")
            }
            body = json.dumps(resp).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.send_cors()
            self.end_headers()
            self.wfile.write(body)

        elif path in ['/dialer', '/', '/dialer_test.html']:
            base_dir = get_asset_dir()
            cand = os.path.join(base_dir, 'dialer_test.html')
            if os.path.exists(cand):
                with open(cand, 'rb') as f:
                    content = f.read()
            else:
                content = b"<h1>Rogers AI Dialer Online</h1><p>Start call via Vicidial.</p>"
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(content)))
            self.send_cors()
            self.end_headers()
            self.wfile.write(content)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        path = self.path.split('?')[0].rstrip('/')
        length = int(self.headers.get('Content-Length', 0))
        post_bytes = self.rfile.read(length) if length > 0 else b'{}'
        try:
            data = json.loads(post_bytes.decode('utf-8'))
        except Exception:
            data = {}

        if path == '/extension_command_ack':
            with GLOBAL_STATE["command_lock"]:
                ack_id = data.get("id")
                cleared = GLOBAL_STATE["command"]
                if GLOBAL_STATE["command"] and (not ack_id or GLOBAL_STATE["command"].get("id") == ack_id):
                    GLOBAL_STATE["command"] = None
            if cleared:
                print(f"⚡ [Dialer Queue] Command '{cleared.get('action')}' acknowledged & cleared by Vicidial extension!", flush=True)
            body = b'{"ok": true}'
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.send_cors()
            self.end_headers()
            self.wfile.write(body)

        elif path == '/toggle_monitor':
            if "muted" in data:
                new_muted = set_monitor_muted(bool(data["muted"]))
            else:
                new_muted = toggle_monitor_mute()
            resp = {
                "ok": True,
                "monitor_muted": new_muted,
                "monitor_device": AUDIO_CONFIG.get("mon_name", "Speakers")
            }
            body = json.dumps(resp).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.send_cors()
            self.end_headers()
            self.wfile.write(body)

        elif path == '/call_status':
            status = data.get('status', '').lower().strip()
            lead_data = data.get('lead_data') or {}
            source = data.get('source', 'browser')

            if status in ['on_call', 'incall', 'connected']:
                if not GLOBAL_STATE["call_active"]:
                    print(f"\n" + "="*65, flush=True)
                    print(f"🟢 [NEW CALL STARTED] Source: {source}", flush=True)
                    call_id = f"call_{int(time.time())}_{uuid.uuid4().hex[:6]}"
                    reset_call_state()
                    GLOBAL_STATE["call_active"] = True
                    GLOBAL_STATE["call_id"] = call_id
                    GLOBAL_STATE["lead_data"] = lead_data
                    GLOBAL_STATE["call_start_time"] = time.time()
                    GLOBAL_STATE["last_event"] = "on_call"
                    GUI_EVENT_QUEUE.put({"type": "call_started", "call_id": call_id, "lead_data": lead_data})
                    threading.Thread(target=run_active_call_session, args=(call_id, lead_data), daemon=True).start()

            elif status in ['hangup', 'disconnected', 'dead']:
                if GLOBAL_STATE["call_active"]:
                    print(f"\n🔴 [CALL TERMINATED] Reason: Hangup received from {source}", flush=True)
                    GLOBAL_STATE["call_active"] = False
                    GLOBAL_STATE["last_event"] = "hangup"
                    CALL_STOP_EVENT.set()
                    STOP_PLAYBACK_EVENT.set()
                    while not AUDIO_PLAYBACK_QUEUE.empty():
                        try:
                            AUDIO_PLAYBACK_QUEUE.get_nowait()
                        except queue.Empty:
                            break
                    CURRENT_MOUTH_BUFFER[0] = np.zeros(0, dtype=np.float32)
                    CURRENT_MOUTH_BUFFER[1] = 0
                    GUI_EVENT_QUEUE.put({"type": "call_ended"})

            body = b'{"ok": true}'
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.send_cors()
            self.end_headers()
            self.wfile.write(body)

def start_http_sync_server():
    server = http.server.ThreadingHTTPServer(('127.0.0.1', VICIDIAL_PORT), CallSyncHandler)
    server.daemon_threads = True
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    print(f"✓ Vicidial Sync Server listening on http://127.0.0.1:{VICIDIAL_PORT}/dialer", flush=True)
    return server

# ---------------------------------------------------------------------------
# AUDIO PLAYBACK (AI MOUTH -> DIALER CABLE) & MONITOR (OPERATOR SPEAKERS)
# ---------------------------------------------------------------------------
LAST_MOUTH_SAMPLE = [0.0]
SPEAKER_ENERGY = [0.0]

def mouth_stream_callback(outdata, frames, time_info, status):
    """PortAudio master callback for AI Mouth (Hi-Fi Cable Input via WASAPI).
    Consumes float32 chunks from AUDIO_PLAYBACK_QUEUE with 0ms delay.
    Outputs stereo across all active channels to eliminate crackle and WebRTC channel starving."""
    out_needed = frames
    written = 0
    buf, pos = CURRENT_MOUTH_BUFFER

    while written < out_needed:
        avail = len(buf) - pos
        if avail > 0:
            to_copy = min(avail, out_needed - written)
            slice_data = buf[pos:pos + to_copy]
            for ch in range(outdata.shape[1]):
                outdata[written:written + to_copy, ch] = slice_data
            pos += to_copy
            written += to_copy
        else:
            if STOP_PLAYBACK_EVENT.is_set():
                buf = np.zeros(0, dtype=np.float32)
                pos = 0
                outdata[written:, :].fill(0.0)
                LAST_MOUTH_SAMPLE[0] = 0.0
                break
            try:
                next_chunk = AUDIO_PLAYBACK_QUEUE.get_nowait()
                if not isinstance(next_chunk, np.ndarray):
                    next_chunk = np.frombuffer(next_chunk, dtype=np.float32).copy() if next_chunk else np.zeros(0, dtype=np.float32)
                elif next_chunk.dtype != np.float32:
                    next_chunk = next_chunk.astype(np.float32)

                # Gentle 1ms fade-in on cold chunk start to prevent onset click
                fade_in_len = min(48, len(next_chunk))
                if fade_in_len > 0 and written == 0 and LAST_MOUTH_SAMPLE[0] == 0.0:
                    next_chunk[:fade_in_len] *= np.linspace(0.0, 1.0, fade_in_len, dtype=np.float32)

                buf = next_chunk
                pos = 0
                BOT_SPEECH_TIMESTAMP["start"] = time.time()
            except queue.Empty:
                if written > 0:
                    last_s = float(outdata[written - 1, 0])
                    fade_rem = min(32, out_needed - written)
                    if abs(last_s) > 1e-4 and fade_rem > 0:
                        fade_curve = last_s * np.linspace(1.0, 0.0, fade_rem, dtype=np.float32)
                        for ch in range(outdata.shape[1]):
                            outdata[written:written + fade_rem, ch] = fade_curve
                            outdata[written + fade_rem:, ch] = 0.0
                    else:
                        outdata[written:, :].fill(0.0)
                    LAST_MOUTH_SAMPLE[0] = 0.0
                else:
                    outdata[:, :].fill(0.0)
                    LAST_MOUTH_SAMPLE[0] = 0.0
                break

    CURRENT_MOUTH_BUFFER[0] = buf
    CURRENT_MOUTH_BUFFER[1] = pos

    if written > 0:
        vol = float(np.sqrt(np.mean(outdata[:written, 0] ** 2)))
        SPEAKER_ENERGY[0] = max(vol, SPEAKER_ENERGY[0] * 0.85)
        LAST_MOUTH_SAMPLE[0] = float(outdata[written - 1, 0])
        BOT_IS_TALKING.set()
        if not MONITOR_MUTED:
            bot_f32 = outdata[:written, 0]
            MONITOR_BOT_BUF.push(bot_f32, AUDIO_CONFIG.get("mouth_sr", 48000), MONITOR_STREAM_SR)
    elif AUDIO_PLAYBACK_QUEUE.empty() and pos >= len(buf):
        SPEAKER_ENERGY[0] = SPEAKER_ENERGY[0] * 0.70
        BOT_IS_TALKING.clear()

def monitor_stream_callback(outdata, frames, time_info, status):
    """PortAudio master callback for Operator Monitor Speakers.
    Real-time mixer: sums AI + Caller sample-by-sample on physical speaker clock."""
    if MONITOR_MUTED:
        outdata.fill(0)
        return
    sr = MONITOR_STREAM_SR
    mix = np.zeros(frames, dtype=np.float32)
    b = MONITOR_BOT_BUF.pull(frames, sr)
    if b is not None:
        mix += b * 0.90
    c = MONITOR_CALLER_BUF.pull(frames, sr)
    if c is not None:
        mix += c * 0.95
    np.clip(mix, -0.98, 0.98, out=mix)
    for ch in range(outdata.shape[1]):
        outdata[:, ch] = mix

def init_audio_streams():
    """Initializes persistent, non-blocking WASAPI callback streams for Mouth and Monitor."""
    global MONITOR_STREAM_SR
    mouth_idx = AUDIO_CONFIG.get("mouth_idx")
    mon_idx = AUDIO_CONFIG.get("mon_idx")
    mouth_sr = AUDIO_CONFIG.get("mouth_sr", 48000)
    mouth_ch = AUDIO_CONFIG.get("mouth_channels", 2)
    mon_sr = AUDIO_CONFIG.get("mon_sr", 48000)
    mon_ch = AUDIO_CONFIG.get("mon_channels", 2)
    mouth_blocksize = AUDIO_CONFIG.get("mouth_blocksize", 1024)
    MONITOR_STREAM_SR = mon_sr

    # 1. Mouth Stream (Hi-Fi Cable Input via WASAPI)
    if mouth_idx is not None:
        try:
            extra = AUDIO_CONFIG.get("mouth_extra_settings")
            m_stream = sd.OutputStream(
                device=mouth_idx,
                samplerate=mouth_sr,
                channels=mouth_ch,
                dtype='float32',
                blocksize=mouth_blocksize,
                extra_settings=extra,
                callback=mouth_stream_callback
            )
            m_stream.start()
            GLOBAL_STREAMS["mouth"] = m_stream
            mode_desc = "WASAPI Exclusive" if extra is not None else "WASAPI Shared"
            mouth_label = AUDIO_CONFIG.get("mouth_name") or "AI Mouth"
            print(f"✓ AI Mouth stream active ({mouth_label} {mode_desc} @ {mouth_sr}Hz {mouth_ch}ch, bs={mouth_blocksize}, non-blocking callback)", flush=True)
        except Exception as e:
            print(f"⚠️ [Mouth Stream Error]: {e}", flush=True)

    # 2. Monitor Stream (Operator Speakers via WASAPI)
    if mon_idx is not None:
        try:
            mon_stream = sd.OutputStream(
                device=mon_idx,
                samplerate=MONITOR_STREAM_SR,
                channels=mon_ch,
                dtype='float32',
                blocksize=mouth_blocksize,
                callback=monitor_stream_callback
            )
            mon_stream.start()
            GLOBAL_STREAMS["mon"] = mon_stream
            print(f"✓ Operator Monitor stream active ({AUDIO_CONFIG['mon_name']} @ {MONITOR_STREAM_SR}Hz {mon_ch}ch)", flush=True)
        except Exception as e:
            print(f"⚠️ [Monitor Stream Error]: {e}", flush=True)

# ---------------------------------------------------------------------------
# ACTIVE CALL SESSION PIPELINE
# ---------------------------------------------------------------------------
def fetch_campaign_from_laravel(bot_code=None):
    """Fetches system prompt, bot persona, greeting, and all 22 FAQs from Laravel CRM for given or active bot."""
    global ACTIVE_BOT, LAST_LARAVEL_ERROR
    LAST_LARAVEL_ERROR = ""
    code = str(bot_code or ACTIVE_BOT.get("bot_code") or DEFAULT_BOT_ID).strip()
    url = f"{LARAVEL_BASE_URL}/api/bots/{code}"
    try:
        req = Request(url, headers={"Accept": "application/json"})
        with _safe_urlopen(req, timeout=10.0) as res:
            if res.status == 200:
                data = json.loads(res.read().decode('utf-8'))
                script = data.get("script", {})
                bot = data.get("bot", {})
                b_name = bot.get("name", "Sarah")
                c_name = script.get("company_name", "Rogers")
                v_persona = bot.get("voice_persona", "cloned_sarah")
                ACTIVE_BOT["bot_code"] = code
                ACTIVE_BOT["bot_name"] = b_name
                ACTIVE_BOT["company_name"] = c_name
                ACTIVE_BOT["voice_persona"] = v_persona
                ACTIVE_BOT["greeting"] = script.get("greeting", "")
                ACTIVE_BOT["script_bundle"] = data
                print(f"✓ Loaded {len(script.get('faqs', []))} FAQs & Script from Laravel for Bot #{code} ({b_name} - {c_name})", flush=True)
                return script, bot
    except Exception as e:
        LAST_LARAVEL_ERROR = str(e)
        print(f"⚠️ [Laravel API Warning] Could not reach Laravel for Bot #{code} ({e}).", flush=True)
    return {}, {}

def run_active_call_session(call_id: str, lead_data: dict):
    """Runs the asynchronous event loop for a single phone call session."""
    asyncio.run(_async_call_session(call_id, lead_data))

async def _async_call_session(call_id: str, lead_data: dict):
    script_data, bot_data = fetch_campaign_from_laravel(ACTIVE_BOT.get("bot_code"))
    b_name = bot_data.get("name", ACTIVE_BOT.get("bot_name", "Sarah"))
    c_name = script_data.get("company_name", ACTIVE_BOT.get("company_name", "Rogers"))

    greeting_text = script_data.get("greeting") or f"Hi, this is {b_name} calling you from {c_name}. How's it going today?"
    lead_name = f"{lead_data.get('first_name', '')} {lead_data.get('last_name', '')}".strip() or "Valued Customer"
    city = lead_data.get("city", "Calgary")

    print(f"👤 Customer: {lead_name} | City: {city} | Phone: {lead_data.get('phone_number', 'N/A')}", flush=True)

    ws_url = f"{RUNPOD_WS_URL}/{call_id}"
    try:
        async with websockets.connect(ws_url, ping_interval=None, ping_timeout=None, max_size=10*1024*1024) as ws:
            # 1. Initialize session on RunPod GPU
            await ws.send(json.dumps({
                "action": "start_call",
                "lead": {"name": lead_name, "city": city, "campaign": script_data.get("name", f"{c_name} Promotion")},
                "greeting": greeting_text,
                "campaign_data": script_data
            }))

            # 2. Play Turn 1 Greeting immediately in 0ms from RAM cache
            comp_key = c_name.lower()
            cached_audio = GREETING_RAM_CACHE.get(comp_key)
            if cached_audio is None:
                cached_audio = GREETING_RAM_CACHE.get("rogers")

            print(f"🤖 [{b_name} Greeting]: \"{greeting_text}\"", flush=True)
            GLOBAL_STATE["transcripts"].append({"speaker": "bot", "text": greeting_text, "time": time.time()})
            GUI_EVENT_QUEUE.put({"type": "transcript", "speaker": "bot", "text": greeting_text, "bot_name": b_name})

            if cached_audio is not None:
                duration = len(cached_audio) / float(AUDIO_CONFIG.get("mouth_sr", 44100))
                GREETING_END_TIME[0] = time.time() + duration + 0.35
                GREETING_PLAYING_EVENT.set()
                AUDIO_PLAYBACK_QUEUE.put(cached_audio)
                print(f"⚡ [0ms Instant Greeting]: {b_name} spoke immediately upon connect (0.1ms dispatch from RAM, {duration:.1f}s protected)!", flush=True)
            else:
                GREETING_END_TIME[0] = time.time() + 5.5
                GREETING_PLAYING_EVENT.set()
                threading.Thread(target=_play_greeting_audio, args=(greeting_text,), daemon=True).start()

            # 3. Start Background Server Receiver Task
            receiver_task = asyncio.create_task(_server_receiver_loop(ws, call_id))

            # 4. Stream Caller Audio from Ear (CABLE Output) to Server
            await _mic_streaming_loop(ws, call_id)

            receiver_task.cancel()
            try:
                await receiver_task
            except asyncio.CancelledError:
                pass

    except Exception as e:
        if not CALL_STOP_EVENT.is_set():
            print(f"⚠️ [WebSocket Session Error]: {e}", flush=True)
    finally:
        CALL_STOP_EVENT.set()
        STOP_PLAYBACK_EVENT.set()
        while not AUDIO_PLAYBACK_QUEUE.empty():
            try:
                AUDIO_PLAYBACK_QUEUE.get_nowait()
            except queue.Empty:
                break
        CURRENT_MOUTH_BUFFER[0] = np.zeros(0, dtype=np.float32)
        CURRENT_MOUTH_BUFFER[1] = 0
        BOT_IS_TALKING.clear()
        GREETING_PLAYING_EVENT.clear()
        GLOBAL_STATE["call_active"] = False
        GUI_EVENT_QUEUE.put({"type": "call_ended"})
        print(f"🔚 [Call Session Finished] ID: {call_id}\n" + "="*65, flush=True)

def _play_greeting_audio(text: str):
    """Fallback synthesizer for greeting via F5-TTS."""
    try:
        import io
        import soundfile as sf
        clean = text.replace('!', '.').strip()
        req = Request(
            RUNPOD_TTS_URL,
            data=json.dumps({"gen_text": clean, "nfe_step": 6, "speed": 0.72}).encode('utf-8'),
            headers={"Content-Type": "application/json"}
        )
        with urlopen(req, timeout=5.0) as resp:
            if resp.status == 200:
                raw_wav = resp.read()
                with io.BytesIO(raw_wav) as bio:
                    data, sr = sf.read(bio, dtype="float32")
                    if data.ndim > 1:
                        data = data[:, 0]
                    target_sr = AUDIO_CONFIG.get("mouth_sr", 44100)
                    if sr != target_sr:
                        g = math.gcd(target_sr, sr)
                        up = target_sr // g
                        down = sr // g
                        data = resample_poly(data, up, down).astype(np.float32)
                    peak = float(np.max(np.abs(data)))
                    if peak > 0.95:
                        data = data * (0.92 / peak)
                    AUDIO_PLAYBACK_QUEUE.put(data)
    except Exception as e:
        print(f"Greeting TTS note: {e}", flush=True)

async def _server_receiver_loop(ws, call_id: str):
    """Receives STT transcripts, 0ms interjections, and TTS audio chunks from RunPod."""
    last_audio_kind = None
    try:
        async for msg in ws:
            if CALL_STOP_EVENT.is_set():
                break

            # A. Binary Audio Stream (24kHz int16 PCM from RunPod -> resampled to WASAPI mouth_sr float32)
            if isinstance(msg, bytes):
                if not STOP_PLAYBACK_EVENT.is_set():
                    arr_f32 = np.frombuffer(msg, dtype=np.int16).astype(np.float32) / 32768.0
                    target_sr = AUDIO_CONFIG.get("mouth_sr", 44100)
                    if target_sr != 24000:
                        g = math.gcd(target_sr, 24000)
                        up = target_sr // g
                        down = 24000 // g
                        arr_f32 = resample_poly(arr_f32, up, down).astype(np.float32)
                    peak = float(np.max(np.abs(arr_f32)))
                    if peak > 0.95:
                        arr_f32 = arr_f32 * (0.92 / peak)
                    AUDIO_PLAYBACK_QUEUE.put(arr_f32)
                continue

            # B. JSON Control Messages
            try:
                data = json.loads(msg)
            except Exception:
                continue

            mtype = data.get("type")

            if mtype == "stt_result":
                last_audio_kind = None
                txt = data.get("text", "")
                ms = data.get("stt_ms", 0)
                if txt:
                    if is_speaker_echo(txt):
                        print(f"⚠️ [Self-Echo Suppressed]: \"{txt}\"", flush=True)
                        continue
                    if len(txt.strip()) >= 2:
                        CUSTOMER_VERIFIED_SPEECH[0] = True
                    print(f"\n👤 [Customer] ({ms:.0f}ms): \"{txt}\"", flush=True)
                    GLOBAL_STATE["transcripts"].append({"speaker": "user", "text": txt, "time": time.time()})
                    GUI_EVENT_QUEUE.put({"type": "transcript", "speaker": "user", "text": txt, "ms": ms})

                    # Answering Machine / Voicemail Check (AMD)
                    if is_answering_machine(txt):
                        print(f"\n📟 [AMD DETECTED] Voicemail/Carrier recording: \"{txt}\"", flush=True)
                        print("🛑 Automated Hangup & Disposition 'A - Answering Machine' triggered on dialer!", flush=True)
                        queue_command("hangup_and_dispo", dispo="A")
                        STOP_PLAYBACK_EVENT.set()
                        while not AUDIO_PLAYBACK_QUEUE.empty():
                            try:
                                AUDIO_PLAYBACK_QUEUE.get_nowait()
                            except queue.Empty:
                                break
                        CURRENT_MOUTH_BUFFER[0] = np.zeros(0, dtype=np.float32)
                        CURRENT_MOUTH_BUFFER[1] = 0
                        BOT_IS_TALKING.clear()
                        CALL_STOP_EVENT.set()
                        try:
                            await ws.send(json.dumps({"action": "bargein"}))
                        except Exception:
                            pass
                        break

            elif mtype == "audio_start":
                if STOP_PLAYBACK_EVENT.is_set():
                    # Drop late-arriving audio from interrupted turn
                    continue
                kind = data.get("kind", "")
                BOT_SPEECH_TIMESTAMP["start"] = time.time()
                if kind == "interjection":
                    tag = data.get("id")
                    txt = data.get("text")
                    ttft = data.get("ttft_ms", 0)
                    print(f"⚡ [0ms RAM Voice Interjection]: [{tag}] \"{txt}\" (Dispatched in {ttft:.1f}ms)", flush=True)
                    GUI_EVENT_QUEUE.put({"type": "transcript", "speaker": "interjection", "text": f"[{tag}] \"{txt}\"", "ttft": ttft})
                    last_audio_kind = "interjection"
                elif kind == "tts_sentence":
                    txt = data.get("text") or ""
                    ms = data.get("tts_ms", 0)
                    # Insert a brief natural human breathing pause between interjection/sentences
                    if last_audio_kind in ("interjection", "tts_sentence"):
                        gap_sec = 0.14 if last_audio_kind == "interjection" else 0.21
                        t_sr = AUDIO_CONFIG.get("mouth_sr", 44100)
                        AUDIO_PLAYBACK_QUEUE.put(np.zeros(int(t_sr * gap_sec), dtype=np.float32))
                    last_audio_kind = "tts_sentence"
                    print(f"🔊 [F5-TTS Chunk] ({ms:.0f}ms): \"{txt}\"", flush=True)

            elif mtype == "turn_complete":
                last_audio_kind = None
                full = data.get("full_reply", "")
                tag = data.get("action_tag")
                turn_comment = (data.get("comment") or "").strip()
                if turn_comment:
                    GLOBAL_STATE["last_transfer_comment"] = turn_comment
                if full:
                    print(f"🤖 [Sarah Full Turn]: \"{full}\"", flush=True)
                    GLOBAL_STATE["transcripts"].append({"speaker": "bot", "text": full, "time": time.time()})
                    GUI_EVENT_QUEUE.put({"type": "transcript", "speaker": "bot", "text": full})

                if tag == "AMD":
                    print("\n📟 [AMD DETECTED] Carrier Voicemail flagged -> Hangup & Dispo 'A'", flush=True)
                    queue_command("hangup_and_dispo", dispo="A")
                    STOP_PLAYBACK_EVENT.set()
                    while not AUDIO_PLAYBACK_QUEUE.empty():
                        try:
                            AUDIO_PLAYBACK_QUEUE.get_nowait()
                        except queue.Empty:
                            break
                    CURRENT_MOUTH_BUFFER[0] = np.zeros(0, dtype=np.float32)
                    CURRENT_MOUTH_BUFFER[1] = 0
                    BOT_IS_TALKING.clear()
                    CALL_STOP_EVENT.set()
                    break

                elif tag == "TRANSFER":
                    print("\n🎯 >>> [ACTION: TRANSFER] Customer agreed! Waiting for pitch playback to complete before transferring... <<<", flush=True)
                    def _delayed_transfer():
                        # Wait until all audio chunks finish playing physically
                        while not CALL_STOP_EVENT.is_set() and (not AUDIO_PLAYBACK_QUEUE.empty() or BOT_IS_TALKING.is_set()):
                            time.sleep(0.1)
                        if not CALL_STOP_EVENT.is_set():
                            time.sleep(0.8)  # small buffer flush delay so customer hears the end of sentence
                            transfer_comment = turn_comment or GLOBAL_STATE.get("last_transfer_comment") or None
                            print("🎯 >>> [ACTION: TRANSFER] Speech complete! Connecting to senior specialist Danny <<<", flush=True)
                            queue_command("transfer_closer", dispo="XFER", closer="Danny", comment=transfer_comment)
                            time.sleep(0.5)
                            print("🏁 [Call Successfully Transferred & Closed] Session complete.\n" + "="*65, flush=True)
                            CALL_STOP_EVENT.set()
                    threading.Thread(target=_delayed_transfer, daemon=True).start()

                elif tag == "CALLBACK":
                    print("\n📅 >>> [ACTION: CALLBACK] Callback / Referral requested! Waiting for goodbye playback to complete... <<<", flush=True)
                    def _delayed_callback():
                        while not CALL_STOP_EVENT.is_set() and (not AUDIO_PLAYBACK_QUEUE.empty() or BOT_IS_TALKING.is_set()):
                            time.sleep(0.1)
                        if not CALL_STOP_EVENT.is_set():
                            time.sleep(0.8)
                            print("📅 >>> [ACTION: CALLBACK] Speech complete. Ingesting callback to Laravel & setting dispo CALLBK <<<", flush=True)

                            lead_info = GLOBAL_STATE.get("current_lead", {})
                            caller_phone = lead_info.get("phone") or "N/A"
                            cust_name = lead_info.get("name") or "Valued Customer"
                            bot_name = ACTIVE_BOT.get("bot_name", "Sarah")
                            bot_code = ACTIVE_BOT.get("bot_code", DEFAULT_BOT_ID)

                            referred_number = None
                            last_customer_text = ""
                            # Scan transcripts in reverse for numbers
                            for t in reversed(GLOBAL_STATE.get("transcripts", [])):
                                if t.get("speaker") == "customer":
                                    txt = t.get("text", "")
                                    if not last_customer_text:
                                        last_customer_text = txt
                                    # Search for phone number pattern in customer words
                                    m_num = re.search(r'\b(?:\+?1[-.\s]?)?\(?([0-9]{3})\)?[-.\s]?([0-9]{3})[-.\s]?([0-9]{4})\b|\b[0-9]{7,12}\b', txt)
                                    if m_num:
                                        digits_only = re.sub(r'\D', '', m_num.group(0))
                                        if len(digits_only) >= 7:
                                            referred_number = digits_only
                                            break

                            cb_phone = referred_number if referred_number else (caller_phone if caller_phone != "N/A" else "Unknown")
                            is_referral = bool(referred_number)
                            cb_name = f"Friend/Family Referral (from {cust_name})" if is_referral else cust_name
                            cb_notes = f"Referred by {cust_name} (Caller Phone: {caller_phone})" if is_referral else "Customer requested callback: busy / driving"

                            cb_payload = {
                                "phone_number": cb_phone,
                                "customer_name": cb_name,
                                "campaign_name": "Rogers Campaign",
                                "bot_name": bot_name,
                                "bot_code": str(bot_code),
                                "callback_time_slot": "Later",
                                "customer_request": last_customer_text or "Callback requested",
                                "notes": cb_notes
                            }

                            # Ingest Call & Transcripts to Laravel first so call_id links directly
                            try:
                                duration = int(time.time() - GLOBAL_STATE.get("call_start_time", time.time()))
                                raw_transcripts = GLOBAL_STATE.get("transcripts", [])
                                call_payload = {
                                    "bot_code": str(bot_code),
                                    "call_uuid": f"call_{int(time.time())}_{uuid.uuid4().hex[:6]}",
                                    "campaign_id": 1,
                                    "agent_name": bot_name,
                                    "dialer_source": "VICIdial",
                                    "duration_seconds": max(1, duration),
                                    "status": "completed",
                                    "disposition": "CALLBK",
                                    "lead_data": lead_info,
                                    "transcript": [
                                        {
                                            "turn": i + 1,
                                            "speaker": "bot" if t.get("speaker") in ("bot", "interjection") else "user",
                                            "text": t.get("text", ""),
                                            "latency_ms": int(t.get("latency_ms") or t.get("ms") or t.get("ttft") or 0)
                                        }
                                        for i, t in enumerate(raw_transcripts)
                                    ]
                                }
                                call_req = Request(
                                    f"{LARAVEL_BASE_URL}/api/calls/transcript",
                                    data=json.dumps(call_payload).encode('utf-8'),
                                    headers={"Content-Type": "application/json", "Accept": "application/json"}
                                )
                                with _safe_urlopen(call_req, timeout=10.0) as c_resp:
                                    if c_resp.status in (200, 201):
                                        c_data = json.loads(c_resp.read().decode('utf-8'))
                                        cb_payload["call_id"] = c_data.get("call_id")
                                        print(f"📊 [Laravel Sync] Call transcript archived (Call ID: {cb_payload['call_id']})", flush=True)
                            except Exception as _sync_err:
                                pass

                            for cb_url in [f"{LARAVEL_BASE_URL}/callbacks", f"{LARAVEL_BASE_URL}/api/callbacks"]:
                                try:
                                    req = Request(
                                        cb_url,
                                        data=json.dumps(cb_payload).encode('utf-8'),
                                        headers={"Content-Type": "application/json", "Accept": "application/json"}
                                    )
                                    with _safe_urlopen(req, timeout=10.0) as resp:
                                        if resp.status in (200, 201):
                                            print(f"✓ [Callback Ingested] Successfully recorded to {cb_url} for phone: {cb_phone}", flush=True)
                                            break
                                except Exception as _cb_err:
                                    pass

                            queue_command("hangup_and_dispo", dispo="CALLBK")
                            time.sleep(0.5)
                            print("🏁 [Call Disconnected & Callback Scheduled] Session complete.\n" + "="*65, flush=True)
                            CALL_STOP_EVENT.set()

                    threading.Thread(target=_delayed_callback, daemon=True).start()

                elif tag == "HANGUP":
                    print("\n🛑 >>> [ACTION: HANGUP] Objection limit reached. Waiting for goodbye playback to complete... <<<", flush=True)
                    def _delayed_hangup():
                        while not CALL_STOP_EVENT.is_set() and (not AUDIO_PLAYBACK_QUEUE.empty() or BOT_IS_TALKING.is_set()):
                            time.sleep(0.1)
                        if not CALL_STOP_EVENT.is_set():
                            time.sleep(0.8)
                            print("🛑 >>> [ACTION: HANGUP] Speech complete. Terminating call with Not Interested <<<", flush=True)
                            queue_command("hangup_and_dispo", dispo="NI")
                            time.sleep(0.5)
                            print("🏁 [Call Disconnected & Closed] Session complete.\n" + "="*65, flush=True)
                            CALL_STOP_EVENT.set()
                    threading.Thread(target=_delayed_hangup, daemon=True).start()

    except asyncio.CancelledError:
        pass
    except Exception as e:
        if not CALL_STOP_EVENT.is_set():
            print(f"Receiver error: {e}", flush=True)

async def _mic_streaming_loop(ws, call_id: str):
    """Streams caller audio from Ear (CABLE Output). Detects silence and barge-in."""
    loop = asyncio.get_event_loop()
    audio_chunk_q = asyncio.Queue()
    ear_idx = AUDIO_CONFIG.get("ear_idx")
    ear_sr = AUDIO_CONFIG.get("ear_sr", 48000)

    def ear_callback(indata, frames, time_info, status):
        if not CALL_STOP_EVENT.is_set():
            loop.call_soon_threadsafe(audio_chunk_q.put_nowait, indata.copy())

    # Build prioritized candidate devices (WASAPI -> DirectSound -> MME) to prevent WdmSyncIoctl lock errors
    candidates = []
    if ear_idx is not None:
        candidates.append((ear_idx, ear_sr))
    try:
        devices = sd.query_devices()
        for i, d in enumerate(devices):
            if d['max_input_channels'] > 0 and 'cable output' in d['name'].lower() and 'hifi' not in d['name'].lower():
                sr = int(d.get('default_samplerate', 48000))
                if (i, sr) not in candidates:
                    candidates.append((i, sr))
    except Exception:
        pass

    in_stream = None
    actual_sr = ear_sr
    for cand_idx, cand_sr in candidates:
        try:
            chunk_samples = max(256, int(cand_sr * 0.064))  # 64ms chunk
            stream = sd.InputStream(
                samplerate=cand_sr,
                channels=1,
                dtype='float32',
                blocksize=chunk_samples,
                device=cand_idx,
                callback=ear_callback
            )
            stream.start()
            in_stream = stream
            actual_sr = cand_sr
            break
        except Exception:
            continue

    if in_stream is None:
        print("❌ [Ear Stream Error] Could not open any audio input stream for caller audio.", flush=True)
        return

    print(f"✓ AI Ear stream active ({AUDIO_CONFIG.get('ear_name', 'CABLE Output')} @ {actual_sr}Hz)", flush=True)

    try:
        is_speaking = False
        last_speech_time = 0.0
        consecutive_barge_frames = 0
        barge_onset_chunks = []
        pre_speech_ring = collections.deque(maxlen=10)  # ~640ms rolling buffer for soft word onsets
        turn_audio_buffer = []
        last_st_check_time = 0.0
        smart_turn_exec = concurrent.futures.ThreadPoolExecutor(max_workers=1)

        turn1_silence_start = None
        turn1_stt_wait_until = 0.0
        is_first_turn = True
        midcall_silence_start = None
        presence_check_done = False

        while not CALL_STOP_EVENT.is_set():
            try:
                chunk = await asyncio.wait_for(audio_chunk_q.get(), timeout=0.2)
            except asyncio.TimeoutError:
                continue

            # Resample from actual_sr to 16000 for Whisper STT & VAD
            flat = chunk.flatten().astype(np.float32)
            if actual_sr != 16000:
                g = math.gcd(16000, actual_sr)
                up = 16000 // g
                down = actual_sr // g
                chunk_16k = resample_poly(flat, up, down).astype(np.float32)
            else:
                chunk_16k = flat

            rms = float(np.sqrt(np.mean(chunk_16k**2)))

            now = time.time()
            call_duration = now - GLOBAL_STATE.get("call_start_time", 0.0)

            # 0. Turn 1 Greeting Lockout: Barge-in is strictly disabled until greeting completes (Legacy Parity: enable_bargein=False)
            if GREETING_PLAYING_EVENT.is_set():
                if now >= GREETING_END_TIME[0]:
                    GREETING_PLAYING_EVENT.clear()
                    print("\n👂 [Sarah Greeting Completed] Mic open — listening for customer on second phone...", flush=True)
                    turn1_silence_start = time.time()
                else:
                    # Ignore all audio frames during the initial greeting to prevent self-interruption
                    continue

            # Dynamic echo threshold: when Sarah is speaking, threshold scales up to reject phone sidetone
            if BOT_IS_TALKING.is_set():
                dyn_threshold = max(0.065, SPEAKER_ENERGY[0] * 0.40 + 0.025)
                midcall_silence_start = None
                is_speaking = False
                turn_audio_buffer.clear()
                last_st_check_time = 0.0
                last_speech_time = now
            else:
                dyn_threshold = VAD_ENERGY_THRESHOLD
                if barge_onset_chunks:
                    for b_chunk in barge_onset_chunks:
                        pre_speech_ring.append(b_chunk)
                    barge_onset_chunks.clear()
                    consecutive_barge_frames = 0

            # Mirror caller audio to operator monitor buffer only when unmuted and caller is actually speaking
            if not MONITOR_MUTED and rms > VAD_ENERGY_THRESHOLD:
                MONITOR_CALLER_BUF.push(flat, actual_sr, MONITOR_STREAM_SR)

            # 1. When bot is speaking in subsequent turns (Turn 2+): monitor continuously for customer barge-in
            if BOT_IS_TALKING.is_set():
                if rms > dyn_threshold:
                    consecutive_barge_frames += 1
                    barge_onset_chunks.append(chunk_16k)
                    if len(barge_onset_chunks) > 8:
                        barge_onset_chunks.pop(0)
                    bot_speaking_duration = now - BOT_SPEECH_TIMESTAMP.get("start", 0)

                    # Yield quickly (after 0.25s + 3 frames ~190ms) keeping frames 1..3 so opening words aren't clipped
                    if bot_speaking_duration > 0.25 and consecutive_barge_frames >= 3:
                        print("\n⚡ [Barge-in Detected] Customer interrupted Sarah! Cutting bot audio...", flush=True)
                        STOP_PLAYBACK_EVENT.set()
                        while not AUDIO_PLAYBACK_QUEUE.empty():
                            try:
                                AUDIO_PLAYBACK_QUEUE.get_nowait()
                            except queue.Empty:
                                break
                        CURRENT_MOUTH_BUFFER[0] = np.zeros(0, dtype=np.float32)
                        CURRENT_MOUTH_BUFFER[1] = 0
                        BOT_IS_TALKING.clear()
                        MONITOR_BOT_BUF.reset()
                        await ws.send(json.dumps({"action": "bargein"}))
                        is_speaking = True
                        turn_audio_buffer.clear()
                        last_st_check_time = 0.0
                        for b_chunk in barge_onset_chunks:
                            turn_audio_buffer.append(b_chunk)
                            await ws.send(b_chunk.tobytes())
                        barge_onset_chunks.clear()
                        turn1_silence_start = None
                        midcall_silence_start = None
                        presence_check_done = False
                        last_speech_time = time.time()
                else:
                    consecutive_barge_frames = max(0, consecutive_barge_frames - 1)
                    if consecutive_barge_frames == 0:
                        barge_onset_chunks.clear()
                continue

            # 2. Silence / Dead Air Watchdog (Active when bot is not speaking and customer is not speaking)
            if not BOT_IS_TALKING.is_set() and not is_speaking:
                # A. Turn 1 Dead Air: No verified customer speech within 8.0s after greeting completed (pause while awaiting Turn-1 STT)
                if not CUSTOMER_VERIFIED_SPEECH[0]:
                    if turn1_silence_start is not None and (now - turn1_silence_start) >= 8.0 and now >= turn1_stt_wait_until:
                        print("\n🔇 [Dead Air Detected] No customer voice detected within 8.0s at start of call!", flush=True)
                        print("🛑 Automated Hangup & Disposition 'DAIR - Dead Air' dispatched to dialer!", flush=True)
                        queue_command("hangup_and_dispo", dispo="DAIR")
                        STOP_PLAYBACK_EVENT.set()
                        CALL_STOP_EVENT.set()
                        break
                # B. Mid-Call Inactivity: Customer stopped responding after conversation was genuinely started
                else:
                    if midcall_silence_start is None:
                        midcall_silence_start = now
                    elif not presence_check_done and (now - midcall_silence_start) >= 6.5:
                        presence_check_done = True
                        midcall_silence_start = now  # Reset timer for the 6.0s confirmation window
                        print("\n❓ [Customer Inactive] Asking: 'Hey, are you still there?'", flush=True)
                        if PRESENCE_CHECK_RAM_CACHE[0] is not None and not STOP_PLAYBACK_EVENT.is_set():
                            BOT_IS_TALKING.set()
                            BOT_SPEECH_TIMESTAMP["start"] = now
                            AUDIO_PLAYBACK_QUEUE.put(PRESENCE_CHECK_RAM_CACHE[0].copy())
                    elif presence_check_done and (now - midcall_silence_start) >= 6.0:
                        print("\n🔇 [Dead Air Confirmed] Customer stopped responding after presence check!", flush=True)
                        print("🛑 Automated Hangup & Disposition 'DAIR - Dead Air' dispatched to dialer!", flush=True)
                        queue_command("hangup_and_dispo", dispo="DAIR")
                        STOP_PLAYBACK_EVENT.set()
                        CALL_STOP_EVENT.set()
                        break

            # 3. When bot is NOT speaking: Full natural conversation listening
            if rms > VAD_ENERGY_THRESHOLD:
                if CUSTOMER_VERIFIED_SPEECH[0]:
                    midcall_silence_start = None
                    presence_check_done = False
                if not is_speaking:
                    is_speaking = True
                    turn_audio_buffer.clear()
                    last_st_check_time = 0.0
                    print(f"\r🎙️ [Customer Speaking...] (RMS: {rms:.3f})   ", end="", flush=True)
                    # Flush pre-speech buffer so initial syllables ('H-', 'Y-') are never clipped
                    for p_chunk in pre_speech_ring:
                        await ws.send(p_chunk.tobytes())
                        turn_audio_buffer.append(p_chunk)
                    pre_speech_ring.clear()
                last_speech_time = time.time()
                last_st_check_time = 0.0
                turn_audio_buffer.append(chunk_16k)
                await ws.send(chunk_16k.tobytes())
            else:
                if not is_speaking:
                    pre_speech_ring.append(chunk_16k)
                else:
                    await ws.send(chunk_16k.tobytes())
                    turn_audio_buffer.append(chunk_16k)
                    now_check = time.time()
                    silence_elapsed = now_check - last_speech_time

                    # --- Smart Turn v3 Dynamic Turn Evaluation ---
                    if SMART_TURN_DETECTOR is not None:
                        # Turn 1 greeting reply uses 650ms; subsequent Q&A turns wait 720ms + re-check every 250ms
                        current_min_silence = 0.65 if is_first_turn else SMART_TURN_MIN_SILENCE
                        if silence_elapsed >= current_min_silence and (now_check - last_st_check_time) >= SMART_TURN_CHECK_INTERVAL and len(turn_audio_buffer) >= 4:
                            last_st_check_time = now_check
                            cat_audio = np.concatenate(turn_audio_buffer).astype(np.float32)
                            is_complete, prob, lat_ms = await loop.run_in_executor(
                                smart_turn_exec, SMART_TURN_DETECTOR.predict, cat_audio
                            )
                            if is_complete:
                                if is_first_turn:
                                    turn1_stt_wait_until = time.time() + 3.0
                                is_speaking = False
                                is_first_turn = False
                                turn_audio_buffer.clear()
                                last_st_check_time = 0.0
                                print(f"\n⚡ [Smart Turn: Complete ({prob:.2f})] Finalizing in {silence_elapsed*1000:.0f}ms (inf: {lat_ms:.0f}ms)...", flush=True)
                                STOP_PLAYBACK_EVENT.clear()
                                await ws.send(json.dumps({"action": "finalize"}))
                                continue
                            else:
                                print(f"\r⏳ [Smart Turn: Customer Paused ({prob:.2f})] Holding mic open...   ", end="", flush=True)

                        # Maximum pause window: If caller paused and stayed silent beyond patient grace period
                        if silence_elapsed > SMART_TURN_MAX_SILENCE and len(turn_audio_buffer) >= 4:
                            if is_first_turn:
                                turn1_stt_wait_until = time.time() + 3.0
                            is_speaking = False
                            is_first_turn = False
                            turn_audio_buffer.clear()
                            last_st_check_time = 0.0
                            print(f"\n⚡ [Smart Turn: Max Pause ({silence_elapsed:.2f}s)] Processing turn with AI...", flush=True)
                            STOP_PLAYBACK_EVENT.clear()
                            await ws.send(json.dumps({"action": "finalize"}))
                    else:
                        # Fallback standard VAD timeout if Smart Turn is unavailable
                        if silence_elapsed > VAD_SILENCE_TIMEOUT and len(turn_audio_buffer) >= 4:
                            if is_first_turn:
                                turn1_stt_wait_until = time.time() + 3.0
                            is_speaking = False
                            is_first_turn = False
                            turn_audio_buffer.clear()
                            print(f"\n⚡ [Customer Finished Speaking] Processing turn with AI...", flush=True)
                            STOP_PLAYBACK_EVENT.clear()
                            await ws.send(json.dumps({"action": "finalize"}))

    except Exception as e:
        if not CALL_STOP_EVENT.is_set():
            print(f"Ear streaming error: {e}", flush=True)
    finally:
        try:
            smart_turn_exec.shutdown(wait=False)
        except Exception:
            pass
        try:
            in_stream.stop()
            in_stream.close()
        except Exception:
            pass

# ---------------------------------------------------------------------------
# TERMINAL HOTKEY LISTENER ([M] TO TOGGLE MUTE)
# ---------------------------------------------------------------------------
def terminal_hotkey_listener():
    """Listens for keyboard presses in terminal (e.g. 'm' to toggle mute, 't' to transfer, 'h' to hangup)."""
    if not HAS_MSVCRT:
        return
    while True:
        try:
            if msvcrt.kbhit():
                ch = msvcrt.getch()
                if ch in [b'm', b'M']:
                    toggle_monitor_mute()
                elif ch in [b't', b'T']:
                    queue_command("transfer_closer", dispo="XFER", closer="Danny")
                elif ch in [b'h', b'H']:
                    queue_command("hangup_and_dispo", dispo="NI")
            time.sleep(0.08)
        except Exception:
            time.sleep(0.5)

# ---------------------------------------------------------------------------
# TKINTER DESKTOP UI DASHBOARD
# ---------------------------------------------------------------------------
def run_desktop_gui(initial_bot_code=None):
    import tkinter as tk
    from tkinter import scrolledtext

    root = tk.Tk()
    root.title(f"Voice AI Sales Agent — Vicidial Bridge (#{ACTIVE_BOT.get('bot_code', DEFAULT_BOT_ID)})")
    root.geometry("840x670")
    root.minsize(720, 560)
    root.configure(bg="#0f172a")

    # =========================================================================
    # SCREEN 1: LOGIN / BOT ACTIVATION FRAME
    # =========================================================================
    f_login = tk.Frame(root, bg="#0f172a")

    # Header Card
    l_hdr = tk.Frame(f_login, bg="#0f172a")
    l_hdr.pack(pady=(22, 4))
    tk.Label(l_hdr, text=f"Dynamic Solutions SMS ({AGENT_VERSION})", font=("Helvetica", 16, "bold"), fg="#ffffff", bg="#0f172a").pack()
    tk.Label(l_hdr, text="Voice AI Sales Management System", font=("Helvetica", 10, "bold"), fg="#38bdf8", bg="#0f172a").pack(pady=(2, 0))
    tk.Label(f_login, text="Select Bot Persona or Enter 6-Digit Bot Activation ID from Control Room", font=("Helvetica", 9), fg="#94a3b8", bg="#0f172a").pack(pady=(4, 10))

    # Quick Select Persona Frame
    q_frame = tk.LabelFrame(f_login, text=" Quick-Select Active Persona ", font=("Helvetica", 9, "bold"), fg="#64748b", bg="#0f172a", bd=1)
    q_frame.pack(padx=28, pady=(0, 10), fill="x")

    status_var = tk.StringVar(value="Click a persona or enter any 6-digit ID below")
    entry_var = tk.StringVar(value=initial_bot_code or ACTIVE_BOT.get("bot_code", DEFAULT_BOT_ID))
    card_widgets = []

    presets = [
        ("720491", "Sarah (Rogers & Fido)", "Rogers & Fido Promotion"),
        ("842915", "Hina (Rogers & Fido)", "Rogers & Fido Promotion"),
        ("720492", "Sarah (Bell & Virgin)", "Bell & Virgin Promotion"),
        ("842916", "Hina (Bell & Virgin)", "Bell & Virgin Promotion"),
        ("720493", "Sarah (Telus & Koodo)", "Telus & Koodo Promotion"),
        ("842917", "Hina (Telus & Koodo)", "Telus & Koodo Promotion"),
    ]

    def set_bot(code, name, voice_desc):
        entry_var.set(code)
        status_var.set(f"Selected: {name} ({voice_desc})")
        status_lbl.config(fg="#38bdf8")
        for c_code, c_border, c_labels in card_widgets:
            if c_code == code:
                c_border.config(bg="#38bdf8")
                for lbl in c_labels:
                    lbl.config(bg="#0f2b48")
            else:
                c_border.config(bg="#334155")
                for lbl in c_labels:
                    lbl.config(bg="#1e293b")
        entry.focus()
        entry.select_range(0, tk.END)

    grid_frame = tk.Frame(q_frame, bg="#0f172a")
    grid_frame.pack(padx=8, pady=8, fill="x")

    for i, (code, name, voice_desc) in enumerate(presets):
        row = i // 2
        col = i % 2
        is_active = (code == entry_var.get().strip())
        border_color = "#38bdf8" if is_active else "#334155"
        bg_color = "#0f2b48" if is_active else "#1e293b"

        card_border = tk.Frame(grid_frame, bg=border_color, bd=1, cursor="hand2")
        card_border.grid(row=row, column=col, padx=5, pady=4, sticky="nsew")
        grid_frame.grid_columnconfigure(col, weight=1)

        card_inner = tk.Frame(card_border, bg=bg_color, cursor="hand2")
        card_inner.pack(fill="both", expand=True, padx=1, pady=1)

        lbl_title = tk.Label(card_inner, text=f"#{code} — {name}", font=("Helvetica", 9, "bold"), fg="#ffffff", bg=bg_color, cursor="hand2")
        lbl_title.pack(fill="x", padx=8, pady=(4, 1))

        lbl_sub = tk.Label(card_inner, text=f"({voice_desc})", font=("Helvetica", 8), fg="#38bdf8", bg=bg_color, cursor="hand2")
        lbl_sub.pack(fill="x", padx=8, pady=(0, 4))

        card_widgets.append((code, card_border, [lbl_title, lbl_sub, card_inner]))

        def make_handler(c=code, n=name, v=voice_desc, cb=card_border, ci=card_inner, lt=lbl_title, ls=lbl_sub):
            def _enter(e):
                if entry_var.get().strip() != c:
                    cb.config(bg="#475569")
                    ci.config(bg="#334155")
                    lt.config(bg="#334155")
                    ls.config(bg="#334155")
            def _leave(e):
                if entry_var.get().strip() != c:
                    cb.config(bg="#334155")
                    ci.config(bg="#1e293b")
                    lt.config(bg="#1e293b")
                    ls.config(bg="#1e293b")
            def _click(e):
                set_bot(c, n, v)
            for w in [cb, ci, lt, ls]:
                w.bind("<Enter>", _enter)
                w.bind("<Leave>", _leave)
                w.bind("<Button-1>", _click)
        make_handler()

    # 6-Digit ID Box
    tk.Label(f_login, text="🔑 6-DIGIT ACTIVATION ID:", font=("Helvetica", 10, "bold"), fg="#e2e8f0", bg="#0f172a").pack(pady=(4, 2))

    entry_frame = tk.Frame(f_login, bg="#3b82f6", bd=1)
    entry_frame.pack(pady=4)

    entry = tk.Entry(
        entry_frame,
        textvariable=entry_var,
        font=("Courier", 20, "bold"),
        justify="center",
        bg="#020617",
        fg="#38bdf8",
        insertbackground="#38bdf8",
        bd=0,
        relief="flat",
        highlightthickness=0
    )
    entry.pack(padx=2, pady=2, ipady=4, ipadx=14)
    entry.focus()
    entry.select_range(0, tk.END)

    status_lbl = tk.Label(f_login, textvariable=status_var, font=("Helvetica", 9), fg="#38bdf8", bg="#0f172a")
    status_lbl.pack(pady=(4, 10))

    # Activate Button
    btn_frame = tk.Frame(f_login, bg="#1d4ed8", bd=1, cursor="hand2")
    btn_frame.pack(pady=(0, 14))

    submit_btn = tk.Label(
        btn_frame,
        text="🚀  ACTIVATE & START BOT",
        font=("Helvetica", 11, "bold"),
        bg="#2563eb",
        fg="#ffffff",
        cursor="hand2",
        padx=28,
        pady=9,
        relief="flat"
    )
    submit_btn.pack(fill="both", expand=True)

    def on_btn_enter(e):
        submit_btn.config(bg="#1d4ed8")
        btn_frame.config(bg="#3b82f6")
    def on_btn_leave(e):
        submit_btn.config(bg="#2563eb")
        btn_frame.config(bg="#1d4ed8")
    def on_btn_click(e):
        submit_btn.config(bg="#1e40af")
        activate_bot()

    for w in [btn_frame, submit_btn]:
        w.bind("<Enter>", on_btn_enter)
        w.bind("<Leave>", on_btn_leave)
        w.bind("<Button-1>", on_btn_click)

    # Audio Tunnel info on Login screen as well
    tun_login_card = tk.LabelFrame(f_login, text=" 🎙️ Verified Audio Cables ", font=("Helvetica", 8), fg="#64748b", bg="#0f172a", bd=1)
    tun_login_card.pack(padx=28, pady=(0, 10), fill="x")
    tk.Label(
        tun_login_card,
        text=f"AI Ear: {AUDIO_CONFIG.get('ear_name', 'CABLE Output')}  |  AI Mouth: {AUDIO_CONFIG.get('mouth_name', 'Hi-Fi Cable Input')}",
        font=("Helvetica", 8),
        fg="#38bdf8",
        bg="#0f172a"
    ).pack(padx=8, pady=4)

    # =========================================================================
    # SCREEN 2: ACTIVE CALL DASHBOARD FRAME
    # =========================================================================
    f_active = tk.Frame(root, bg="#0f172a")

    # Header Card
    hdr_frame = tk.Frame(f_active, bg="#0f172a")
    hdr_frame.pack(fill="x", padx=20, pady=(12, 4))

    hdr_left = tk.Frame(hdr_frame, bg="#0f172a")
    hdr_left.pack(side="left", fill="x", expand=True)

    active_title_lbl = tk.Label(hdr_left, text="🤖 Sarah Voice AI Sales Closer", font=("Helvetica", 14, "bold"), fg="#ffffff", bg="#0f172a")
    active_title_lbl.pack(anchor="w")

    active_sub_lbl = tk.Label(hdr_left, text="VICIdial Virtual Cable Audio Tunnels • Rogers Promotion", font=("Helvetica", 9), fg="#94a3b8", bg="#0f172a")
    active_sub_lbl.pack(anchor="w")

    def logout_bot():
        f_active.pack_forget()
        f_login.pack(fill="both", expand=True)
        status_var.set(f"Disconnected Bot #{ACTIVE_BOT.get('bot_code')}. Select a persona or enter Bot ID:")
        status_lbl.config(fg="#38bdf8")
        entry.focus()
        entry.select_range(0, tk.END)

    btn_logout = tk.Button(
        hdr_frame,
        text="🔁 Switch Bot",
        font=("Helvetica", 9, "bold"),
        bg="#1e293b",
        fg="#38bdf8",
        activebackground="#334155",
        activeforeground="#ffffff",
        relief="flat",
        cursor="hand2",
        bd=1,
        padx=12,
        pady=5,
        command=logout_bot
    )
    btn_logout.pack(side="right", padx=(10, 0))

    # Status Banner Card
    status_card = tk.Frame(f_active, bg="#1e293b", bd=1, relief="solid")
    status_card.pack(fill="x", padx=20, pady=6)

    status_badge = tk.Label(
        status_card,
        text="🟢 ONLINE — WAITING FOR CALL",
        font=("Helvetica", 11, "bold"),
        fg="#34d399",
        bg="#064e3b",
        padx=16,
        pady=7
    )
    status_badge.pack(side="left", padx=12, pady=10)

    lead_lbl = tk.Label(
        status_card,
        text=f"👤 Ready: Dial via Vicidial web phone or http://127.0.0.1:{VICIDIAL_PORT}/dialer",
        font=("Helvetica", 9),
        fg="#e2e8f0",
        bg="#1e293b"
    )
    lead_lbl.pack(side="left", padx=10, pady=10)

    # Audio Tunnels & Monitor Card
    tun_card = tk.LabelFrame(f_active, text=" 🎙️ Audio Tunnels & Live Operator Monitor ", font=("Helvetica", 9, "bold"), fg="#94a3b8", bg="#0f172a", bd=1)
    tun_card.pack(fill="x", padx=20, pady=6)

    routing_text = f"🎙️ AI Ear: {AUDIO_CONFIG['ear_name']} (from Dialer)  |  🔊 AI Mouth: {AUDIO_CONFIG['mouth_name']} (to Dialer Mic)"
    tk.Label(tun_card, text=routing_text, font=("Helvetica", 8, "bold"), fg="#38bdf8", bg="#0f172a").pack(anchor="w", padx=12, pady=(4, 4))

    # Live Call Audio Mute/Unmute Button
    mon_btn = tk.Button(
        tun_card,
        text="🔇 LIVE CALL AUDIO: MUTED (Click to Listen to Caller + AI)",
        font=("Helvetica", 9, "bold"),
        bg="#1e293b",
        fg="#fbbf24",
        activebackground="#334155",
        activeforeground="#ffffff",
        relief="flat",
        cursor="hand2",
        bd=1,
        padx=12,
        pady=6,
        command=toggle_monitor_mute
    )
    mon_btn.pack(fill="x", padx=10, pady=(2, 8))

    def update_monitor_button_ui(muted: bool):
        if muted:
            mon_btn.config(
                text="🔇 LIVE CALL AUDIO: MUTED (Click to Listen to Caller + AI)",
                bg="#1e293b",
                fg="#fbbf24"
            )
        else:
            mon_btn.config(
                text=f"🔊 LIVE CALL AUDIO: ON — Hearing Caller + AI ({AUDIO_CONFIG['mon_name']})",
                bg="#059669",
                fg="#ffffff"
            )

    # Live Conversation Transcript Box
    trans_card = tk.LabelFrame(f_active, text=" 💬 Live Conversation Transcript (Real-Time) ", font=("Helvetica", 9, "bold"), fg="#94a3b8", bg="#0f172a", bd=1)
    trans_card.pack(fill="both", expand=True, padx=20, pady=6)

    txt_box = scrolledtext.ScrolledText(
        trans_card,
        bg="#020617",
        fg="#f8fafc",
        font=("Segoe UI", 10),
        insertbackground="#38bdf8",
        relief="flat",
        bd=0,
        padx=10,
        pady=8
    )
    txt_box.pack(fill="both", expand=True, padx=6, pady=6)

    txt_box.tag_config("bot", foreground="#38bdf8", font=("Segoe UI", 10, "bold"))
    txt_box.tag_config("user", foreground="#34d399", font=("Segoe UI", 10, "bold"))
    txt_box.tag_config("interjection", foreground="#f59e0b", font=("Segoe UI", 9, "italic"))
    txt_box.tag_config("sys", foreground="#94a3b8", font=("Segoe UI", 9))

    # Dialer Actions Control Row
    btn_row = tk.Frame(f_active, bg="#0f172a")
    btn_row.pack(fill="x", padx=20, pady=(4, 12))

    btn_xfer = tk.Button(
        btn_row,
        text="🎯 TRANSFER TO DANNY (XFER)",
        font=("Helvetica", 10, "bold"),
        bg="#2563eb",
        fg="#ffffff",
        activebackground="#1d4ed8",
        cursor="hand2",
        relief="flat",
        pady=8,
        command=lambda: queue_command("transfer_closer", dispo="XFER", closer="Danny")
    )
    btn_xfer.pack(side="left", expand=True, fill="x", padx=(0, 6))

    btn_hup = tk.Button(
        btn_row,
        text="🛑 HANGUP & DISPO (NI)",
        font=("Helvetica", 10, "bold"),
        bg="#dc2626",
        fg="#ffffff",
        activebackground="#b91c1c",
        cursor="hand2",
        relief="flat",
        pady=8,
        command=lambda: queue_command("hangup_and_dispo", dispo="NI")
    )
    btn_hup.pack(side="right", expand=True, fill="x", padx=(6, 0))

    # Activation Logic
    def activate_bot():
        code = entry_var.get().strip()
        if not code:
            status_var.set("❌ Please enter or select a 6-digit Bot Activation ID.")
            status_lbl.config(fg="#f87171")
            return
        status_var.set(f"Connecting to Laravel ({LARAVEL_BASE_URL}/api/bots/{code})...")
        status_lbl.config(fg="#38bdf8")
        root.update_idletasks()

        script, bot = fetch_campaign_from_laravel(code)
        if not script or not bot:
            err_detail = f" ({LAST_LARAVEL_ERROR[:70]})" if LAST_LARAVEL_ERROR else ""
            status_var.set(f"❌ Login Blocked: Bot #{code} error{err_detail}")
            status_lbl.config(fg="#f87171")
            return

        b_name = bot.get("name", "Sarah")
        c_name = script.get("company_name", "Rogers")
        save_cached_bot_id(code)

        # Update Active Dashboard
        active_title_lbl.config(text=f"🤖 {b_name} Voice AI Sales Closer")
        active_sub_lbl.config(text=f"VICIdial Virtual Cable Audio Tunnels • {c_name} Promotion • Bot #{code}")
        root.title(f"{b_name} Voice AI Closer — Vicidial Bridge (#{code})")

        txt_box.insert(tk.END, f"\n🤖 [{b_name} #{code} Activated] {c_name} Promotion | {len(script.get('faqs', []))} FAQs loaded.\n", "sys")
        txt_box.insert(tk.END, f"Ready for calls via VICIdial web phone or http://127.0.0.1:{VICIDIAL_PORT}/dialer\n", "sys")
        txt_box.see(tk.END)

        # Transition Screen
        f_login.pack_forget()
        f_active.pack(fill="both", expand=True)

    # Keyboard & Window Bindings
    f_login.bind("<Return>", lambda e: activate_bot())
    root.bind("<Return>", lambda e: activate_bot() if f_login.winfo_ismapped() else None)
    root.bind("<m>", lambda e: toggle_monitor_mute() if f_active.winfo_ismapped() else None)
    root.bind("<M>", lambda e: toggle_monitor_mute() if f_active.winfo_ismapped() else None)
    root.bind("<t>", lambda e: queue_command("transfer_closer", dispo="XFER", closer="Danny") if f_active.winfo_ismapped() else None)
    root.bind("<T>", lambda e: queue_command("transfer_closer", dispo="XFER", closer="Danny") if f_active.winfo_ismapped() else None)
    root.bind("<h>", lambda e: queue_command("hangup_and_dispo", dispo="NI") if f_active.winfo_ismapped() else None)
    root.bind("<H>", lambda e: queue_command("hangup_and_dispo", dispo="NI") if f_active.winfo_ismapped() else None)

    # Start with Login Screen visible
    f_login.pack(fill="both", expand=True)

    # GUI Event Loop Poll
    def poll_gui_queue():
        if GLOBAL_STATE["call_active"]:
            elapsed = int(time.time() - GLOBAL_STATE["call_start_time"])
            mins, secs = divmod(elapsed, 60)
            status_badge.config(
                text=f"📞 ON CALL [{mins:02d}:{secs:02d}]",
                bg="#78350f",
                fg="#fde68a"
            )

        while not GUI_EVENT_QUEUE.empty():
            try:
                ev = GUI_EVENT_QUEUE.get_nowait()
            except queue.Empty:
                break

            etype = ev.get("type")
            if etype == "call_started":
                lead = ev.get("lead_data", {})
                lname = f"{lead.get('first_name', '')} {lead.get('last_name', '')}".strip() or "Valued Customer"
                lcity = lead.get("city", "Calgary")
                lead_lbl.config(text=f"👤 Caller: {lname} | City: {lcity}")
                txt_box.insert(tk.END, f"\n--- 🟢 CALL CONNECTED: {lname} ({lcity}) ---\n", "sys")
                txt_box.see(tk.END)

            elif etype == "call_ended":
                status_badge.config(text="🟢 ONLINE — WAITING FOR CALL", bg="#064e3b", fg="#34d399")
                lead_lbl.config(text="👤 Ready: Waiting for next inbound/outbound call...")
                txt_box.insert(tk.END, "\n--- 🔴 CALL TERMINATED ---\n", "sys")
                txt_box.see(tk.END)

            elif etype == "monitor_muted":
                update_monitor_button_ui(ev.get("muted", True))

            elif etype == "transcript":
                spk = ev.get("speaker")
                text = ev.get("text", "")
                if spk == "bot":
                    bname = ev.get("bot_name", ACTIVE_BOT.get("bot_name", "Sarah"))
                    txt_box.insert(tk.END, f"🤖 {bname}: ", "bot")
                    txt_box.insert(tk.END, f"{text}\n")
                elif spk == "user":
                    ms = ev.get("ms", 0)
                    txt_box.insert(tk.END, f"👤 Customer ({ms:.0f}ms): ", "user")
                    txt_box.insert(tk.END, f"{text}\n")
                elif spk == "interjection":
                    ttft = ev.get("ttft", 0)
                    txt_box.insert(tk.END, f"⚡ 0ms Interjection: {text} ({ttft:.1f}ms)\n", "interjection")
                txt_box.see(tk.END)

            elif etype == "command_queued":
                action = ev.get("action")
                dispo = ev.get("dispo")
                txt_box.insert(tk.END, f"🎯 [Dialer Action]: {action} (dispo: {dispo})\n", "sys")
                txt_box.see(tk.END)

        root.after(80, poll_gui_queue)

    root.after(80, poll_gui_queue)

    try:
        root.mainloop()
    except KeyboardInterrupt:
        pass

# ---------------------------------------------------------------------------
# MAIN ENTRYPOINT
# ---------------------------------------------------------------------------
def main():
    import argparse
    parser = argparse.ArgumentParser(description="Sarah Voice AI Closer - Vicidial Bridge")
    parser.add_argument("--bot", type=str, default=None, help="Bot Activation ID from Laravel CRM (default: cached or 842915)")
    parser.add_argument("--ear", type=str, default=None, help="Input device for caller audio (default: CABLE Output)")
    parser.add_argument("--mouth", type=str, default=None, help="Output device for bot audio (default: CABLE Input)")
    parser.add_argument("--monitor", type=str, default=None, help="Output device for operator listen-in (default: Speakers)")
    parser.add_argument("--listen", action="store_true", help="Start with live monitor unmuted")
    parser.add_argument("--cli", "--no-gui", action="store_true", help="Run purely in terminal without Tkinter GUI")
    args = parser.parse_args()

    # 0. Automatically open SSH GPU Tunnel if configured (zero-config for client PCs)
    ensure_ssh_tunnel()

    # Pre-select Bot ID
    chosen_bot = args.bot or load_cached_bot_id()
    ACTIVE_BOT["bot_code"] = chosen_bot
    if args.cli:
        fetch_campaign_from_laravel(chosen_bot)

    # 1. Resolve Audio Cables (Tunnels) via WASAPI
    ear_idx, mouth_idx, mon_idx = resolve_audio_tunnels(
        ear_arg=args.ear,
        mouth_arg=args.mouth,
        mon_arg=args.monitor
    )

    # Preload Turn 1 greetings into RAM at native stream sample rate (48000Hz float32)
    preload_greetings(target_sr=AUDIO_CONFIG.get("mouth_sr", 48000))

    if args.listen:
        set_monitor_muted(False)

    b_name = ACTIVE_BOT.get("bot_name", "Sarah")
    c_name = ACTIVE_BOT.get("company_name", "Rogers")

    print("="*65, flush=True)
    print(f"🚀 {b_name.upper()} 3-TIER VOICE AI SALES AGENT ({c_name.upper()})", flush=True)
    print("=================================================================", flush=True)
    print("🎧 DEDICATED VICIDIAL AUDIO TUNNELS:", flush=True)
    print(f"   🎙️ AI Ear (Customer Voice) : [{ear_idx}] {AUDIO_CONFIG['ear_name']}", flush=True)
    print(f"   🔊 AI Mouth ({b_name} Voice)  : [{mouth_idx}] {AUDIO_CONFIG['mouth_name']}", flush=True)
    mon_status = "🔊 UNMUTED" if not MONITOR_MUTED else "🔇 MUTED (Silent Tunnel Mode)"
    print(f"   🔈 Operator Listen Monitor : [{mon_idx}] {AUDIO_CONFIG['mon_name']} ({mon_status})", flush=True)
    print("   💡 Press [M] to toggle Monitor Mute/Unmute | [T] to Transfer | [H] to Hangup", flush=True)
    print("="*65, flush=True)

    # 2. Start Audio Streams & Background Threads
    init_audio_streams()

    t_hotkey = threading.Thread(target=terminal_hotkey_listener, daemon=True)
    t_hotkey.start()

    # 3. Start Vicidial Sync Server (Port 8765)
    start_http_sync_server()

    print("\n🌐 Ready for calls:", flush=True)
    print(f"   VICIdial / Extension endpoint : http://127.0.0.1:{VICIDIAL_PORT}/dialer")
    print(f"   Laravel Data tier             : {LARAVEL_BASE_URL}/api/bots/{chosen_bot}")
    print(f"   RunPod GPU Brain tier         : {RUNPOD_WS_URL}\n", flush=True)

    # 4. Launch GUI or Headless Loop
    if not args.cli:
        print("🖥️ Starting Desktop Dashboard UI (Login / Persona Selector)...", flush=True)
        run_desktop_gui(initial_bot_code=chosen_bot)
    else:
        print(f"👉 Running in Headless CLI mode for Bot #{chosen_bot}. Press Ctrl+C to exit.\n", flush=True)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n👋 Stopping Voice AI Sales Agent.")

if __name__ == "__main__":
    main()
