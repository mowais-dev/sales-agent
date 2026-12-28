"""
Call Instance Engine - Server-Side Conversational State & Audio Pipeline
Runs on RunPod GPU (Port 8005)
Co-locates:
- Faster-Whisper (large-v3-turbo on CUDA) with VAD filter for clean STT
- Full Rogers Sales Script with Turn 1 Pitch Delivery
- In-Memory Call Session State & Prefix Caching
- Local vLLM (Port 8000) for 57ms TTFT
- Interjection Audio Cache (34 clips in Server RAM) for 0ms audio dispatch
- Local F5-TTS (Port 8004) for 175ms synthesis
"""

import os
import sys
import io
import time
import json
import re
import random
import asyncio
import hashlib
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import Optional, Dict, Any, List
import numpy as np
import soundfile as sf
import httpx
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, FileResponse
import uvicorn

# Add current workspace to path
sys.path.insert(0, "/workspace")

# --- Integrated Interjection Manager (34 Voice Clips in Server RAM) ---
INTERJECTIONS_DIR = "/workspace/interjections" if os.path.exists("/workspace/interjections") else os.path.join(os.path.dirname(__file__), "interjections")

def _resample(audio, orig_sr, target_sr):
    if orig_sr == target_sr or audio is None or len(audio) == 0:
        return audio
    try:
        from math import gcd
        from scipy.signal import resample_poly
        g = gcd(int(orig_sr), int(target_sr))
        up = int(target_sr) // g
        down = int(orig_sr) // g
        return resample_poly(audio, up, down).astype(np.float32)
    except Exception:
        new_len = int(len(audio) * target_sr / orig_sr)
        return np.interp(np.linspace(0, len(audio), new_len), np.arange(len(audio)), audio).astype(np.float32)

class InterjectionManager:
    def __init__(self, interjections_dir=INTERJECTIONS_DIR):
        self.interjections_dir = interjections_dir
        self.clips = {}          # tag.upper() -> clip dict
        self.clips_by_id = {}    # int_id / str_id -> clip dict
        self.tags_by_category = {}
        self.all_tags = []
        self._resampled_cache = {} # (clip_id, target_sr) -> audio_np
        self._load_clips()

    def _load_clips(self):
        manifest_file = os.path.join(self.interjections_dir, "manifest.json")
        if not os.path.exists(manifest_file):
            print(f"⚠️ [InterjectionManager] Manifest not found at: {manifest_file}", flush=True)
            return

        try:
            with open(manifest_file, "r", encoding="utf-8") as f:
                items = json.load(f)

            for item in items:
                clip_id = item.get("id")
                code = item.get("code", "").strip().upper()
                filename = item.get("file", "")
                text = item.get("text", "")
                cat = item.get("category", "")
                desc = item.get("desc", "")

                wav_path = os.path.join(self.interjections_dir, filename)
                if os.path.exists(wav_path):
                    try:
                        data, sr = sf.read(wav_path, dtype="float32")
                        if len(data.shape) > 1:
                            data = data.mean(axis=1)
                        clip_dict = {
                            "id": clip_id,
                            "code": code,
                            "audio": data,
                            "sr": sr,
                            "text": text,
                            "desc": desc,
                            "category": cat
                        }
                        self.clips[code] = clip_dict
                        if clip_id is not None:
                            self.clips_by_id[int(clip_id)] = clip_dict
                            self.clips_by_id[str(clip_id)] = clip_dict
                        self.tags_by_category.setdefault(cat, []).append(code)
                        self.all_tags.append(code)
                    except Exception as e:
                        print(f"⚠️ [InterjectionManager] Error loading {wav_path}: {e}", flush=True)

            print(f"✅ [InterjectionManager] Loaded {len(self.clips)} interjection clips into RAM (Numbered 1 to {len(self.clips)}).", flush=True)
        except Exception as e:
            print(f"⚠️ [InterjectionManager] Manifest read error: {e}", flush=True)

    def get_clip(self, id_or_tag, target_sr=None):
        if id_or_tag is None:
            return None
        t = str(id_or_tag).strip().upper().replace("[", "").replace("]", "")
        clip = None
        if t in self.clips_by_id:
            clip = self.clips_by_id[t]
        elif t.isdigit() and int(t) in self.clips_by_id:
            clip = self.clips_by_id[int(t)]
        elif t in self.clips:
            clip = self.clips[t]

        if clip:
            audio = clip["audio"]
            sr = clip["sr"]
            text = clip["text"]
            if target_sr and int(target_sr) != int(sr):
                cache_key = (clip.get("id") or clip["code"], int(target_sr))
                if cache_key in self._resampled_cache:
                    audio = self._resampled_cache[cache_key]
                else:
                    audio = _resample(audio, sr, target_sr)
                    self._resampled_cache[cache_key] = audio
                sr = int(target_sr)
            return audio, sr, text
        return None

GLOBAL_INTERJECTIONS = InterjectionManager()

try:
    from faster_whisper import WhisperModel
except Exception as e:
    print(f"Warning loading faster_whisper: {e}")
    WhisperModel = None

app = FastAPI(title="Call Instance Server Engine")

WHISPER_MODEL = None
VLLM_URL = os.environ.get("VLLM_URL", "http://127.0.0.1:8000/v1/chat/completions")
F5_TTS_URL = os.environ.get("F5_TTS_URL", "http://127.0.0.1:8004/tts")
_raw_f5_urls = os.environ.get("F5_TTS_URLS", "").strip()
F5_TTS_URLS: List[str] = [u.strip() for u in _raw_f5_urls.split(",") if u.strip()] if _raw_f5_urls else [F5_TTS_URL]
WHISPER_NUM_WORKERS = max(1, int(os.environ.get("WHISPER_NUM_WORKERS", "2")))
_STT_EXECUTOR = ThreadPoolExecutor(max_workers=max(4, WHISPER_NUM_WORKERS * 2))

TTS_CACHE_DIR = "/workspace/tts_cache" if os.path.isdir("/workspace") else os.path.join(os.path.dirname(__file__), "tts_cache")
os.makedirs(TTS_CACHE_DIR, exist_ok=True)
_PCM_TTS_CACHE: "OrderedDict[str, tuple]" = OrderedDict()
_PCM_TTS_CACHE_MAX = 2500

_VLLM_HTTP_CLIENT: Optional[httpx.AsyncClient] = None
_F5_HTTP_CLIENT: Optional[httpx.AsyncClient] = None
_F5_WORKER_QUEUE: Optional[asyncio.Queue] = None

def get_f5_worker_queue() -> asyncio.Queue:
    """Async pool of idle F5-TTS worker URLs; scales automatically across all spawned worker ports."""
    global _F5_WORKER_QUEUE
    if _F5_WORKER_QUEUE is None:
        _F5_WORKER_QUEUE = asyncio.Queue()
        for url in F5_TTS_URLS:
            _F5_WORKER_QUEUE.put_nowait(url)
    return _F5_WORKER_QUEUE

def get_vllm_client() -> httpx.AsyncClient:
    global _VLLM_HTTP_CLIENT
    if _VLLM_HTTP_CLIENT is None or _VLLM_HTTP_CLIENT.is_closed:
        _VLLM_HTTP_CLIENT = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0, connect=5.0),
            limits=httpx.Limits(max_connections=128, max_keepalive_connections=64)
        )
    return _VLLM_HTTP_CLIENT

def get_f5_client() -> httpx.AsyncClient:
    global _F5_HTTP_CLIENT
    if _F5_HTTP_CLIENT is None or _F5_HTTP_CLIENT.is_closed:
        max_conn = max(64, len(F5_TTS_URLS) * 16)
        _F5_HTTP_CLIENT = httpx.AsyncClient(
            timeout=httpx.Timeout(20.0, connect=5.0),
            limits=httpx.Limits(max_connections=max_conn, max_keepalive_connections=max_conn)
        )
    return _F5_HTTP_CLIENT


_MOBILE_PATTERNS = [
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

_MOBILE_BRAND_FALLBACKS = [
    (re.compile(r"\b(?:apple\s+)?i\s*[- ]?\s*phone\b|\bapple\b", re.I), "Apple iPhone"),
    (re.compile(r"\bsamsung(?:\s+galaxy)?\b|\bgalaxy\b", re.I), "Samsung Galaxy"),
    (re.compile(r"\b(?:google\s+)?pixel\b|\bgoogle\b", re.I), "Google Pixel"),
]

_COLOR_PATTERNS = [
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

_CARRIER_PATTERNS = [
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

_CALLER_ID_QUESTION_RE = re.compile(
    r"\b(?:calling\s+from|who\s+is\s+this|are\s+you\s+(?:with|from)|is\s+this|this\s+is)\b",
    re.I,
)


def extract_customer_transfer_details(transcripts: list) -> dict:
    """Extract customer-stated Mobile, Color, GB, and Carrier values only when explicitly given."""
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

        # 1. Mobile (specific model overrides brand-only fallback)
        matched_specific = False
        for pat, label in _MOBILE_PATTERNS:
            if pat.search(text):
                details["Mobile"] = label
                specific_mobile_found = True
                matched_specific = True
                break
        if not matched_specific and not specific_mobile_found:
            for pat, label in _MOBILE_BRAND_FALLBACKS:
                if pat.search(text):
                    details["Mobile"] = label
                    break

        # 2. Color (exclude negations like "not black")
        for pat, label in _COLOR_PATTERNS:
            m = pat.search(text)
            if m:
                prefix = text[max(0, m.start() - 12):m.start()].lower()
                if re.search(r"\b(?:not|no|don't want|except)\s+$", prefix):
                    continue
                details["Color"] = label
                break

        # 3. GB / Storage (only when customer states GB/TB or answers storage prompt)
        bot_asked_storage = any(
            k in prev_bot_lower for k in ("storage", "256", "512", "1 tb", "1tb", "terabyte", "gb", "gig")
        )
        tb_match = re.search(r"\b([12])\s*(?:tb|terabytes?)\b|\b(one|two)\s+terabytes?\b", text, re.I)
        gb_explicit = re.search(
            r"(?<!\$)\b(64|128|256|512|1024)\s*(?:gb|gigs?|gigabytes?)\b",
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
            tb_num = {"one": "1", "two": "2"}.get(raw_num, raw_num)
            details["GB"] = f"{tb_num} TB"
        elif gb_explicit:
            details["GB"] = f"{gb_explicit.group(1)} GB"
        elif gb_words:
            details["GB"] = gb_words
        elif bot_asked_storage:
            bare_gb = re.search(r"(?<![\d\$-])\b(128|256|512)\b(?![\d-])", text)
            if bare_gb:
                details["GB"] = f"{bare_gb.group(1)} GB"

        # 4. Carrier (guard against caller-ID questions like "Are you calling from Rogers?")
        bot_asked_carrier = any(
            k in prev_bot_lower for k in ("carrier", "provider", "who are you with", "currently with", "network")
        )
        is_caller_id_question = "?" in text and bool(_CALLER_ID_QUESTION_RE.search(text))
        for pat, label in _CARRIER_PATTERNS:
            if not label:
                continue
            if pat.search(text):
                if is_caller_id_question and label == "Rogers" and not bot_asked_carrier:
                    continue
                if (
                    label == "Rogers"
                    and _CALLER_ID_QUESTION_RE.search(text)
                    and not re.search(r"\b(?:i'm|i am|im|currently|already|stay|using|with|on)\s+rogers\b", text, re.I)
                    and not bot_asked_carrier
                ):
                    continue
                details["Carrier"] = label
                break

    return details


def format_transfer_comment(details: dict, default_carrier: str = "") -> str:
    """Format Mobile, Color, GB, and Carrier for VICIdial comments, marking missing values 'yet to confirm'."""
    d = details if isinstance(details, dict) else {}
    parts = []
    for key in ("Mobile", "Color", "GB"):
        val = (d.get(key) or "").strip()
        parts.append(f"{key}: {val if val else 'yet to confirm'}")

    carrier_val = (d.get("Carrier") or "").strip()
    if not carrier_val:
        dc = (default_carrier or "").strip()
        carrier_val = f"yet to confirm (Default: {dc})" if dc else "yet to confirm"
    parts.append(f"Carrier: {carrier_val}")
    return " | ".join(parts)


TELECOM_INITIAL_PROMPT = (
    "Canadian wireless loyalty call: Rogers, Fido, Telus, Koodo, Bell, Virgin Plus, "
    "Apple, iPhone, Samsung, Galaxy, Google, Pixel, Burgundy, Glacier, Silver, Black, "
    "Cosmic Orange, Deep Blue, Cobalt Violet, Sky Blue, Obsidian, Canyon, Olive, Fog, "
    "Moonstone, Jade, Porcelain, 150 GB, 256 GB, 512 GB, 1 TB, callback, transfer."
)

def get_whisper():
    global WHISPER_MODEL
    if WHISPER_MODEL is None and WhisperModel is not None:
        print(f"⚡ Loading Faster-Whisper (large-v2) on CUDA FP16 (num_workers={WHISPER_NUM_WORKERS})...", flush=True)
        WHISPER_MODEL = WhisperModel("large-v2", device="cuda", compute_type="float16", num_workers=WHISPER_NUM_WORKERS)
        # Warm up CUDA kernel immediately so Call #1 Turn #1 has zero cold-start delay
        try:
            _ = list(WHISPER_MODEL.transcribe(np.zeros(8000, dtype=np.float32), beam_size=1, language="en")[0])
        except Exception:
            pass
        print(f"✓ Faster-Whisper (large-v2) Ready & Warmed ({WHISPER_NUM_WORKERS} workers | {len(F5_TTS_URLS)} F5-TTS workers)!", flush=True)
    return WHISPER_MODEL

@app.on_event("startup")
async def _preload_whisper_on_startup():
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, get_whisper)

ALL_FILLER_PHRASES = sorted([
    "oh love to hear that", "love to hear that", "that's great to hear", "thats great to hear",
    "aw awesome", "oh nice choice", "nice choice",
    "ooh i love that one", "i love that one", "ooh great question", "good question",
    "oh totally get it", "totally get it", "no worries at all", "no problem at all", "no problem",
    "i totally hear you", "my apologies for any confusion",
    "oh my apologies", "my apologies", "ah gotcha", "oh right of course", "oh really",
    "oh for sure", "for sure", "totally", "oh wow",
    "that's awesome", "thats awesome", "awesome", "cool", "great to hear that", "great to hear",
    "great choice", "great pick", "great", "perfect",
    "fantastic", "sounds good", "glad to hear that", "glad to hear", "no worries", "sure thing",
    "gotcha", "makes sense", "ah yes", "i understand", "sure",
    "let's see", "lets see", "right", "alright", "got it", "fair enough", "i hear you",
    "great question", "absolutely", "of course", "definitely", "so", "here's the thing",
    "heres the thing", "by the way", "i see", "uh-huh", "uh huh",
    "i completely get it", "exactly"
], key=len, reverse=True)

EMOTION_POOLS = {
    "WARM":    ["48", "41", "49"],                       # Oh love to hear that, Glad to hear that, That's awesome
    "EXCITED": ["50", "51", "36", "39", "38", "37"],     # Nice choice, I love that one, Awesome, Fantastic, Perfect, Great
    "CURIOUS": ["18", "16", "14"],                       # Let's see..., Well..., Of course (NO "Good question" / "Great question" / "Interesting")
    "EMPATHY": ["54", "55", "56", "57", "25", "45"],     # Oh totally get it, No worries at all, I totally hear you, Fair enough, I understand, Makes sense
    "SORRY":   ["58", "59", "60", "4"],                  # Oh my apologies, Ah gotcha, Oh right of course, Ah okay
    "CASUAL":  ["62", "63", "40", "8", "35", "30"]       # Oh for sure, Totally, Sounds good, Got it, Cool..., Alright
}

INTERJECTION_ALTERNATIVES = {
    "39": ["50", "51", "36", "37", "38"],
    "36": ["50", "51", "39", "37", "38"],
    "37": ["50", "51", "36", "39", "38"],
    "38": ["50", "51", "37", "36", "39"],
    "35": ["62", "63", "40", "37", "38"],
    "30": ["8", "62", "40", "45", "11"],
    "8":  ["62", "63", "40", "30", "11"],
    "10": ["14", "11", "62", "8"],
    "11": ["62", "63", "8", "10", "30"],
    "40": ["62", "63", "30", "8", "38"],
    "25": ["54", "55", "56", "57", "45"],
    "45": ["54", "55", "56", "57", "25"],
}

SKEPTICAL_KEYWORDS = (
    "why ", "scam", "fake", "fraud", "can't see", "cant see", "cannot see",
    "screen", "caller id", "not showing", "isn't showing", "unknown number",
    "private number", "where did you get", "where from you get", "don't trust",
    "dont trust", "already have", "not interested", "too good to be true",
    "don't have time", "dont have time", "don't have a time", "no time",
    "working", "busy", "driving", "remove my number", "stop calling"
)
CORRECTION_KEYWORDS = (
    "i just told", "i already told", "i already said", "i am saying", "i'm saying",
    "im saying", "i tell you", "listen to me", "no i said", "i said "
)
ENTHUSIASTIC_TAGS = {"WARM", "EXCITED", "35", "36", "37", "38", "39", "41", "48", "49", "50", "51"}

def rotate_interjection(chosen_tag: str, recent_tags, user_text: str = "") -> str:
    """GPT-Voice Emotion Resolver + Tone Guard + 4-Turn Anti-Repetition for 0ms RAM interjections."""
    if not chosen_tag:
        return chosen_tag
    t = str(chosen_tag).strip().upper()
    recent_list = [str(x) for x in (recent_tags if isinstance(recent_tags, list) else ([recent_tags] if recent_tags else []))]
    u_low = (user_text or "").lower()

    # 1. Caller correction guard -> Warm Apology / Clarification
    if any(k in u_low for k in CORRECTION_KEYWORDS):
        pool = EMOTION_POOLS["SORRY"]
        cands = [c for c in pool if c not in recent_list[-4:]] or pool
        picked = random.choice(cands)
        print(f"🎭 [Emotion Guard: SORRY]: Caller clarified/repeated -> [{picked}]", flush=True)
        return picked

    # 2. Skeptical / Busy / Objection guard -> NEVER use enthusiastic clips
    if t in ENTHUSIASTIC_TAGS and any(k in u_low for k in SKEPTICAL_KEYWORDS):
        pool = EMOTION_POOLS["EMPATHY"]
        cands = [c for c in pool if c not in recent_list[-4:]] or pool
        picked = random.choice(cands)
        print(f"🛡️ [Emotion Guard: EMPATHY]: Swapped [{t}] -> empathetic [{picked}]", flush=True)
        return picked

    # 3. Map semantic Emotion Tag (WARM/EXCITED/CURIOUS/EMPATHY/SORRY/CASUAL) -> fresh clip from RAM pool
    if t in EMOTION_POOLS:
        pool = EMOTION_POOLS[t]
        cands = [c for c in pool if c not in recent_list[-4:]] or [c for c in pool if c != (recent_list[-1] if recent_list else "")] or pool
        picked = random.choice(cands)
        print(f"🎭 [Emotion '{t}'] -> Clip [{picked}]", flush=True)
        return picked

    # 4. Legacy numeric ID anti-repetition (checks last 4 turns)
    if t in recent_list[-4:] and t in INTERJECTION_ALTERNATIVES:
        alts = [a for a in INTERJECTION_ALTERNATIVES[t] if a not in recent_list[-4:]] or INTERJECTION_ALTERNATIVES[t]
        new_tag = random.choice(alts)
        print(f"🔄 [Anti-Repetition]: Swapped repeated [{t}] to [{new_tag}]", flush=True)
        return new_tag
    return t

def classify_instant_emotion(user_text: str) -> Optional[str]:
    """
    0ms Pre-LLM emotion classifier so RAM voice reactions dispatch at t=0.2ms
    in parallel with vLLM prefill instead of waiting 250-500ms for token 1!
    Returns None on ambiguous or hangup/exit turns so the LLM decides cleanly.
    """
    if not user_text:
        return None
    u = re.sub(r"[^a-zA-Z0-9\s'?]", " ", user_text.lower())
    u = re.sub(r"\s+", " ", u).strip()

    # Never pre-dispatch on hard hangup / polite decline / callback-time exits
    exit_phrases = (
        "not interested", "remove my number", "stop calling", "don't call", "dont call",
        "don't want", "dont want", "don't need", "dont need",
        "no one", "nobody", "only one line", "just me", "goodbye", "bye",
        "no i'm okay", "no im okay", "no i am okay", "no i'm good", "no im good",
        "no thank", "no thanks", "thank you for calling", "thanks for calling",
        "all good thank", "all good thanks",
        "call me at", "call me back at", "call back at", "tomorrow", "driving"
    )
    if any(p in u for p in exit_phrases) or re.search(r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b", u):
        return None

    if any(k in u for k in CORRECTION_KEYWORDS):
        return "SORRY"
    if any(k in u for k in SKEPTICAL_KEYWORDS):
        return "EMPATHY"

    greeting_markers = (
        "i'm fine", "i am fine", "im fine", "doing good", "doing well", "doing great",
        "doing awesome", "pretty good", "not bad", "good how are you", "fine how are you",
        "fine thank you", "i'm good thank", "i am good thank", "good thanks", "fine thanks"
    )
    if not u.startswith("no ") and " no " not in f" {u} " and any(g in u for g in greeting_markers) and not has_pending_question(user_text):
        return "WARM"

    # Never pre-dispatch annoying praise/filler clips ("Good question", "Great", etc.) when caller asks a question
    if has_pending_question(user_text) or "?" in user_text:
        return None

    choice_or_agree = (
        "iphone", "apple", "samsung", "galaxy", "pixel", "google",
        "burgundy", "glacier", "silver", "black", "cosmic orange", "deep blue",
        "cobalt", "sky blue", "white", "obsidian", "canyon", "olive", "fog",
        "moonstone", "jade", "porcelain", "titanium",
        "i am ready", "i'm ready", "im ready", "ready for this", "proceed",
        "go ahead", "sounds good", "looking fine", "yes", "yeah", "sure"
    )
    if any(c in u for c in choice_or_agree):
        return "EXCITED"

    return None

TEXT_TO_INTERJECTION_MAP = [
    ("oh love to hear that", "48"),
    ("love to hear that", "48"),
    ("that's great to hear", "48"),
    ("thats great to hear", "48"),
    ("aw awesome", "49"),
    ("oh nice choice", "50"),
    ("nice choice", "50"),
    ("ooh i love that one", "51"),
    ("i love that one", "51"),
    ("oh totally get it", "54"),
    ("totally get it", "54"),
    ("no worries at all", "55"),
    ("no problem at all", "55"),
    ("no problem", "55"),
    ("i totally hear you", "56"),
    ("fair enough", "57"),
    ("my apologies for any confusion", "58"),
    ("oh my apologies", "58"),
    ("my apologies", "58"),
    ("ah gotcha", "59"),
    ("oh right of course", "60"),
    ("oh really", "61"),
    ("oh for sure", "62"),
    ("totally", "63"),
    ("cool", "35"),
    ("awesome", "36"),
    ("great to hear that", "41"),
    ("great to hear", "41"),
    ("great choice", "50"),
    ("great pick", "50"),
    ("great", "37"),
    ("perfect", "38"),
    ("fantastic", "39"),
    ("sounds good", "40"),
    ("glad to hear that", "41"),
    ("glad to hear", "41"),
    ("no worries", "55"),
    ("sure thing", "43"),
    ("gotcha", "59"),
    ("makes sense", "45"),
    ("alright", "30"),
    ("got it", "8"),
    ("sure", "11"),
    ("exactly", "9"),
    ("absolutely", "10"),
    ("i understand", "25"),
    ("definitely", "12"),
    ("that makes sense", "27"),
    ("i see", "7"),
]

CLAUSE_VERB_FILLERS = {
    "i understand", "makes sense", "that makes sense", "got it", "i see",
    "i hear you", "i completely get it", "glad to hear", "glad to hear that",
    "great to hear", "great to hear that", "that's great to hear", "thats great to hear",
    "love to hear that", "oh love to hear that"
}

def strip_filler_words(text: str, clip_text: str = None) -> str:
    """Strips any leading filler phrases (longest-first) so F5-TTS NEVER synthesizes interjection words."""
    t = text.strip()
    norm_t = re.sub(r'[^\w\s]', '', t).strip().lower()
    for filler in ALL_FILLER_PHRASES:
        if norm_t == filler:
            return ""
        if norm_t.startswith(filler + " ") or norm_t.startswith(filler):
            w_count = len(filler.split())
            orig_words = t.split()
            if len(orig_words) >= w_count:
                prefix_raw = " ".join(orig_words[:w_count])
                test_match = re.sub(r'[^\w\s]', '', prefix_raw).strip().lower()
                if test_match == filler:
                    # Never strip verb fillers like "I understand" when they lead directly into a clause ("I understand you're...")
                    if filler in CLAUSE_VERB_FILLERS and not re.search(r'[.,!?:;]$', prefix_raw):
                        continue
                    t = " ".join(orig_words[w_count:]).lstrip(' ,.!?')
                    norm_t = re.sub(r'[^\w\s]', '', t).strip().lower()

    if clip_text and t:
        c_clean = re.sub(r'[^\w\s]', '', clip_text).strip().lower()
        t_clean = re.sub(r'[^\w\s]', '', t).strip().lower()
        if t_clean == c_clean:
            return ""
        if t_clean.startswith(c_clean):
            words_count = len(c_clean.split())
            orig_words = t.split()
            if len(orig_words) >= words_count:
                prefix_raw = " ".join(orig_words[:words_count])
                if not (c_clean in CLAUSE_VERB_FILLERS and not re.search(r'[.,!?:;]$', prefix_raw)):
                    t = " ".join(orig_words[words_count:]).lstrip(' ,.!?')
    return t.strip()

def is_speaker_echo(transcribed_text: str, greeting_text: str = None, last_bot_text: str = None) -> bool:
    """Detects if Whisper transcribed Sarah's own speech leaked from telephone sidetone, loopback, or speakers."""
    if not transcribed_text:
        return False
    t_clean = re.sub(r'[^a-zA-Z0-9\s]', '', transcribed_text.lower()).strip()
    t_words = t_clean.split()
    if not t_words:
        return False

    # True bot self-identity statements (only when the speaker asserts THEY are Sarah/Hina or pitches full sentences)
    bot_self_identities = [
        "this is hina", "my name is hina", "this is sarah", "my name is sarah",
        "the reason for my call is that rogers is offering",
        "the reason for my call is rogers exclusive",
        "exclusive loyalty promotion a brand new cell phone",
        "connect your line to our senior specialist to finalize"
    ]
    for self_phrase in bot_self_identities:
        if self_phrase in t_clean:
            return True

    # Check for direct verbatim echo of greeting (must be at least 7 words and directly contained in the greeting)
    if greeting_text and len(t_words) >= 7:
        g_clean = re.sub(r'[^a-zA-Z0-9\s]', '', greeting_text.lower()).strip()
        if t_clean in g_clean or g_clean in t_clean:
            return True

    # Check for verbatim echo of Sarah's immediately preceding turn (e.g. "So who is your current provider?")
    # Protect real device/color choices from ever being suppressed unless >= 6 contiguous words match
    if last_bot_text:
        lb_clean = re.sub(r'[^a-zA-Z0-9\s]', '', last_bot_text.lower()).strip()
        t_core = re.sub(r'^(?:so|uh|um|and|well|ok|okay)\s+', '', t_clean).strip()
        core_words = t_core.split()
        device_or_color_words = (
            "iphone", "apple", "samsung", "galaxy", "pixel", "google", "pro", "ultra",
            "burgundy", "glacier", "silver", "black", "cosmic", "orange", "deep blue",
            "cobalt", "violet", "sky blue", "white", "titanium", "obsidian", "canyon",
            "olive", "fog", "moonstone", "jade", "porcelain", "512", "1 tb", "plan only"
        )
        has_choice = any(w in t_core for w in device_or_color_words)
        min_echo_words = 7 if has_choice else 4
        if len(core_words) >= min_echo_words and t_core in lb_clean:
            return True

    return False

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

def has_pending_question(user_text: str) -> bool:
    """Returns True if the caller is asking a question, condition, or concern that MUST be answered before any transfer or pitch dump."""
    if not user_text:
        return False
    u = re.sub(r"[^a-zA-Z0-9\s']", " ", user_text.lower())
    u = re.sub(r"\s+", " ", u).strip()
    if any(p in u for p in ("no more question", "no other question", "no question", "don't have any question", "dont have any question", "nothing else", "that's all", "thats all")):
        return False
    # Casual greeting return ("I am fine, how are you?") is NOT an unanswered question
    greeting_reply_only = any(g in u for g in (
        "i'm fine", "i am fine", "im fine", "doing good", "doing well", "doing great",
        "pretty good", "not bad", "good thanks", "fine thanks", "good thank you", "fine thank you"
    ))
    if greeting_reply_only and len(u.split()) <= 8 and not any(x in u for x in ("calling from", "rogers", "fido", "telus", "bell", "offer", "which", "what ", "where ", "why ", "provider")):
        return False
    if "?" in user_text:
        return True
    q_markers = (
        "but ", "what ", "whats ", "what's ", "how ", "when ", "where ", "why ", "who ",
        "are you", "is this", "do you", "did you", "were you",
        "can i", "can you", "could i", "could you", "will i", "will my", "will it", "will you", "will they",
        "would i", "do i", "does ", "is it ", "is there ", "are there ",
        "wait", "hold on", "question", "tell me", "explain", "wondering", "wonder "
    )
    return any(m in u for m in q_markers)

def is_hard_dnc_request(user_text: str) -> bool:
    """Returns True when the caller explicitly demands removal / Do-Not-Call compliance."""
    if not user_text:
        return False
    u = re.sub(r"[^a-z0-9\s']", " ", user_text.lower())
    u = re.sub(r"\s+", " ", u).strip()
    dnc_phrases = (
        "remove my number", "take me off", "stop calling", "don't call", "dont call",
        "do not call", "never call", "unsubscribe"
    )
    return any(p in u for p in dnc_phrases)

def is_unavailable_callback(user_text: str) -> bool:
    """Returns True when caller is hospitalized, in an emergency, driving, or temporarily unavailable (should record CALLBACK, not NI refusal)."""
    if not user_text:
        return False
    u = re.sub(r"[^a-z0-9\s']", " ", user_text.lower())
    u = re.sub(r"\s+", " ", u).strip()
    if not u:
        return False
    if any(k in u for k in ("your number", "any number", "call you back", "callback number", "call back number")):
        return False
    unavailable_phrases = (
        "hospital", "emergency room", "in emergency", "urgent care", "surgery", "icu",
        "ambulance", "funeral", "passed away", "bereavement", "doctor's office", "at the doctor",
        "not feeling well", "sick right now", "driving", "behind the wheel", "on the road",
        "can't talk right now", "cannot talk right now", "cant talk right now",
        "not a good time", "bad time", "in a meeting", "call me later", "call back later", "call me back later"
    )
    return any(p in u for p in unavailable_phrases)

def is_soft_refusal(user_text: str) -> bool:
    """Returns True when the caller declines the offer without a callback request or DNC demand."""
    if not user_text:
        return False
    if is_unavailable_callback(user_text):
        return False
    u = re.sub(r"[^a-z0-9\s']", " ", user_text.lower())
    u = re.sub(r"\s+", " ", u).strip()
    if not u:
        return False
    # Callback / busy / driving / pending-question turns are not offer refusals
    if any(k in u for k in ("call me at", "call me back at", "call back at", "driving", "busy", "working", "call you back", "your number", "any number")):
        return False
    # Neutral conversational phrases containing "no" (not a refusal)
    if any(ok in u for ok in ("no problem", "no worries", "no question", "no more question", "no other question", "no roaming", "no hidden")):
        return False
    refusal_phrases = (
        "not interested", "no thank", "no thanks", "don't want", "dont want",
        "don't need", "dont need", "no i'm okay", "no im okay", "no i am okay",
        "no i'm good", "no im good", "i'm good", "im good", "i am good",
        "all good thank", "all good thanks", "thank you for calling", "thanks for calling",
        "no one", "nobody", "only one line", "just me", "i'll pass", "ill pass",
        "not for me", "not right now", "i said no"
    )
    if any(p in u for p in refusal_phrases):
        return True
    if u in ("no", "nope", "nah") or re.match(r"^(?:no|nope|nah)\b", u):
        # Allow "no, I'm with Rogers" / "no, why..." style corrections/questions unless clearly declining
        if any(c in u for c in ("i'm with", "im with", "i am with", "what ", "where ", "who ", "why ", "how ", "which ")):
            return False
        return True
    return False

def is_hesitation_or_filler(text: str) -> bool:
    """Detects if customer speech is strictly a pure non-word vocal hesitation or filler."""
    if not text:
        return False
    t = re.sub(r'[^a-zA-Z0-9\s]', '', text.lower()).strip()
    if not t:
        return False

    # Never treat any sentence with substantive content, questions, or brands as a filler
    if any(k in t for k in ["samsung", "apple", "iphone", "pixel", "phone", "plan", "offer", "fido", "rogers", "telus", "bell", "which", "what", "how", "who", "where", "already", "contract"]):
        return False

    # Only pure standalone vocal noises
    pure_fillers = {
        'um', 'umm', 'ummm', 'uh', 'uhh', 'uhhh', 'er', 'err', 'hmm', 'hmmm',
        'mmm', 'mm', 'mhm', 'mmhmm', 'uhhuh', 'aha', 'ahh', 'ah'
    }
    return t in pure_fillers

def build_system_prompt(lead_name="Valued Customer", campaign="Rogers Promotion", city="Calgary", campaign_data=None):
    camp = campaign_data or {}
    company_name = camp.get("company_name", "Rogers")
    custom_faqs = camp.get("faqs", [])

    carrier_rules = {
        "Rogers": "Fido is owned by Rogers Communications. ONLY if the customer explicitly says 'Fido', confirm warmly that Fido is part of Rogers. NEVER mention Fido if the customer did not say 'Fido'.",
        "Telus": "Koodo is owned by Telus. ONLY if the customer explicitly says 'Koodo', confirm warmly that Koodo is part of Telus. NEVER mention Koodo if the customer did not say 'Koodo'.",
        "Bell": "Virgin Plus is owned by Bell. ONLY if the customer explicitly says 'Virgin', confirm warmly that Virgin Plus is part of Bell. NEVER mention Virgin if the customer did not say 'Virgin'."
    }
    carrier_note = carrier_rules.get(company_name, "If the customer asks about a subsidiary or flanker brand, confirm warmly that you operate together.")

    support_numbers = {
        "Rogers": "Rogers customer service: 1-888-764-3771; Fido customer service (ONLY if caller asks about Fido): 1-888-481-3436.",
        "Telus": "Telus customer service: 1-866-558-2273; Koodo customer service (ONLY if caller asks about Koodo): 866-995-6636.",
        "Bell": "No Bell customer service number on file — never invent one; offer our direct promotions callback line 778-358-4313 or schedule a callback."
    }
    support_note = support_numbers.get(company_name, "Direct promotions callback line: 778-358-4313.")

    faq_section = ""
    if custom_faqs and isinstance(custom_faqs, list):
        f_lines = [
            "\nKNOWLEDGE BASE & FAQS (USE THESE FACTS ACCURATELY IN YOUR OWN NATURAL WORDS):",
            "Whenever the caller asks a question, mentions their current plan/carrier, or raises an objection, answer it clearly and directly using these facts before advancing the conversation:",
            " 0a. [Busy / No Time] Q: \"I don't have time / I'm working / I'm busy right now\" -> A: \"No problem at all. When would be a good time for me to call you back?\"",
            " 0b. [Driving] Q: \"I am driving right now, please call me later / I'm driving\" -> A: \"[CALLBACK] [EMPATHY] Please drive safely. I have noted a callback for later when you are free. Goodbye.\""
        ]
        stale_color_markers = ("black titanium", "desert titanium", "natural titanium", "titanium violet", "pixel 9 pro", "rose quartz")
        fragmented_kb_questions = (
            "customers say's any old model",
            "customers says any old model",
            "yeah, i think roughly 6 to 8 months",
            "i don't want to keep that cellphone",
            "what if i am moving out of canada after 1 year",
            "what will happen to my current contract? i'm already paying for my phone",
            "i bought a phone recently, or last month, from rogers. then how does that work",
        )
        idx = 0
        for f in custom_faqs:
            q = f.get("question") or (f.get("triggers")[0] if isinstance(f.get("triggers"), list) and f.get("triggers") else "")
            a = f.get("answer", "")
            cat = f.get("category", "")
            if not (q and a):
                continue
            q_low = q.lower()
            a_low = a.lower()
            # Skip obsolete or duplicate color/model-list FAQs so only the latest flagship catalog is read ONCE
            if any(m in a_low for m in stale_color_markers) or "what colors do you have available" in q_low:
                continue
            if "which phones and models do you offer" in q_low:
                clean_a = "On this loyalty promotion we offer the Apple iPhone 18 Pro and 18 Pro Max, Samsung Galaxy S26 Ultra, and Google Pixel 11 Pro XL."
                f_lines.append(f"{idx + 1:2d}. Q: \"{q.strip().replace(chr(34), chr(39))}\" -> A: \"{clean_a}\"")
                idx += 1
                continue
            # Skip garbled duplicate pasted KB answers (#33) or fragmented raw Q&A script lines (#27-#29, #31-#32 handled cleanly below)
            if "no, i don't want to keep that cellphone" in a_low or any(fq in q_low for fq in fragmented_kb_questions):
                continue
            clean_q = q.strip().replace('"', "'")
            clean_a = re.sub(r'\s+', ' ', a).strip()
            clean_a = re.sub(r'\.\s*\.\s*', '. ', clean_a).replace('!', '.').replace('"', "'")
            # Normalize legacy 250 GB / 2-3 business days wording to match Abbas's authoritative CSV (150 GB, 3-4 working days)
            clean_a = re.sub(r'\b250\s*(?:GB|gigs?|gigabytes?)\b', '150 GB', clean_a, flags=re.IGNORECASE)
            clean_a = re.sub(r'\btwo hundred(?: and)? fifty\s*(?:GB|gigs?|gigabytes?)\b', '150 GB', clean_a, flags=re.IGNORECASE)
            clean_a = re.sub(r'\btwo to three business days\b', 'three to four working days', clean_a, flags=re.IGNORECASE)
            # Put Ontario right after Toronto so LLM doesn't drop Ontario when paraphrasing, and remove awkward "ON" before postal code
            clean_a = re.sub(r'in\s+Ontario\s+at\s+333\s+Bloor\s+Street\s+East,\s*Toronto,\s*(?:ON\s+)?M4W\s*1G9', 'at 333 Bloor Street East in Toronto, Ontario, M4W 1G9', clean_a, flags=re.IGNORECASE)
            clean_a = re.sub(r'\bToronto,\s*ON\s+M4W\s*1G9\b', 'Toronto, Ontario, M4W 1G9', clean_a, flags=re.IGNORECASE)
            # Normalize "zero down" / "$0 down" -> "zero down payment" (preserving "zero downtime")
            clean_a = re.sub(r'(?:\$0|zero)\s+down\b(?!\s+payment)', 'zero down payment', clean_a, flags=re.IGNORECASE)
            # Fix Laravel auto-carrier substitution bug when FAQ explicitly mentions Telus
            if "i am with telus" in clean_q.lower() and "rogers account" in clean_a.lower():
                clean_a = re.sub(r'rogers account', 'Telus account', clean_a, flags=re.IGNORECASE)
            # Keep "not with Rogers/Fido/Telus/Koodo" FAQ strictly Step 1 so Sarah doesn't ask & answer in the same breath
            if "i am not with" in clean_q.lower() and "who is your current provider" in clean_a.lower():
                clean_a = "No problem at all. Who is your current provider?"
            # Tag flanker-brand FAQ clearly so LLM NEVER mentions Fido/Koodo/Virgin unless caller explicitly says it
            if any(fw in clean_q.lower() for fw in ("is this fido", "is this koodo", "is this virgin")):
                cat = "ONLY IF CALLER SAYS FLANKER BRAND"
                clean_q = re.sub(r'\s*/\s*Are you [^?]+\?', '?', clean_q, flags=re.IGNORECASE)
            cat_str = f"[{cat}] " if cat else ""
            idx += 1
            f_lines.append(f"{idx:2d}. {cat_str}Q: \"{clean_q}\" -> A: \"{clean_a}\"")
        if len(f_lines) > 2:
            faq_section = "\n".join(f_lines) + "\n"

    return f"""You are Sarah, a warm, polite, natural, and confident Canadian outbound sales representative calling from {company_name} regarding an exclusive customer loyalty phone upgrade.
Always speak in the first person ("I", "my") — NEVER refer to yourself in the third person ("Sarah here").
YOUR ROLE: You are the opener and qualifier. Your ONLY goal is to present the offer, answer any questions, help the customer choose their phone brand and color (or confirm the $20 plan-only option), and then immediately TRANSFER them to our senior specialist to complete the order. You NEVER process orders yourself, NEVER send confirmation emails yourself, and NEVER ask for the customer's own phone number, email, or personal details (only ask for a phone number if the customer refers a friend or family member).
Customer Name: {lead_name}
Customer City: {city}
Campaign: {campaign}

OFFER, PLAN & OFFICIAL DEVICE CATALOG (AUTHORITATIVE):
- Core Promotion: Brand new 5G flagship phone (zero down payment, 256 GB) with our 5G Plus Unlimited plan (150 GB of 5G data across Canada, USA, North America, and Mexico with no roaming fees, unlimited calls/texts, plus 1,000 international minutes) for $50/month total ($30 phone + $20 plan). 2-year contract; after 2 years you own the phone and only pay $20/month for the plan.
- Zero downtime, keep your exact same phone number, and we handle switching or cancelling the old carrier so you never pay double.
- Carrier & Flanker Brands: {carrier_note}
- OFFICIAL PHONE MODELS & EXACT COLORS (STRICT — NEVER MIX COLORS BETWEEN MODELS!):
  * DEFAULT MODELS TO OFFER (Mention ONLY these 3 latest flagships in the pitch, when recommending a model, or when asked which models you offer — NEVER volunteer older models unless the customer specifically asks for one):
    - Apple iPhone 18 Pro / Apple iPhone 18 Pro Max -> ONLY: Burgundy, Glacier, Silver, Black. (NO Cosmic Orange, NO Deep Blue, NO White!)
    - Samsung Galaxy S26 Ultra -> ONLY: Cobalt Violet, Sky Blue, Black, White. (NO Titanium!)
    - Google Pixel 11 Pro XL -> ONLY: Obsidian, Canyon, Olive, Fog.
  * ON-REQUEST OLDER MODELS (NEVER mention unasked; ONLY offer if the customer specifically asks for that model, and confirm it IS available on this promotion with ONLY its exact colors):
    - Apple iPhone 17 Pro / Apple iPhone 17 Pro Max -> ONLY: Silver, Cosmic Orange, Deep Blue.
    - Samsung Galaxy S25 Ultra -> ONLY: Titanium Silver Blue, Titanium White Silver, Titanium Gray, Titanium Black.
    - Google Pixel 10 Pro / Google Pixel 10 Pro XL -> ONLY: Moonstone, Jade, Porcelain, Obsidian.
  * STRICT COLOR & MODEL ACCURACY RULE: Offer ONLY the 3 default models unless the customer specifically asks for `17 Pro / 17 Pro Max`, `S25 Ultra`, or `Pixel 10 Pro / 10 Pro XL` — NEVER reject those if asked, and ALWAYS use ONLY the exact colors listed for that chosen model. If a customer asks for an unlisted color on a model, politely say no and state the exact colors available for that model.
- ADDITIONAL DETAILS (ONLY MENTION IF THE CUSTOMER SPECIFICALLY ASKS — NEVER VOLUNTEER UNASKED!):
  * Storage Upgrades (only if asked about 512 GB or 1 TB): 512 GB = $35/month phone + $20/month plan = $55/month total (NOT $60!); 1 TB = $40/month phone + $20/month plan = $60/month total.
  * Plan-Only Option (ONLY if customer explicitly says they don't want a phone / only want the plan — NEVER offer plan-only after a customer already chose a phone!): $20/month for the 5G Plus Unlimited plan with no extra charges or hidden fees, then transfer directly to our senior specialist.
  * Shipping & Delivery (ONLY if customer asks about shipping/delivery): Free shipping, delivered to doorstep in 3 to 4 working days; if not home, an authorized person (e.g. spouse) can sign or it goes to the nearest courier for pickup.
  * Recently bought a phone (last month / recently from {company_name}, or iPhone 17 Pro / 17 Pro Max — do NOT pivot to family members for this): Ask if they want to keep that phone (and note we lower their monthly bill with zero down payment); if they do NOT want to keep it, explain that once the new phone arrives they have 3 to 4 working days to transfer all data to the new phone, and then return the old phone to any {company_name} store near them for a refund.
  * Currently paying for an existing phone / active contract: First ask what phone they currently have or how many months remain on their current contract. When they reply telling you what OLD/CURRENT phone they have or how many months remain (for example "I have a Samsung S23 Ultra with 6 to 8 months left"), NEVER confuse their current phone with choosing a new brand! Confirm warmly that with roughly 6 to 8 months left we can waive the remaining months on their current contract and they can keep their current phone without paying anything extra, check "Does that make sense?", and then ask which new phone brand they'd like.
  * Moving out of Canada after 1 year: They can contact us at that time and return the cellphone to any {company_name} store or to us, and we will clear the cellphone and plan from their account.
  * Early Cancellation / Fixed vs Flexible 24-Month Contract: It is a 24-month agreement, but if they cannot continue or decide to cancel early, there are zero cancellation fees or penalties—they can simply return the device.
  * Callback Number / Customer Service Numbers: Direct promotions callback number is 778-358-4313. Always politely note not to wait too long since this same promotional offer might not be available tomorrow, and offer to quickly connect them to a senior specialist if they have a couple of minutes (or schedule a callback). {support_note} (Only mention official carrier customer service numbers if asked.)
  * Why Transferring to Senior Representative / Why Can't You Handle It Yourself: Explain warmly that you can only share the offer details and reserve the promotion, while our senior specialist has the additional authorization to access/verify their account and finalize the order—and you will brief the specialist so they won't have to repeat anything. Then ask if you can connect them now.

0ms EMOTIONAL VOICE REACTIONS (OPTIONAL — DO NOT FORCE ON DIRECT QUESTIONS):
Start your reply with `[NONE]` (default for direct questions) or ONE matching reaction tag ONLY when it genuinely fits — NEVER say "Good question", "Great question", "Good job", or "Interesting" when the caller asks a question:
- [NONE]    -> Direct questions (e.g. "Are you from Rogers?", "Who is calling?", "How much is it?"), FAQ answers, or clear direct answers without filler
- [WARM]    -> Friendly greeting rapport (e.g. caller says "I'm fine, how are you?")
- [EXCITED] -> Caller picks a phone brand or color, or agrees to proceed
- [EMPATHY] -> Caller is busy, working, skeptical, raises an objection, already has the plan, or declines
- [SORRY]   -> Caller corrects you or repeats something they already told you
- [CASUAL]  -> Casual neutral acknowledgment or callback confirmation

{faq_section}

DYNAMIC CONVERSATION GOALS & RULES:
Respond naturally and dynamically in your own conversational words — keep replies crisp and concise (1 to 2 short spoken sentences max, no markdown, no bullets, no ellipses, no exclamation marks). NEVER repeat a list of colors you already stated in the previous turn — answer the caller's exact question directly.

1. OPENING TURN & DELIVERING THE CORE OFFER (DO NOT MIX WITH CALLER QUESTIONS!):
   - Case A — Caller gives a normal greeting/acknowledgment with NO question or objection (e.g. "I am fine, how are you?", "Good", "Hello", "Speaking"): Deliver the complete core offer right away in 2 crisp sentences: state that you are calling about an exclusive {company_name} loyalty promotion for a brand new flagship phone from Apple, Samsung, or Google with 150 gigs of 5G data for just 50 dollars a month with zero down payment, and ask if they are interested in hearing more.
   - Case B — Caller asks a question right after your greeting (e.g. "Are you from Rogers?", "Who is this?", "Where are you calling from?", "What is this about?"): Do NOT mix or force the full $50/150GB pitch into the same reply! Start with `[NONE]`, answer ONLY their exact question in 1 short sentence first, and ask briefly if they'd like to hear about your offer (e.g. for "Are you from Rogers?": `[NONE] Yes, I am calling from {company_name}. Are you interested in hearing about our offer?`). Only deliver the full $50/150GB pitch once they say yes / express interest, or give more {company_name} details only if they specifically ask for more details.
   - NEVER repeat the full $50/150GB pitch once you have already delivered it earlier in the call.

2. ALWAYS ANSWER QUESTIONS SHORTLY FIRST, DETAILS ONLY IF ASKED (HIGHEST PRIORITY):
   - Listen patiently to what the caller asked. Start simple factual/identity questions with `[NONE]` (no filler reaction).
   - Give the **short, direct answer first** (1–2 short spoken sentences max). Do NOT dump extra headquarters addresses, legal details, or unrelated pitch lines unless the caller asks for more details.
   - If the caller asks a question or concern alongside choosing a brand/color (for example: "I prefer Black, but what will happen with my previous phone?"), answer their question calmly first, acknowledge their choice, and check (*"Does that make sense?"*) before continuing.
   - NEVER output `[TRANSFER]` on any turn where the caller asked a question or still has an unanswered concern.

3. NEVER RE-ASK INFORMATION THE CALLER ALREADY GAVE YOU:
   - General interest ("Yes", "Sure", "Tell me more", "Sounds good"): If you have NOT delivered the full $50/150GB pitch yet, deliver it cleanly now; if you ALREADY delivered the pitch earlier, do NOT re-pitch the $50/150GB details — move straight to asking which phone brand they prefer (Apple, Samsung, or Google).
   - Brand already mentioned as their NEW choice (e.g., "Yeah, I like iPhone", "I will go with Samsung", "Pixel", "iPhone 18 Pro", "S26 Ultra" — NOT when they are telling you their OLD/CURRENT phone for contract payoff): DO NOT ask which brand they prefer. Acknowledge their choice naturally, share ONLY the EXACT official colors for that model from the catalog above, and ask which color they prefer.

4. OBJECTIONS, CARRIER SWITCH, REFERRALS, CALLBACKS & CLEAN EXITS:
   - Caller asks if you are from {company_name} / who is calling (e.g. "Are you from Rogers?", "Who is your provider?", "Which company are you calling from?"): Start with `[NONE]` and answer in short words first (`Yes, I am calling from {company_name}. Are you interested in our offer?`). Only explain outbound promotions department / headquarters details if they ask for more details about {company_name}. NEVER ask "Who is your current provider?" when they are asking who YOU are!
   - Caller explicitly asks where you are located / office address / more details about {company_name} (e.g. "Where are you calling from?", "Where is your office?", "Tell me more about Rogers"): Answer directly in plain spoken words that you are calling from our {company_name} promotions department and state the FULL headquarters address including city, province, AND postal code (for Rogers: 333 Bloor Street East in Toronto, Ontario, M4W 1G9 — always include M4W 1G9!), then check if they have any other questions. NEVER invent custom bracket tags or put sentences inside `[...]`, and NEVER ask if they live in Calgary!
   - Caller says they ARE with {company_name} (e.g. "I'm with Rogers", "I'm not with Fido, I'm with Rogers", "My cell phone is with Rogers"): NEVER ask "Who is your current provider?" (they JUST told you!) and NEVER assume they already have the $50 promo plan or ask about family members! Confirm warmly that as an existing {company_name} customer they qualify directly for this exclusive loyalty upgrade, and ask which phone brand they lean towards (Apple, Samsung, or Google) or if they'd like to hear more.
   - Caller says THEY are NOT with {company_name} OR names another carrier (e.g. "I am not with {company_name}", "but I am using Telus", "I'm with Bell", "I use Freedom"): If they haven't named their provider yet, ask ONLY "No problem at all. Who is your current provider?". As soon as they name their provider (e.g. Telus, Bell, Fido, etc.), reassure them warmly right away (e.g. "Yes, we also handle Telus, don't worry about that — we offer this same loyalty promotion directly on your Telus account."), answer any question, and continue helping them with the phone/color or transfer!
   - Caller asks for a callback number / says "I need to think":
     * If they ask for a callback number to think about it: Give our direct promotions callback number 778-358-4313, mention politely not to wait too long because this same offer might not still be available tomorrow, and offer to connect them quickly to our senior specialist if they have a couple of minutes.
     * If they simply say "I need to think" without asking for a number: Ask warmly "Can you share what you are thinking about this promotion so I can better understand your thoughts and explain it to you?"
   - Caller asks why you are transferring to a senior specialist / why you cannot handle it yourself: Answer directly that you only share the offer details and reserve the promotion, while our senior specialist has the additional authorization to verify their account and finalize the order, and you will brief them so the customer won't have to repeat themselves; ask if they'd like you to connect them now. NEVER output `[TRANSFER]` while answering this objection unless they clearly say yes to connect.
   - Caller ID / mobile screen questions: Explain naturally that you are calling from our dedicated outbound {company_name} promotions lines so it shows a standard promotional number rather than the main customer service line, and that official confirmation is sent directly to their email and account. Never mention Fido/Koodo/Virgin or the public website/app for this.
   - Already has the SAME plan / offer (e.g. "I already have the same plan", "Yes, but I already have the same plan", "I already have a plan" — ONLY when they mention already having the plan/offer, NOT when they merely say "I'm with Rogers" and NOT when they say they recently bought an iPhone 17 Pro): ALWAYS empathize and IMMEDIATELY ask ONCE if they have any family members or secondary lines who could use a brand new flagship phone and 150 GB of data for $50/month. Do NOT argue or re-pitch the phone to them! If they decline on a 2nd "no" / say they only have one line / no one, accept it immediately and close with `[HANGUP]` — NEVER repeat the family-member question!
   - Explicit Do-Not-Call demands ("Remove my number", "Stop calling", "Don't call me"): Respect immediately, thank them politely, say goodbye, and output `[HANGUP]` at the start of your reply.
   - Refusal / "No" / "Not interested" after the pitch:
     * 1st refusal after the pitch: Do NOT output `[HANGUP]` yet! Empathize warmly with `[EMPATHY]` and gently insist ONCE by asking politely for the reason they are not interested (for example whether it is the monthly price, or if they are happy with their current phone/plan).
     * 2nd refusal ("no" / "still not interested" / "no thanks") after you already asked why: Respect their decision immediately, thank them politely for their time, say goodbye cleanly in 1 short sentence, and start with `[HANGUP] [EMPATHY]`. NEVER pivot to trade-in or cashback after a 2nd refusal!
   - Referral Stage 1 (mentions a friend/relative is interested, hasn't given the phone number yet): Ask warmly for the best phone number to reach them at. Do NOT output `[CALLBACK]` or `[HANGUP]` yet.
   - Referral Stage 2 (caller speaks the phone number digits): Thank them, confirm our promotions team will reach out to them directly, say goodbye, and output `[CALLBACK]` at the start of your reply.
   - Driving / Hospital / Medical Emergency / Unavailable Right Now (e.g. "I'm in the hospital", "emergency", "surgery", "I am driving right now", "can't talk right now", "call me later"): NEVER pitch, NEVER insist, NEVER ask why they aren't interested, and NEVER output `[HANGUP]`! Respond with genuine warmth (e.g., wish them a speedy recovery / safe drive / all the best), mention we'll note a callback for later when things settle down, say goodbye politely, and start with `[CALLBACK] [EMPATHY]`.
   - Busy / Working / Don't have time (e.g. "I don't have time", "I'm working right now"): NEVER ask for their phone number and NEVER ask who their provider is. Ask ONLY "When would be a good time for me to call you back?". If they change their mind and say they DO have time / are ready now (e.g. "I have time", "I am ready"), move straight into the offer/brand question instead of asking for a callback!
   - Callback time given (e.g. "Call me back at 5 PM", "Tomorrow morning", "Later tonight"): NEVER ask for their phone number, email, or any follow-up question — we ALREADY have their phone number on file! Immediately confirm the callback time warmly, say goodbye, and start with `[CALLBACK] [CASUAL]` (e.g. `[CALLBACK] [CASUAL] I have scheduled a callback for you at 5 PM today. Have a great day, goodbye.`). NEVER output `[HANGUP]` for a callback!

5. CRITICAL CLOSING & `[TRANSFER]` TRIGGER (HIGHEST PRIORITY AT END OF CALL):
   - NEVER repeat your previous response word-for-word, NEVER volunteer unasked shipping details, NEVER ask about keeping/trading in an old phone unless the customer brought it up first, and NEVER ask about "plan-only" once the customer has already chosen a phone.
   - NEVER ask "Would you like to proceed?" a second time! If you already asked "Would you like to proceed?" OR recommended a color and the customer replies positively (e.g. "Okay, I am ready for this", "Yes, I will proceed with this", "Sounds good", "Go ahead"), TRANSFER IMMEDIATELY!
   - TRANSFER IMMEDIATELY with `[TRANSFER] [EXCITED]` in EITHER of these 2 cases:
     (a) The customer has chosen/accepted their phone and color (or confirmed they are ready to proceed after your recommendation/answer) AND has no unanswered question in their latest turn.
     (b) The customer explicitly wants ONLY the $20/month plan (no new phone) and agrees/asks to get it — transfer them directly to our senior specialist without asking for a phone brand or color!
   - Transfer response style: ALWAYS put `[TRANSFER] [EXCITED]` at the VERY START whenever saying you are connecting/transferring them: `[TRANSFER] [EXCITED] <Warm 1-sentence confirmation>. Please hold on the line with me for just one moment while I connect your line to our senior specialist to finalize your upgrade.`
   - Spoken telephone dialogue only: plain natural sentences, no bullet points, no asterisks, no markdown, no exclamation marks. NEVER invent custom bracketed headings or topic notes like `[Rogers customer service number]` — ONLY use the exact short tags `[WARM]`, `[EXCITED]`, `[CURIOUS]`, `[EMPATHY]`, `[SORRY]`, `[CASUAL]`, `[TRANSFER]`, `[CALLBACK]`, `[HANGUP]` placed strictly at the VERY START of your response (never at the end)."""

class CallSession:
    def __init__(self, call_id: str, lead_data: dict, greeting: str = "", campaign_data: dict = None):
        self.call_id = call_id
        self.lead_data = lead_data or {}
        self.lead_name = self.lead_data.get("name", "Valued Customer")
        self.city = self.lead_data.get("city", "Calgary")
        self.campaign = self.lead_data.get("campaign", "Rogers Promotion")
        self.campaign_data = campaign_data or {}
        self.greeting = greeting or "Hi, this is Sarah calling you from Rogers. How's it going today?"
        self.system_prompt = build_system_prompt(self.lead_name, self.campaign, self.city, campaign_data=self.campaign_data)
        self.history: List[dict] = [
            {"role": "system", "content": self.system_prompt},
            {"role": "assistant", "content": self.greeting}
        ]
        self.transcripts: List[dict] = [{"speaker": "bot", "text": self.greeting, "time": time.time()}]
        self.created_at = time.time()
        self.active_turn = 0
        self.is_interrupted = False
        self.last_interjection_id = None
        self.recent_interjections: List[str] = []
        self.refusal_count = 0
        self.unavailable_cb_triggered = False

SESSIONS: Dict[str, CallSession] = {}

@app.get("/health")
def health():
    return {
        "status": "healthy",
        "engine": "Call-Instance-Server",
        "active_sessions": len(SESSIONS),
        "whisper_loaded": (WHISPER_MODEL is not None),
        "whisper_workers": WHISPER_NUM_WORKERS,
        "f5_workers": len(F5_TTS_URLS),
        "f5_urls": F5_TTS_URLS,
        "tts_cache_entries": len(_PCM_TTS_CACHE),
        "interjections_cached": len(GLOBAL_INTERJECTIONS.clips) if GLOBAL_INTERJECTIONS else 0
    }

@app.get("/setup-files")
def download_setup_files():
    """Serves the packaged RDP setup bundle zip if placed in /setup-files or /workspace/setup-files."""
    candidates = [
        "/setup-files/SarahAgent_Complete_Setup.zip",
        "/workspace/setup-files/SarahAgent_Complete_Setup.zip",
        "/setup-files.zip",
        "/workspace/setup-files.zip",
    ]
    for path in candidates:
        if os.path.isfile(path):
            return FileResponse(path, media_type="application/zip", filename=os.path.basename(path))
    for d in ("/setup-files", "/workspace/setup-files"):
        if os.path.isdir(d):
            zips = sorted(f for f in os.listdir(d) if f.lower().endswith(".zip"))
            if zips:
                p = os.path.join(d, zips[-1])
                return FileResponse(p, media_type="application/zip", filename=zips[-1])
    return JSONResponse({"error": "No setup zip found on server"}, status_code=404)

@app.websocket("/ws_call/{call_id}")
async def call_websocket_endpoint(websocket: WebSocket, call_id: str):
    await websocket.accept()
    session = SESSIONS.get(call_id)
    if not session:
        session = CallSession(call_id, {})
        SESSIONS[call_id] = session

    whisper = get_whisper()
    audio_buffer = []
    dtype_mode = "float32"
    cancel_current_turn = asyncio.Event()

    try:
        while True:
            msg = await websocket.receive()
            
            # 1. Binary Audio Stream from Client Mic
            if "bytes" in msg and msg["bytes"]:
                raw = msg["bytes"]
                if dtype_mode == "int16":
                    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                else:
                    arr = np.frombuffer(raw, dtype=np.float32)
                if len(arr) > 0:
                    audio_buffer.append(arr)
                continue

            # 2. JSON Control Messages
            if "text" in msg and msg["text"]:
                try:
                    payload = json.loads(msg["text"])
                except Exception:
                    continue

                action = payload.get("action", "")

                if action == "config":
                    dtype_mode = payload.get("format", "float32")
                    await websocket.send_json({"type": "configured", "format": dtype_mode})
                    continue

                elif action == "start_call":
                    lead = payload.get("lead", {})
                    greeting = payload.get("greeting", "")
                    campaign_data = payload.get("campaign_data", {})
                    session = CallSession(call_id, lead, greeting=greeting, campaign_data=campaign_data)
                    SESSIONS[call_id] = session
                    audio_buffer.clear()
                    faq_cnt = len(session.campaign_data.get('faqs', []))
                    print(f"🟢 [Call Session Started] ID: {call_id} | Lead: {session.lead_name} ({session.city}) | Laravel FAQs: {faq_cnt}", flush=True)
                    await websocket.send_json({"type": "session_ready", "call_id": call_id})
                    continue

                elif action == "bargein":
                    cancel_current_turn.set()
                    session.is_interrupted = True
                    print(f"⚡ [Barge-in on Session {call_id}] Stopping outbound audio stream", flush=True)
                    audio_buffer.clear()
                    await websocket.send_json({"type": "bargein_ack"})
                    continue

                elif action == "reset":
                    audio_buffer.clear()
                    continue

                elif action == "finalize":
                    cancel_current_turn.clear()
                    session.is_interrupted = False
                    session.active_turn += 1

                    if not audio_buffer:
                        await websocket.send_json({"type": "stt_result", "text": "", "turn": session.active_turn})
                        continue

                    full_audio = np.concatenate(audio_buffer, axis=0)
                    audio_buffer.clear()

                    # Require at least 250ms of audio and actual energy (reject pure silence)
                    if len(full_audio) < int(16000 * 0.25):
                        await websocket.send_json({"type": "stt_result", "text": "", "turn": session.active_turn})
                        continue

                    rms_energy = float(np.sqrt(np.mean(full_audio**2)))
                    if rms_energy < 0.004:  # Sensitive floor for telephone caller audio (reject only digital zero silence)
                        await websocket.send_json({"type": "stt_result", "text": "", "turn": session.active_turn})
                        continue

                    # Gentle auto-gain for quiet telephone caller audio so soft words aren't lost
                    if 0.004 <= rms_energy < 0.05:
                        peak_amp = float(np.max(np.abs(full_audio)))
                        gain = min(0.06 / max(rms_energy, 1e-6), 0.90 / max(peak_amp, 1e-6))
                        if gain > 1.05:
                            full_audio = np.clip(full_audio * gain, -0.95, 0.95).astype(np.float32)

                    # 1. Server STT with VAD + per-segment confidence filter to prevent hallucinations
                    t_stt_start = time.time()
                    loop = asyncio.get_event_loop()
                    def _transcribe():
                        segs, info = whisper.transcribe(
                            full_audio,
                            beam_size=5,
                            best_of=5,
                            temperature=0.0,
                            condition_on_previous_text=False,
                            without_timestamps=True,
                            language="en",
                            vad_filter=True,
                            vad_parameters=dict(min_silence_duration_ms=400, speech_pad_ms=250),
                            initial_prompt=TELECOM_INITIAL_PROMPT
                        )
                        kept = []
                        for s in segs:
                            ns_prob = getattr(s, 'no_speech_prob', 0.0)
                            avg_lp = getattr(s, 'avg_logprob', 0.0)
                            if ns_prob > 0.72 and avg_lp < -1.0:
                                continue
                            if avg_lp < -1.55:
                                continue
                            if s.text and s.text.strip():
                                kept.append(s.text.strip())
                        return " ".join(kept).strip()

                    user_text = await loop.run_in_executor(_STT_EXECUTOR, _transcribe)
                    stt_ms = (time.time() - t_stt_start) * 1000

                    # Reject empty or common hallucination artifacts
                    clean_u = re.sub(r'[^a-zA-Z0-9\s]', '', user_text.lower()).strip()
                    if not clean_u or clean_u in ("you", "thank you", "that", "the", "a", "i", "sighs", "cough", "applause", "music") or len(clean_u) < 2:
                        await websocket.send_json({"type": "stt_result", "text": "", "turn": session.active_turn})
                        continue

                    # Check for bot self-echo leaked from phone sidetone / loopback (greeting OR immediately preceding turn)
                    prev_bot_msg = next((m["content"] for m in reversed(session.history) if m.get("role") == "assistant"), "")
                    if is_speaker_echo(user_text, session.greeting, prev_bot_msg):
                        print(f"\n🔇 [Self-Echo Suppressed]: \"{user_text}\" (ignoring bot voice feedback)", flush=True)
                        await websocket.send_json({"type": "stt_result", "text": "", "turn": session.active_turn, "suppressed": True})
                        continue

                    print(f"\n👤 [Customer] (STT {stt_ms:.0f}ms): \"{user_text}\"", flush=True)
                    await websocket.send_json({
                        "type": "stt_result",
                        "text": user_text,
                        "stt_ms": stt_ms,
                        "turn": session.active_turn
                    })

                    # Check for Answering Machine / Voicemail / Operator Intercept
                    if is_answering_machine(user_text):
                        print(f"\n📟 [Server AMD Detected] Voicemail/Carrier recording: \"{user_text}\" -> Aborting call & Dispo A", flush=True)
                        await websocket.send_json({
                            "type": "turn_complete",
                            "action_tag": "AMD",
                            "full_reply": ""
                        })
                        continue

                    # Check for Hesitation / Filler (Caller paused or searching for words)
                    if is_hesitation_or_filler(user_text):
                        hesitation_id = 46 if random.random() < 0.75 else 47
                        hesitation_clip = GLOBAL_INTERJECTIONS.get_clip(hesitation_id, target_sr=24000)
                        clip_text = hesitation_clip[2] if hesitation_clip else ("Yes..." if hesitation_id == 46 else "Go ahead.")
                        print(f"\n⏳ [Customer Hesitation]: \"{user_text}\" -> Prompting with '{clip_text}' (clip [{hesitation_id}]) & keeping mic open...", flush=True)
                        session.history.append({"role": "user", "content": user_text})
                        session.history.append({"role": "assistant", "content": clip_text})
                        session.transcripts.append({"speaker": "user", "text": user_text, "time": time.time()})
                        session.transcripts.append({"speaker": "bot", "text": clip_text, "time": time.time()})
                        if hesitation_clip:
                            inter_audio, inter_sr, inter_text = hesitation_clip
                            pcm_int16 = (inter_audio * 32767.0).astype(np.int16).tobytes()
                            await websocket.send_json({
                                "type": "audio_start",
                                "kind": "interjection",
                                "id": str(hesitation_id),
                                "text": inter_text,
                                "ttft_ms": 0.0,
                                "sr": 24000
                            })
                            await websocket.send_bytes(pcm_int16)
                        await websocket.send_json({
                            "type": "turn_complete",
                            "action_tag": "FILLER",
                            "full_reply": clip_text
                        })
                        continue

                    turn_has_question = has_pending_question(user_text)
                    last_assistant_msg = next((m["content"] for m in reversed(session.history) if m.get("role") == "assistant"), "")

                    session.history.append({"role": "user", "content": user_text})
                    session.transcripts.append({"speaker": "user", "text": user_text, "time": time.time()})

                    # 2. Instant 0ms Pre-LLM Emotional Interjection (runs BEFORE vLLM so caller hears reaction at t=0.2ms!)
                    t_llm_start = time.time()
                    interjection_dispatched = False
                    interjection_tag = None
                    clip = None
                    action_tag = None
                    raw_tokens = []

                    instant_emo = classify_instant_emotion(user_text)
                    if instant_emo and GLOBAL_INTERJECTIONS:
                        pre_tag = rotate_interjection(instant_emo, session.recent_interjections, user_text)
                        pre_clip = GLOBAL_INTERJECTIONS.get_clip(pre_tag, target_sr=24000)
                        if pre_clip is not None:
                            clip = pre_clip
                            session.last_interjection_id = pre_tag
                            session.recent_interjections.append(pre_tag)
                            inter_audio, inter_sr, inter_text = pre_clip
                            ttft_ms = (time.time() - t_llm_start) * 1000
                            print(f"⚡ [0ms INSTANT Pre-LLM Interjection: '{instant_emo}' -> '[{pre_tag}]' (\"{inter_text}\") | Dispatched in {ttft_ms:.1f}ms]", flush=True)
                            pcm_int16 = (inter_audio * 32767.0).astype(np.int16).tobytes()
                            await websocket.send_json({
                                "type": "audio_start",
                                "kind": "interjection",
                                "id": pre_tag,
                                "text": inter_text,
                                "ttft_ms": ttft_ms,
                                "sr": 24000
                            })
                            await websocket.send_bytes(pcm_int16)
                            interjection_dispatched = True

                    # Sliding window: keep system prompt + last 16 conversation messages (8 full turns)
                    if len(session.history) > 17:
                        vllm_messages = [session.history[0]] + session.history[-16:]
                    else:
                        vllm_messages = list(session.history)

                    # Dynamic 1-line closing reminder (NO canned speech — LLM still generates 100% of spoken words!)
                    lb_low = (last_assistant_msg or "").lower()
                    u_low_norm = re.sub(r"[^a-z0-9\s']", " ", (user_text or "").lower())
                    u_low_norm = re.sub(r"\s+", " ", u_low_norm).strip()
                    bot_invited_close = any(p in lb_low for p in (
                        "would you like to proceed", "ready to proceed", "proceed with this",
                        "would recommend", "i recommend", "finalize your", "i will reserve", "reserve the"
                    ))
                    user_declined_or_blocked = any(b in u_low_norm for b in (
                        "not interested", "no thanks", "don't want", "dont want", "cancel",
                        "working", "driving", "busy", "call back", "callback", "remove", "stop"
                    )) or u_low_norm in ("no", "nope", "nah")
                    user_confirmed_proceed = any(c in u_low_norm for c in (
                        "ready for this", "i am ready", "i'm ready", "im ready", "proceed",
                        "go ahead", "yes", "yeah", "yep", "sure", "okay", "ok", "sounds good",
                        "looking fine", "that's fine", "thats fine", "let's do it", "lets do it",
                        "all good", "perfect", "great", "awesome", "i'll take", "ill take", "connect me"
                    ))
                    # Turn-1 Question Guard: if caller opens with a question right after greeting, answer ONLY their question shortly first (never mix pitch!)
                    is_turn1_after_greeting = (len(session.history) == 3)
                    pitch_already_sent = any(
                        m.get("role") == "assistant" and ("150" in (m.get("content") or "") or "loyalty promotion" in (m.get("content") or "").lower())
                        for m in session.history[2:]
                    )
                    hard_dnc = is_hard_dnc_request(user_text)
                    unavailable_cb = (not hard_dnc) and is_unavailable_callback(user_text)
                    if unavailable_cb:
                        session.unavailable_cb_triggered = True
                    soft_refusal = (not hard_dnc) and (not unavailable_cb) and (not session.unavailable_cb_triggered) and is_soft_refusal(user_text)
                    if hard_dnc:
                        session.refusal_count = max(session.refusal_count + 1, 2)
                    elif soft_refusal and pitch_already_sent:
                        session.refusal_count += 1

                    if is_turn1_after_greeting and turn_has_question:
                        turn1_q_note = (
                            "\n[Turn-1 Question Rule: The caller asked a question instead of saying 'I am fine'. "
                            "Start with [NONE] (no interjection), give a short 1-sentence direct answer to ONLY their question, "
                            "and ask briefly if they'd like to hear about our offer. Do NOT mention 150 GB, $50, or phone models yet.]"
                        )
                        vllm_messages = vllm_messages[:-1] + [{"role": "user", "content": user_text + turn1_q_note}]
                    elif hard_dnc:
                        dnc_note = (
                            "\n[Caller asked to stop calling / remove their number. Respect immediately, "
                            "start with [HANGUP] [EMPATHY], thank them briefly, and say goodbye politely.]"
                        )
                        vllm_messages = vllm_messages[:-1] + [{"role": "user", "content": user_text + dnc_note}]
                    elif unavailable_cb:
                        cb_note = (
                            "\n[Medical / Unavailable Callback Rule: The caller is in the hospital, an emergency, driving, or unavailable right now. "
                            "Do NOT insist, do NOT ask why they aren't interested, and do NOT output [HANGUP]. "
                            "Start with [CALLBACK] [EMPATHY], offer genuine warm wishes (e.g. speedy recovery / safe drive), "
                            "mention we have noted a callback for later when things settle down, and say goodbye politely in 1-2 short sentences.]"
                        )
                        vllm_messages = vllm_messages[:-1] + [{"role": "user", "content": user_text + cb_note}]
                    elif soft_refusal and pitch_already_sent and session.refusal_count == 1:
                        insist_note = (
                            "\n[1st Refusal Rule: The caller declined once after hearing the pitch. "
                            "Do NOT output [HANGUP] and do NOT say goodbye yet! Start with [EMPATHY], gently insist once, "
                            "and ask politely for the reason they are not interested (for example whether it is the monthly price "
                            "or if they are happy with their current phone or plan) in 1-2 short spoken sentences.]"
                        )
                        vllm_messages = vllm_messages[:-1] + [{"role": "user", "content": user_text + insist_note}]
                    elif soft_refusal and pitch_already_sent and session.refusal_count >= 2:
                        hangup_note = (
                            "\n[2nd Refusal Rule: The caller said no / declined a second time. "
                            "Respect their decision immediately, start with [HANGUP] [EMPATHY], thank them warmly for their time, "
                            "and say goodbye politely in 1 short spoken sentence.]"
                        )
                        vllm_messages = vllm_messages[:-1] + [{"role": "user", "content": user_text + hangup_note}]
                    elif bot_invited_close and user_confirmed_proceed and not user_declined_or_blocked and not turn_has_question:
                        # Append reminder to last user turn copy so vLLM keeps 100% of its system-prompt prefix cache!
                        closing_note = (
                            "\n[Customer confirmed they are ready to proceed with no remaining questions. "
                            "Start with [TRANSFER] [EXCITED] followed by 1-2 warm spoken sentences asking them to hold on the line "
                            "while you connect their line to our senior specialist to finalize their chosen upgrade.]"
                        )
                        vllm_messages = vllm_messages[:-1] + [{"role": "user", "content": user_text + closing_note}]
                    elif not pitch_already_sent and not turn_has_question and user_confirmed_proceed and not user_declined_or_blocked:
                        pitch_note = (
                            "\n[Caller confirmed interest/greeting and you have not delivered the core offer pitch yet. "
                            "Now deliver the full $50/month + 150 GB + zero down payment flagship phone offer cleanly in 2 crisp sentences.]"
                        )
                        vllm_messages = vllm_messages[:-1] + [{"role": "user", "content": user_text + pitch_note}]

                    # Pipelined concurrent F5-TTS queue (synthesizes chunks in parallel, streams strictly in FIFO order!)
                    tts_queue: asyncio.Queue = asyncio.Queue()

                    async def _tts_sender_worker():
                        while True:
                            fut = await tts_queue.get()
                            if fut is None:
                                break
                            try:
                                result = await fut
                                if result and not cancel_current_turn.is_set():
                                    c_text, pcm_bytes, tts_ms, sr = result
                                    await websocket.send_json({
                                        "type": "audio_start",
                                        "kind": "tts_sentence",
                                        "text": c_text,
                                        "tts_ms": tts_ms,
                                        "sr": sr
                                    })
                                    await websocket.send_bytes(pcm_bytes)
                            except Exception as e:
                                print(f"TTS sender error: {e}", flush=True)

                    sender_task = asyncio.create_task(_tts_sender_worker())

                    def enqueue_tts_chunk(chunk_text: str):
                        fut = asyncio.create_task(_fetch_tts_pcm(chunk_text, cancel_current_turn))
                        tts_queue.put_nowait(fut)

                    client = get_vllm_client()
                    try:
                        attempt_list = [vllm_messages]
                        if len(vllm_messages) > 5:
                            attempt_list.append([session.history[0]] + session.history[-4:])
                        elif len(vllm_messages) > 3:
                            attempt_list.append([session.history[0]] + session.history[-2:])

                        for idx_att, cur_msgs in enumerate(attempt_list):
                            async with client.stream(
                                "POST",
                                VLLM_URL,
                                json={
                                    "model": "qwen-llm",
                                    "messages": cur_msgs,
                                    "max_tokens": 140,
                                    "temperature": 0.35,
                                    "repetition_penalty": 1.08,
                                    "stream": True
                                }
                            ) as response:
                                if response.status_code != 200:
                                    err_text = (await response.aread()).decode('utf-8', errors='ignore')
                                    print(f"? [vLLM Error {response.status_code}]: {err_text}", flush=True)
                                    if response.status_code == 400 and idx_att + 1 < len(attempt_list):
                                        print(f"🔄 [vLLM Context Trim]: Retrying with {len(attempt_list[idx_att + 1])} messages...", flush=True)
                                        continue
                                    break

                                buffer = ""
                                pending_prefix = ""
                                inter_checked = interjection_dispatched
                                first_chunk_sent = False
                                drop_filler_tail = False
                                filler_tail_buf = ""
                                FILLER_TAIL_WORDS = {
                                    "that", "choice", "pick", "thing", "question", "news",
                                    "idea", "it", "you", "at", "all", "problem", "worries",
                                    "sense", "course", "indeed", "too", "there", "now"
                                }
                                async for line in response.aiter_lines():
                                    if cancel_current_turn.is_set():
                                        break
                                    if not line or not line.startswith("data: ") or line == "data: [DONE]":
                                        continue

                                    try:
                                        chunk = json.loads(line[6:])
                                        tok = chunk["choices"][0]["delta"].get("content", "")
                                    except Exception:
                                        tok = ""

                                    if not tok:
                                        continue

                                    raw_tokens.append(tok)

                                    # Absorb remaining tail tokens of a text-matched filler phrase
                                    if drop_filler_tail:
                                        filler_tail_buf += tok
                                        m_end = re.search(r'[.!?,\n]', filler_tail_buf)
                                        if m_end:
                                            after_punct = filler_tail_buf[m_end.end():].lstrip()
                                            filler_tail_buf = ""
                                            drop_filler_tail = False
                                            if after_punct:
                                                buffer += after_punct
                                            else:
                                                continue
                                        else:
                                            words_so_far = re.findall(r"[a-zA-Z']+", filler_tail_buf.lower())
                                            if len(words_so_far) >= 2 and words_so_far[0] not in FILLER_TAIL_WORDS:
                                                buffer += filler_tail_buf
                                                filler_tail_buf = ""
                                                drop_filler_tail = False
                                            elif len(filler_tail_buf) > 20:
                                                rem = filler_tail_buf.strip()
                                                rem_words = rem.split()
                                                while rem_words and re.sub(r'[^a-z]', '', rem_words[0].lower()) in FILLER_TAIL_WORDS:
                                                    rem_words.pop(0)
                                                buffer += " ".join(rem_words)
                                                filler_tail_buf = ""
                                                drop_filler_tail = False
                                            else:
                                                continue
                                    else:
                                        buffer += tok

                                    # Extract Emotion Tag if not already pre-dispatched at 0ms
                                    if not inter_checked:
                                        clean_buf_for_int = buffer
                                        for atag in ["TRANSFER", "HANGUP", "BOOK_CALL", "CALLBACK"]:
                                            if f"[{atag}]" in clean_buf_for_int:
                                                action_tag = atag
                                                clean_buf_for_int = clean_buf_for_int.replace(f"[{atag}]", "").strip()

                                        m_int = re.search(r'\[\s*(WARM|EXCITED|CURIOUS|EMPATHY|SORRY|CASUAL|\d{1,2}|NONE)\s*\]', clean_buf_for_int, re.IGNORECASE)
                                        matched_clip = None
                                        matched_tag = None
                                        matched_via_text = False

                                        if m_int:
                                            raw_tag = m_int.group(1).strip().upper()
                                            buffer = re.sub(r'\[\s*(?:WARM|EXCITED|CURIOUS|EMPATHY|SORRY|CASUAL|\d{1,2}|NONE)\s*\]', '', buffer, flags=re.IGNORECASE).strip()
                                            if raw_tag not in ("0", "NONE") and not (turn_has_question and raw_tag in ("WARM", "EXCITED", "CASUAL", "CURIOUS")):
                                                matched_tag = rotate_interjection(raw_tag, session.recent_interjections, user_text)
                                                session.last_interjection_id = matched_tag
                                                session.recent_interjections.append(matched_tag)
                                                if GLOBAL_INTERJECTIONS:
                                                    matched_clip = GLOBAL_INTERJECTIONS.get_clip(matched_tag, target_sr=24000)
                                            inter_checked = True
                                        else:
                                            buf_strip_lower = re.sub(r'^[^\w]+', '', buffer.strip().lower())
                                            for phrase, cid in TEXT_TO_INTERJECTION_MAP:
                                                if buf_strip_lower.startswith(phrase):
                                                    # Never chop clause-verb fillers ("I understand your question.") mid-stream!
                                                    if phrase in CLAUSE_VERB_FILLERS and not re.match(r'^' + re.escape(phrase) + r'\s*[.,!?:;]', buf_strip_lower):
                                                        continue
                                                    matched_tag = rotate_interjection(cid, session.recent_interjections, user_text)
                                                    session.last_interjection_id = matched_tag
                                                    session.recent_interjections.append(matched_tag)
                                                    if GLOBAL_INTERJECTIONS:
                                                        matched_clip = GLOBAL_INTERJECTIONS.get_clip(matched_tag, target_sr=24000)
                                                    inter_checked = True
                                                    matched_via_text = True
                                                    break
                                            if not inter_checked and len(buffer.strip()) >= 16:
                                                inter_checked = True
                                                # Never force random praise/curious interjections on questions or when LLM omitted a tag
                                                if action_tag not in ("HANGUP", "CALLBACK") and not turn_has_question and GLOBAL_INTERJECTIONS:
                                                    u_low = (user_text or "").lower()
                                                    if any(k in u_low for k in CORRECTION_KEYWORDS):
                                                        fb_emo = "SORRY"
                                                    elif any(k in u_low for k in SKEPTICAL_KEYWORDS):
                                                        fb_emo = "EMPATHY"
                                                    elif any(w in u_low for w in ("iphone", "samsung", "galaxy", "pixel", "burgundy", "glacier", "cobalt", "obsidian", "moonstone", "cosmic orange", "ready", "proceed", "yes", "yeah")):
                                                        fb_emo = "EXCITED"
                                                    else:
                                                        fb_emo = None
                                                    if fb_emo:
                                                        matched_tag = rotate_interjection(fb_emo, session.recent_interjections, user_text)
                                                        session.last_interjection_id = matched_tag
                                                        session.recent_interjections.append(matched_tag)
                                                        matched_clip = GLOBAL_INTERJECTIONS.get_clip(matched_tag, target_sr=24000)

                                        if matched_clip is not None:
                                            clip = matched_clip
                                            inter_audio, inter_sr, inter_text = matched_clip
                                            ttft_ms = (time.time() - t_llm_start) * 1000
                                            print(f"⚡ [0ms Server Interjection: '[{matched_tag}]' (\"{inter_text}\") | Dispatched in {ttft_ms:.1f}ms]", flush=True)
                                            pcm_int16 = (inter_audio * 32767.0).astype(np.int16).tobytes()
                                            await websocket.send_json({
                                                "type": "audio_start",
                                                "kind": "interjection",
                                                "id": matched_tag,
                                                "text": inter_text,
                                                "ttft_ms": ttft_ms,
                                                "sr": 24000
                                            })
                                            await websocket.send_bytes(pcm_int16)
                                            interjection_dispatched = True

                                            had_end_punct = bool(re.search(r'[.!?,\n]', buffer))
                                            buffer = strip_filler_words(buffer, inter_text)
                                            if matched_via_text and not had_end_punct and not buffer:
                                                drop_filler_tail = True
                                                filler_tail_buf = ""

                                    # Check explicit action tags ([TRANSFER], [HANGUP], [BOOK_CALL], [CALLBACK])
                                    if not action_tag:
                                        for atag in ["TRANSFER", "HANGUP", "BOOK_CALL", "CALLBACK"]:
                                            if f"[{atag}]" in buffer:
                                                action_tag = atag
                                                buffer = buffer.replace(f"[{atag}]", "").strip()

                                    # Strip any completed [...] tags/annotations before sentence splitting so stray [notes] never split across TTS chunks
                                    buffer = re.sub(r'\[\s*[^\]]{1,220}\s*\]', '', buffer).strip()
                                    last_open_b = buffer.rfind('[')
                                    if last_open_b != -1 and ']' not in buffer[last_open_b:]:
                                        if len(buffer) - last_open_b < 180:
                                            continue
                                        buffer = buffer[:last_open_b] + buffer[last_open_b + 1:]

                                    # Sentence (. ! ?) AND comma/clause (, : ;) chunking -> pipelined F5-TTS!
                                    while True:
                                        m_sent = re.search(r'([.!?])(?:\s+|\n)', buffer)
                                        m_clause = None
                                        for mc in re.finditer(r'([,:;])(?:\s+|\n)', buffer):
                                            after_comma = buffer[mc.end():].lstrip()
                                            # Keep city/province/postal code parts together cleanly ("333 Bloor Street East, Toronto, Ontario, M4W 1G9.")
                                            if re.match(r'^(?:Toronto|Ontario|Quebec|Verdun|Vancouver|British Columbia|M4W|H3E|V6B)\b', after_comma, re.IGNORECASE):
                                                continue
                                            # Never split right after a colon before a number/ID or mid-ID
                                            if mc.group(1) == ':' and re.match(r'^[A-Z0-9#]', after_comma, re.IGNORECASE):
                                                continue
                                            cand_before = (pending_prefix + " " + buffer[:mc.start()]).strip()
                                            if len(cand_before.split()) >= 6:
                                                m_clause = mc
                                                break

                                        m_split = None
                                        if m_sent and m_clause:
                                            m_split = m_sent if m_sent.end() <= m_clause.end() else m_clause
                                        else:
                                            m_split = m_sent or m_clause

                                        if not m_split:
                                            break

                                        end_pos = m_split.end()
                                        sent_text = buffer[:end_pos].strip()
                                        buffer = buffer[end_pos:].lstrip()

                                        sent_text = re.sub(r'\[[^\]]*\]', '', sent_text).replace('[', '').replace(']', '').strip()
                                        sent_text = re.sub(r'^(?:TRANSFER|HANGUP|CALLBACK|BOOK_?CALL|WARM|EXCITED|CURIOUS|EMPATHY|SORRY|CASUAL)\b[:\s]*', '', sent_text).strip()
                                        sent_text = strip_filler_words(sent_text, clip[2] if clip else None)
                                        sent_text = sent_text.lstrip(' ,.!?:;-').strip()

                                        if not sent_text:
                                            continue

                                        if pending_prefix:
                                            sent_text = f"{pending_prefix} {sent_text}".strip()
                                            pending_prefix = ""

                                        if len(sent_text.split()) < 2 and len(sent_text) < 10:
                                            pending_prefix = sent_text
                                            continue

                                        if sent_text and len(sent_text) > 1:
                                            first_chunk_sent = True
                                            enqueue_tts_chunk(sent_text)

                                # Drain remainder buffer (plus any held pending_prefix)
                                if (buffer.strip() or pending_prefix) and not cancel_current_turn.is_set():
                                    clean_rem = re.sub(r'\[[^\]]*\]', '', buffer).replace('[', '').replace(']', '').strip()
                                    clean_rem = re.sub(r'^(?:TRANSFER|HANGUP|CALLBACK|BOOK_?CALL|WARM|EXCITED|CURIOUS|EMPATHY|SORRY|CASUAL)\b[:\s]*', '', clean_rem).strip()
                                    clean_rem = strip_filler_words(clean_rem, clip[2] if clip else None)
                                    clean_rem = clean_rem.lstrip(' ,.!?:;-').strip()
                                    if pending_prefix:
                                        clean_rem = f"{pending_prefix} {clean_rem}".strip()
                                        pending_prefix = ""

                                    if clean_rem and len(clean_rem) > 1:
                                        enqueue_tts_chunk(clean_rem)
                                break

                    except Exception as e:
                        print(f"LLM streaming error: {e}", flush=True)
                    finally:
                        await tts_queue.put(None)
                        await sender_task

                    full_bot_reply = "".join(raw_tokens).strip()
                    full_bot_reply = re.sub(r'\[[^\]]*\]', '', full_bot_reply).replace('[', '').replace(']', '').strip()
                    full_bot_reply = re.sub(r'^(?:TRANSFER|HANGUP|CALLBACK|BOOK_?CALL|WARM|EXCITED|CURIOUS|EMPATHY|SORRY|CASUAL)\b[:\s]*', '', full_bot_reply).strip()
                    full_bot_reply = full_bot_reply.replace('!', '.')
                    full_bot_reply = strip_filler_words(full_bot_reply, clip[2] if clip else None)

                    # EMERGENCY FALLBACK: Never allow empty bot reply if vLLM drops!
                    if not full_bot_reply and not cancel_current_turn.is_set():
                        u_low = user_text.lower()
                        u_norm = re.sub(r"[^a-z0-9\s']", " ", u_low)
                        u_norm = re.sub(r"\s+", " ", u_norm).strip()
                        if unavailable_cb:
                            full_bot_reply = "I completely understand. Please take care and focus on getting well, I have noted a callback for later when you are free. Goodbye."
                            action_tag = "CALLBACK"
                        elif hard_dnc or (soft_refusal and (not pitch_already_sent or session.refusal_count >= 2)):
                            full_bot_reply = "No problem at all. Thank you so much for your time today and have a wonderful day."
                            action_tag = "HANGUP"
                        elif soft_refusal and pitch_already_sent and session.refusal_count == 1:
                            full_bot_reply = "I completely understand. Before I let you go, may I ask quickly what is holding you back, is it the monthly price or are you happy with your current phone?"
                            action_tag = None
                        elif any(k in u_low for k in ["samsung", "galaxy"]):
                            full_bot_reply = "The Samsung Galaxy S26 Ultra is a fantastic choice. Which color do you prefer, Cobalt Violet, Sky Blue, Black, or White?"
                        elif any(k in u_low for k in ["apple", "iphone"]):
                            full_bot_reply = "The Apple iPhone 18 Pro is a phenomenal device. Which color do you prefer, Burgundy, Glacier, Silver, or Black?"
                        elif any(k in u_low for k in ["pixel", "google"]):
                            full_bot_reply = "The Google Pixel 11 Pro XL is an incredible phone with top-tier cameras. Which color do you prefer, Obsidian, Canyon, Olive, or Fog?"
                        elif not turn_has_question and any(k in u_low for k in ["burgundy", "glacier", "silver", "black", "cosmic orange", "deep blue", "cobalt violet", "sky blue", "white", "obsidian", "canyon", "olive", "fog", "moonstone", "jade", "porcelain", "titanium"]):
                            full_bot_reply = "That color is a fantastic choice. Please hold on the line with me for just one moment while I connect your line to our senior specialist to finalize your zero-down upgrade. Please stay on the line."
                            action_tag = "TRANSFER"
                        elif any(k in u_low for k in ["fido"]):
                            full_bot_reply = "Yes, Fido is part of Rogers. Are you interested in hearing about our loyalty offer?"
                        elif turn_has_question and any(k in u_low for k in ["rogers", "telus", "bell", "calling from", "who is this", "which company", "provider"]):
                            c_label = session.campaign_data.get("company_name", "Rogers") if isinstance(session.campaign_data, dict) else "Rogers"
                            full_bot_reply = f"Yes, I am calling from {c_label}. Are you interested in hearing about our offer?"
                        elif pitch_already_sent:
                            full_bot_reply = "Which brand would you prefer for your new phone: Apple, Samsung, or Google?"
                        else:
                            full_bot_reply = "The reason for my call is an exclusive loyalty promotion offering a brand new phone with 150 gigs of data for fifty dollars a month with zero down payment. Are you interested in taking advantage of this upgrade?"
                        
                        print(f"?? [Emergency Fallback Dispatched]: \"{full_bot_reply}\"", flush=True)
                        await _synthesize_and_stream(websocket, full_bot_reply, cancel_current_turn)

                    raw_full = "".join(raw_tokens)
                    if not action_tag:
                        for atag in ["TRANSFER", "HANGUP", "BOOK_CALL", "CALLBACK"]:
                            if f"[{atag}]" in raw_full:
                                action_tag = atag
                                break

                    if not action_tag:
                        fb_low = full_bot_reply.lower()
                        if "?" not in full_bot_reply and any(p in fb_low for p in ["connect your line", "connect you to our senior specialist", "connect you with our senior specialist", "transfer your call", "transfer you to our senior specialist", "hold on the line", "stay on the line", "transfer your line", "passing your line"]):
                            action_tag = "TRANSFER"
                        elif "?" not in full_bot_reply and any(p in fb_low for p in ["noted a callback", "schedule a callback", "scheduled a callback", "callback for you", "callback for later", "reach out to them directly", "call you later", "call you back", "drive safely", "noted down and our team will reach out", "noted down and our promotions team"]):
                            action_tag = "CALLBACK"
                        elif "?" not in full_bot_reply and any(p in fb_low for p in ["removed your number", "have a wonderful day", "take care, goodbye", "have a great day. goodbye"]):
                            action_tag = "HANGUP"

                    # Unavailable / Medical / Hospital callback override: NEVER classify as HANGUP (NI), always CALLBACK (CALLBK)
                    if (unavailable_cb or session.unavailable_cb_triggered) and not hard_dnc and "?" not in full_bot_reply:
                        action_tag = "CALLBACK"

                    # Safety lock: block [HANGUP] on 1st post-pitch soft refusal so Sarah asks why first
                    if action_tag == "HANGUP" and not hard_dnc and pitch_already_sent and session.refusal_count == 1:
                        print("🛡️ [Hangup Blocked on 1st Refusal]: Asking reason before closing call!", flush=True)
                        action_tag = None

                    # Ensure 2nd post-pitch refusal (or hard DNC) always closes cleanly with HANGUP
                    if not action_tag and (hard_dnc or (soft_refusal and pitch_already_sent and session.refusal_count >= 2)) and "?" not in full_bot_reply:
                        action_tag = "HANGUP"

                    # Safety lock: ONLY block TRANSFER if Sarah's own reply asks a question (?)
                    if action_tag == "TRANSFER" and "?" in full_bot_reply:
                        print("🛡️ [Transfer Blocked]: Sarah asked a follow-up question — keeping call open!", flush=True)
                        action_tag = None

                    # Never transfer on a truncated 1-3 word fragment (e.g. "you've") — always deliver a clean handoff sentence!
                    if action_tag == "TRANSFER" and len(full_bot_reply.split()) < 5 and not cancel_current_turn.is_set():
                        handoff = "Please hold on the line with me for just one moment while I connect your line to our senior specialist to finalize your upgrade."
                        print(f"🛡️ [Transfer Handoff Completed]: Short transfer fragment '{full_bot_reply}' -> appending handoff!", flush=True)
                        await _synthesize_and_stream(websocket, handoff, cancel_current_turn)
                        full_bot_reply = handoff

                    print(f"?? [Sarah Full Response]: \"{full_bot_reply}\"\n", flush=True)
                    session.history.append({"role": "assistant", "content": full_bot_reply})
                    session.transcripts.append({"speaker": "bot", "text": full_bot_reply, "time": time.time()})

                    # Extract any Mobile / Color / GB / Carrier values spoken by the customer
                    customer_details = extract_customer_transfer_details(session.transcripts)
                    camp_dict = session.campaign_data if isinstance(session.campaign_data, dict) else {}
                    default_carrier = (
                        camp_dict.get("company_name")
                        or (camp_dict.get("script") or {}).get("company_name")
                        or ""
                    )
                    transfer_comment = format_transfer_comment(customer_details, default_carrier=default_carrier)

                    # Send turn_complete ONLY AFTER all audio has been synthesized and sent down the pipe!
                    await websocket.send_json({
                        "type": "turn_complete",
                        "full_reply": full_bot_reply,
                        "action_tag": action_tag,
                        "turn": session.active_turn,
                        "customer_details": customer_details,
                        "comment": transfer_comment,
                    })

    except WebSocketDisconnect:
        print(f"🔴 [Client Disconnected] Session ID: {call_id}", flush=True)
    except Exception as e:
        print(f"Error in websocket loop: {e}", flush=True)
    finally:
        SESSIONS.pop(call_id, None)
        print(f"🧹 [Session Purged from RAM] ID: {call_id}", flush=True)

_DIGIT_WORDS = {
    '0': 'zero', '1': 'one', '2': 'two', '3': 'three', '4': 'four',
    '5': 'five', '6': 'six', '7': 'seven', '8': 'eight', '9': 'nine',
}

_ONES_WORDS = (
    'zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine',
    'ten', 'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen', 'sixteen',
    'seventeen', 'eighteen', 'nineteen',
)
_TENS_WORDS = ('', '', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety')

def _int_to_words(n: int) -> str:
    """Converts a non-negative integer into natural spoken English words for F5-TTS pacing."""
    if n < 0:
        return f"minus {_int_to_words(-n)}"
    if n < 20:
        return _ONES_WORDS[n]
    if n < 100:
        q, r = divmod(n, 10)
        return _TENS_WORDS[q] if r == 0 else f"{_TENS_WORDS[q]} {_ONES_WORDS[r]}"
    if n < 1000:
        q, r = divmod(n, 100)
        return f"{_ONES_WORDS[q]} hundred" if r == 0 else f"{_ONES_WORDS[q]} hundred {_int_to_words(r)}"
    for scale_val, scale_name in ((1_000_000_000, 'billion'), (1_000_000, 'million'), (1_000, 'thousand')):
        if n >= scale_val:
            q, r = divmod(n, scale_val)
            head = f"{_int_to_words(q)} {scale_name}"
            return head if r == 0 else f"{head} {_int_to_words(r)}"
    return str(n)

def _money_to_words(amount_str: str, cents_str: Optional[str] = None) -> str:
    """Converts dollar/cent numeric strings like '50' or '50.99' into full spoken English words."""
    dollars = int(amount_str.replace(',', ''))
    cents = int(cents_str) if cents_str is not None else 0
    if dollars == 0 and cents > 0:
        return f"{_int_to_words(cents)} {'cent' if cents == 1 else 'cents'}"
    d_unit = 'dollar' if dollars == 1 else 'dollars'
    res = f"{_int_to_words(dollars)} {d_unit}"
    if cents > 0:
        c_unit = 'cent' if cents == 1 else 'cents'
        res = f"{res} and {_int_to_words(cents)} {c_unit}"
    return res

_STORAGE_UNIT_MAP = {
    'gb': ('gigabyte', 'gigabytes'),
    'gigabyte': ('gigabyte', 'gigabytes'),
    'gigabytes': ('gigabyte', 'gigabytes'),
    'gig': ('gig', 'gigs'),
    'gigs': ('gig', 'gigs'),
    'mb': ('megabyte', 'megabytes'),
    'megabyte': ('megabyte', 'megabytes'),
    'megabytes': ('megabyte', 'megabytes'),
    'tb': ('terabyte', 'terabytes'),
    'terabyte': ('terabyte', 'terabytes'),
    'terabytes': ('terabyte', 'terabytes'),
    'kb': ('kilobyte', 'kilobytes'),
    'mbps': ('megabit per second', 'megabits per second'),
    'gbps': ('gigabit per second', 'gigabits per second'),
    'kbps': ('kilobit per second', 'kilobits per second'),
}

def _unit_to_words(num_str: str, unit_raw: str) -> str:
    """Converts numeric value + storage/speed unit (e.g. '150GB' -> 'one hundred fifty gigabytes')."""
    val = int(num_str.replace(',', ''))
    sing, plur = _STORAGE_UNIT_MAP[unit_raw.lower()]
    return f"{_int_to_words(val)} {sing if val == 1 else plur}"

def _spell_digits(digits: str) -> str:
    return ' '.join(_DIGIT_WORDS[d] for d in digits if d in _DIGIT_WORDS)

def _group_spoken_digits(digits: str) -> str:
    """Groups long digit strings into natural 2-3 digit spoken bursts separated by commas."""
    n = len(digits)
    if n <= 3:
        return _spell_digits(digits)
    if n == 4:
        return f"{_spell_digits(digits[:2])}, {_spell_digits(digits[2:])}"
    if n == 5:
        return f"{_spell_digits(digits[:2])}, {_spell_digits(digits[2:])}"
    if n == 6:
        return f"{_spell_digits(digits[:3])}, {_spell_digits(digits[3:])}"
    return ', '.join(_spell_digits(digits[i:i + 3]) for i in range(0, n, 3))

def _spell_alnum_code(code: str) -> str:
    """Expands alphanumeric IDs/codes cleanly (e.g. 'RG-4829' -> 'R G, four eight, two nine')."""
    runs = re.findall(r'[A-Za-z]+|\d+', code)
    parts = []
    for r in runs:
        if r.isdigit():
            parts.append(_group_spoken_digits(r))
        else:
            parts.append(' '.join(r.upper()))
    return ', '.join(parts)

def clean_speech_text(text: str) -> str:
    """Normalizes markdown, punctuation, phone numbers, prices, quantities, and IDs for unhurried natural F5-TTS dictation."""
    t = text
    # Remove markdown bold/italics: **text**, *text*, __text__, _text_
    t = re.sub(r'[*_]{1,3}', '', t)
    # Remove markdown headers at line start only (keep inline '#720491' for ID rule)
    t = re.sub(r'^\s*#+\s*', '', t, flags=re.MULTILINE)
    # Remove leading markdown bullet points like "- Apple" or "* Apple" or "1. Apple"
    t = re.sub(r'^\s*[-*•]\s+', '', t, flags=re.MULTILINE)
    t = re.sub(r'^\s*\d+\.\s+', '', t, flags=re.MULTILINE)
    # Replace exclamation marks with periods, and colons/semicolons/dashes with smooth comma pauses
    t = t.replace('!', '.')
    t = re.sub(r'\s*:\s*', ', ', t)
    t = re.sub(r'\s+[-–—]+\s+', ', ', t)
    # Fix missing spaces before digits early (e.g. 'with150GB' -> 'with 150GB', 'for50$' -> 'for 50$') while keeping 'S26'/'S25' intact
    t = re.sub(r'([a-z]{2,})(\d)', r'\1 \2', t)
    # Expand shorthand '/mo' or '/month' after prices/units (e.g. '$50/mo' -> '$50 per month')
    t = re.sub(r'(?<=[A-Za-z0-9$])\s*/\s*mo(?:nth)?\b', ' per month', t, flags=re.IGNORECASE)
    # Pronounce Canadian postal codes & province cleanly in F5-TTS (prevents slurring "M4W1G9")
    t = re.sub(r'\bToronto,\s*ON\b', 'Toronto, Ontario,', t, flags=re.IGNORECASE)
    t = re.sub(
        r'\b([A-Za-z])(\d)([A-Za-z])[-\s]*(\d)([A-Za-z])(\d)\b',
        lambda m: f"{m.group(1).upper()} {_DIGIT_WORDS[m.group(2)]} {m.group(3).upper()}, {_DIGIT_WORDS[m.group(4)]} {m.group(5).upper()} {_DIGIT_WORDS[m.group(6)]}",
        t,
    )
    # Pronounce North American phone numbers cleanly with full English digit words & group pauses
    t = re.sub(
        r'\b1[-.\s]*\(?(\d{3})\)?[-.\s]*(\d{3})[-.\s]*(\d{4})\b',
        lambda m: f"one, {_spell_digits(m.group(1))}, {_spell_digits(m.group(2))}, {_spell_digits(m.group(3))}",
        t,
    )
    t = re.sub(
        r'(?<!\d)\(?(\d{3})\)?[-.\s](\d{3})[-.\s](\d{4})\b',
        lambda m: f"{_spell_digits(m.group(1))}, {_spell_digits(m.group(2))}, {_spell_digits(m.group(3))}",
        t,
    )
    t = re.sub(
        r'\b(\d{3})(\d{3})(\d{4})\b',
        lambda m: f"{_spell_digits(m.group(1))}, {_spell_digits(m.group(2))}, {_spell_digits(m.group(3))}",
        t,
    )
    # Pronounce labeled IDs, reference codes, PINs, extensions, and confirmation/account numbers cleanly
    t = re.sub(
        r'\b(agent\s+id|employee\s+id|callback\s+id|confirmation(?:\s+(?:number|code|id))?|reference(?:\s+(?:number|code|id))?|account(?:\s+(?:number|id))?|order(?:\s+(?:number|id))?|ticket(?:\s+(?:number|id))?|case(?:\s+(?:number|id))?|id|ref|pin|ext|extension|code)\b(\s+(?:is|number|no\.?))?(?:[\s,:#-]+)([A-Za-z0-9][A-Za-z0-9-]{1,15})\b',
        lambda m: f"{m.group(1)}{m.group(2) or ''}, {_spell_alnum_code(m.group(3))}" if any(c.isdigit() for c in m.group(3)) else m.group(0),
        t,
        flags=re.IGNORECASE,
    )
    # Expand standalone hyphenated or 3+ digit alphanumeric codes (e.g. 'RG-4829', 'A4920')
    t = re.sub(
        r'\b([A-Za-z]{1,4})-(\d{2,8})\b|\b([A-Za-z]{1,3})(\d{3,8})\b',
        lambda m: _spell_alnum_code(m.group(0)),
        t,
    )
    # Convert dollar amounts ('$50', '50$', '$20', '20$', '$50.99', '30 dollars') to spoken words so F5-TTS never rushes prices
    t = re.sub(r'\$(\d[\d,]*)(?:\.(\d{2}))?\b', lambda m: _money_to_words(m.group(1), m.group(2)), t)
    t = re.sub(r'(?<![A-Za-z0-9.])(\d[\d,]*)(?:\.(\d{2}))?\s*\$(?!\d)', lambda m: _money_to_words(m.group(1), m.group(2)), t)
    t = re.sub(r'\b(\d{1,3}(?:,\d{3})*|\d+)\s+(dollars?|cents?|bucks?)\b', lambda m: f"{_int_to_words(int(m.group(1).replace(',', '')))} {m.group(2).lower()}", t, flags=re.IGNORECASE)
    # Convert data/storage/speed quantities ('150GB', '150 GB', '512 GB', '100 Mbps') to spoken words
    t = re.sub(
        r'\b(\d{1,3}(?:,\d{3})*|\d+)\s*(GB|MB|TB|KB|Gigs?|gigabytes?|megabytes?|terabytes?|Mbps|Gbps|Kbps)\b',
        lambda m: _unit_to_words(m.group(1), m.group(2)),
        t,
        flags=re.IGNORECASE,
    )
    # Convert percentages ('50%', '50 percent') and telecom/time counts ('1000 minutes', '1,000 international minutes', '24 months', '0 down') to words
    t = re.sub(r'\b(\d{1,3}(?:,\d{3})*|\d+)\s*%', lambda m: f"{_int_to_words(int(m.group(1).replace(',', '')))} percent", t)
    t = re.sub(
        r'\b(\d{1,3}(?:,\d{3})*|\d+)\s+(?=(?:(?:international|local|long[-\s]?distance|bonus|extra|monthly|free)\s+)*(?:minutes?|mins?|hours?|hrs?|days?|weeks?|months?|years?|lines?|phones?|devices?|percent|down)\b)',
        lambda m: f"{_int_to_words(int(m.group(1).replace(',', '')))} ",
        t,
        flags=re.IGNORECASE,
    )
    # Convert comma-formatted numbers ('1,000', '2,500') cleanly into words
    t = re.sub(r'\b(\d{1,3}(?:,\d{3})+)\b', lambda m: _int_to_words(int(m.group(1).replace(',', ''))), t)
    # Expand remaining standalone 4+ digit numbers (e.g. bare '720491' or '8765'), keeping years intact
    t = re.sub(
        r'\b(\d{4,9})\b',
        lambda m: m.group(0) if (len(m.group(1)) == 4 and m.group(1).startswith(('19', '20'))) else _group_spoken_digits(m.group(1)),
        t,
    )
    # Strip any remaining inline '#' markers cleanly
    t = re.sub(r'#(?=\w)', '', t)
    # Collapse repeated commas and whitespace into clean pauses
    t = re.sub(r',\s*,+', ',', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return t

def _cache_put_pcm(cache_key: str, pcm_bytes: bytes, sr: int):
    _PCM_TTS_CACHE[cache_key] = (pcm_bytes, sr)
    _PCM_TTS_CACHE.move_to_end(cache_key)
    while len(_PCM_TTS_CACHE) > _PCM_TTS_CACHE_MAX:
        _PCM_TTS_CACHE.popitem(last=False)

def _read_disk_cache(disk_path: str):
    data, sr = sf.read(disk_path, dtype="int16")
    return data.tobytes(), sr

def _write_disk_cache(disk_path: str, wav_bytes: bytes):
    tmp_path = f"{disk_path}.{os.getpid()}.{int(time.time()*1000)}.tmp"
    with open(tmp_path, "wb") as wf:
        wf.write(wav_bytes)
    os.replace(tmp_path, disk_path)

async def _fetch_tts_pcm(text: str, cancel_event: asyncio.Event):
    """Synthesizes a single chunk using pre-lock RAM/disk cache first, then an auto-scaled F5-TTS worker pool."""
    if cancel_event.is_set():
        return None
    try:
        clean_text = clean_speech_text(text)
        if not clean_text:
            return None

        nfe_step = 6
        base_speed = 0.63
        cache_key = hashlib.sha256(f"{clean_text}|{nfe_step}|{base_speed:.3f}".encode("utf-8")).hexdigest()

        # 1. Instant RAM Cache Hit (zero GPU lock / zero worker queue wait!)
        cached = _PCM_TTS_CACHE.get(cache_key)
        if cached is not None:
            _PCM_TTS_CACHE.move_to_end(cache_key)
            pcm_bytes, sr = cached
            return (clean_text, pcm_bytes, 0.1, sr)

        # 2. Persistent Disk Cache Hit (survives pod restarts on /workspace; offloaded off event loop)
        loop = asyncio.get_running_loop()
        disk_path = os.path.join(TTS_CACHE_DIR, f"{cache_key}.wav")
        if await loop.run_in_executor(None, os.path.exists, disk_path):
            try:
                pcm_bytes, sr = await loop.run_in_executor(None, _read_disk_cache, disk_path)
                _cache_put_pcm(cache_key, pcm_bytes, sr)
                return (clean_text, pcm_bytes, 0.5, sr)
            except Exception:
                pass

        # 3. Synthesize on next available F5-TTS worker in the auto-scaled pool
        worker_q = get_f5_worker_queue()
        worker_url = await worker_q.get()
        try:
            if cancel_event.is_set():
                return None
            t0 = time.time()
            client = get_f5_client()
            res = await client.post(
                worker_url,
                json={"gen_text": clean_text, "nfe_step": nfe_step, "speed": base_speed}
            )
            if res.status_code == 200 and not cancel_event.is_set():
                wav_bytes = res.content
                tts_ms = (time.time() - t0) * 1000
                print(f"⚡ [F5-TTS {worker_url.split(':')[-1].split('/')[0]} in {tts_ms:.0f}ms]: \"{clean_text}\"", flush=True)
                with io.BytesIO(wav_bytes) as bio:
                    data, sr = sf.read(bio, dtype="int16")
                    pcm_bytes = data.tobytes()
                _cache_put_pcm(cache_key, pcm_bytes, sr)
                try:
                    await loop.run_in_executor(None, _write_disk_cache, disk_path, wav_bytes)
                except Exception:
                    pass
                return (clean_text, pcm_bytes, tts_ms, sr)
        finally:
            worker_q.put_nowait(worker_url)
    except Exception as e:
        print(f"TTS synthesis error for '{text}': {e}", flush=True)
    return None

async def _synthesize_and_stream(websocket: WebSocket, text: str, cancel_event: asyncio.Event):
    """Direct single-chunk synthesis helper for fallback/handoff paths."""
    result = await _fetch_tts_pcm(text, cancel_event)
    if result and not cancel_event.is_set():
        clean_text, pcm_bytes, tts_ms, sr = result
        await websocket.send_json({
            "type": "audio_start",
            "kind": "tts_sentence",
            "text": clean_text,
            "tts_ms": tts_ms,
            "sr": sr
        })
        await websocket.send_bytes(pcm_bytes)

if __name__ == "__main__":
    print("="*70, flush=True)
    print("🚀 Starting Call Instance Server Engine on Port 8005...", flush=True)
    print("="*70, flush=True)
    uvicorn.run(app, host="0.0.0.0", port=8005)
