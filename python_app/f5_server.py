import os
# Prefer fast local NVMe cache when available (avoids FUSE lock stalls & HF rate limits)
if os.path.isdir("/opt/hf_cache/hub"):
    os.environ["HF_HOME"] = "/opt/hf_cache"
    os.environ["HF_HUB_OFFLINE"] = "1"
else:
    os.environ["HF_HOME"] = "/workspace/models/huggingface_cache"
    os.environ["HF_HUB_OFFLINE"] = "1"

import io
import time
import glob
import argparse
from pathlib import Path
from typing import Optional
import soundfile as sf
import numpy as np
import torch
from fastapi import FastAPI, Response
from pydantic import BaseModel
from f5_tts.api import F5TTS

app = FastAPI(title="F5-TTS Custom Voice Cloning Engine")

print("⚡ Initializing F5-TTS model on CUDA...", flush=True)
f5tts = F5TTS(device="cuda")

DEFAULT_REF_AUDIO = "/workspace/clones/cloned_sarah_4s.wav" if os.path.exists("/workspace/clones/cloned_sarah_4s.wav") else ("/workspace/clones/cloned_hina.wav" if os.path.exists("/workspace/clones/cloned_hina.wav") else "/workspace/clones/cloned_sarah.wav")
DEFAULT_REF_TEXT = "Short of words right now, but I cannot afford this because I have to speak."

_SERVER_CACHE = {}

@app.get("/health")
def health():
    return {"status": "healthy", "engine": "F5-TTS", "cached_phrases": len(_SERVER_CACHE)}

class TTSRequest(BaseModel):
    ref_audio_path: Optional[str] = None
    ref_text: Optional[str] = None
    gen_text: str
    nfe_step: Optional[int] = 8
    speed: Optional[float] = 0.63

import re

_DIGIT_WORD_RE = re.compile(r'\b(?:zero|one|two|three|four|five|six|seven|eight|nine)\b')

def _compute_effective_speed(clean_text: str, requested_speed: float) -> float:
    """
    Prevents F5-TTS from rushing through numbers/IDs, comma-heavy color/model lists, and short phrases.
    F5-TTS derives output duration from character length / speed, so calm Canadian pacing (~0.63 base)
    keeps explanations clear while dictated digits breathe at <=0.53 and lists at <=0.55.
    """
    digit_words = len(_DIGIT_WORD_RE.findall(clean_text.lower()))
    if digit_words >= 3:
        # Spoken phone numbers, postal codes, and IDs need clear dictation pacing
        return min(requested_speed, 0.53)
    comma_cnt = clean_text.count(",")
    if comma_cnt >= 2:
        # Color / device lists need extra breathing room for commas & multi-syllable names
        return min(requested_speed, 0.55)
    if len(clean_text) < 55:
        # Short phrases / questions also tend to rush in F5-TTS
        return min(requested_speed, 0.58)
    return requested_speed

@app.post("/tts")
def tts_endpoint(req: TTSRequest):
    ref_file = req.ref_audio_path if req.ref_audio_path and os.path.exists(req.ref_audio_path) else DEFAULT_REF_AUDIO
    ref_text = req.ref_text if req.ref_text else DEFAULT_REF_TEXT

    clean_text = req.gen_text.strip()
    base_speed = req.speed or 0.63
    speed = _compute_effective_speed(clean_text, base_speed)
    nfe = req.nfe_step or 8
    cache_key = (ref_file, clean_text, nfe, round(speed, 3))
    if cache_key in _SERVER_CACHE:
        return Response(content=_SERVER_CACHE[cache_key], media_type="audio/wav")

    wav, sr, _ = f5tts.infer(
        ref_file=ref_file,
        ref_text=ref_text,
        gen_text=clean_text,
        nfe_step=nfe,
        speed=speed
    )

    audio_data = wav.copy().astype(np.float32)
    max_amp = float(np.max(np.abs(audio_data)))
    if max_amp > 0:
        threshold = 0.006 * max_amp
        non_silent = np.where(np.abs(audio_data) > threshold)[0]
        if len(non_silent) > 0:
            start_idx = max(0, non_silent[0] - int(sr * 0.010))
            # Keep generous 90ms natural tail so final consonants (-s, -t, -d, -ce) never clip!
            end_idx = min(len(audio_data), non_silent[-1] + int(sr * 0.090))
            audio_data = audio_data[start_idx:end_idx]

    # Smooth boundary crossfades (4ms in, 22ms raised-cosine out)
    if len(audio_data) > int(sr * 0.04):
        fade_in_len = int(sr * 0.004)
        fade_out_len = int(sr * 0.022)
        audio_data[:fade_in_len] *= np.linspace(0.0, 1.0, fade_in_len)
        # Cosine-squared fade eliminates all trailing vocoder crackle
        audio_data[-fade_out_len:] *= (np.cos(np.linspace(0.0, np.pi / 2, fade_out_len)) ** 2)

    # Soft limiter: prevent any digital clipping at PCM_16 boundaries
    curr_peak = float(np.max(np.abs(audio_data))) if len(audio_data) > 0 else 0
    if curr_peak > 0.95:
        audio_data = (audio_data / curr_peak) * 0.95

    out_io = io.BytesIO()
    sf.write(out_io, audio_data, sr, format="WAV", subtype="PCM_16")
    wav_bytes = out_io.getvalue()

    if len(_SERVER_CACHE) < 2000:
        _SERVER_CACHE[cache_key] = wav_bytes

    return Response(content=wav_bytes, media_type="audio/wav")

if __name__ == "__main__":
    import uvicorn
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=int(os.environ.get("F5_PORT", "8004")))
    args = parser.parse_args()
    print("⚡ Pre-warming F5-TTS engine...", flush=True)
    if os.path.exists(DEFAULT_REF_AUDIO):
        try:
            f5tts.infer(ref_file=DEFAULT_REF_AUDIO, ref_text=DEFAULT_REF_TEXT, gen_text="Hello.", nfe_step=6)
        except Exception as e:
            print(f"Warmup warning: {e}")
    print(f"⚡ F5-TTS Engine Ready on Port {args.port}!", flush=True)
    uvicorn.run(app, host="0.0.0.0", port=args.port)
