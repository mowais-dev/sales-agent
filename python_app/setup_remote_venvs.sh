#!/bin/bash
set -e

echo "=== [1/4] Installing uv ==="
pip3 install -q --break-system-packages uv || pip install -q --break-system-packages uv

echo "=== [2/4] Building venv_llm ==="
uv venv --python 3.12 /opt/venv_llm
VIRTUAL_ENV=/opt/venv_llm uv pip install --no-cache vllm huggingface_hub
rm -rf /workspace/venv_llm
ln -sfn /opt/venv_llm /workspace/venv_llm

echo "=== [3/4] Building venv_f5 ==="
uv venv --python 3.12 /opt/venv_f5
VIRTUAL_ENV=/opt/venv_f5 uv pip install --no-cache f5-tts vocos accelerate fastapi uvicorn soundfile librosa huggingface_hub
rm -rf /workspace/venv_f5
ln -sfn /opt/venv_f5 /workspace/venv_f5

echo "=== [4/4] Building venv_tts ==="
uv venv --python 3.12 /opt/venv_tts
VIRTUAL_ENV=/opt/venv_tts uv pip install --no-cache fastapi uvicorn requests httpx soundfile numpy python-multipart faster-whisper scipy websockets wsproto
rm -rf /workspace/venv_tts
ln -sfn /opt/venv_tts /workspace/venv_tts

find /opt/venv_tts /opt/venv_f5 /usr/local/lib/python3.12/dist-packages/nvidia -type d -name lib 2>/dev/null > /etc/ld.so.conf.d/cuda_venv.conf || true
ldconfig

echo "=== ALL 3 VENVS SUCCESSFULLY CREATED AND LINKED ==="
