#!/bin/bash
set -e
mkdir -p /workspace/logs

echo "=== Killing old processes ==="
pkill -9 -f vllm || true
pkill -9 -f EngineCore || true
pkill -9 -f VLLM || true
pkill -9 -f f5_server || true
pkill -9 -f call_instance_server || true
sleep 2

echo "=== [1/3] Starting vLLM on Port 8000 ==="
nohup /workspace/venv_llm/bin/python3 -m vllm.entrypoints.openai.api_server \
    --model /workspace/models/Qwen2.5-7B-Instruct-AWQ \
    --served-model-name qwen-llm \
    --port 8000 \
    --host 0.0.0.0 \
    --gpu-memory-utilization 0.48 \
    --max-model-len 8192 \
    --enforce-eager \
    --enable-prefix-caching </dev/null >/workspace/logs/vllm.log 2>&1 &

echo "Waiting for vLLM to initialize..."
for i in {1..30}; do
    if curl -s http://127.0.0.1:8000/v1/models | grep -q "qwen-llm"; then
        echo "✓ vLLM is Ready on Port 8000!"
        break
    fi
    sleep 2
done

echo "=== [2/3] Starting F5-TTS on Port 8004 ==="
cd /workspace
nohup /workspace/venv_f5/bin/python3 /workspace/f5_server.py </dev/null >/workspace/logs/f5_tts.log 2>&1 &

echo "Waiting for F5-TTS..."
for i in {1..20}; do
    if curl -s http://127.0.0.1:8004/health | grep -q "healthy"; then
        echo "✓ F5-TTS is Ready on Port 8004!"
        break
    fi
    sleep 2
done

echo "=== [3/3] Starting Call Instance Server on Port 8005 ==="
cd /workspace
nohup /workspace/venv_tts/bin/python3 /workspace/call_instance_server.py </dev/null >/workspace/logs/call_instance.log 2>&1 &

echo "Waiting for Call Instance Server..."
for i in {1..15}; do
    if curl -s http://127.0.0.1:8005/health | grep -q "healthy"; then
        echo "✓ Call Instance Server is Ready on Port 8005!"
        break
    fi
    sleep 2
done

echo "=== ALL SERVICES RUNNING ON RTX 4090! ==="
ps aux | grep python3
