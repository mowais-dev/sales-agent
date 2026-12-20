#!/bin/bash
set -e
mkdir -p /workspace/logs /workspace/tts_cache /opt/hf_cache/hub
cp -ru /workspace/models/huggingface_cache/hub/* /opt/hf_cache/hub/ 2>/dev/null || true

# Auto-detect GPU topology and scale workers to match hardware capacity cleanly
mapfile -t GPU_MEMS < <(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits)
GPU_COUNT=${#GPU_MEMS[@]}
if [ "$GPU_COUNT" -lt 1 ]; then
    echo "❌ No NVIDIA GPU detected!"
    exit 1
fi
GPU0_MB=${GPU_MEMS[0]// /}

if [ "$GPU_COUNT" -ge 2 ]; then
    GPU1_MB=${GPU_MEMS[1]// /}
    VLLM_CUDA_DEV="0"
    TTS_CUDA_DEV="1"
    VLLM_MEM="${VLLM_MEM:-0.85}"
    VLLM_MAX_SEQS="${VLLM_MAX_SEQS:-24}"
    AVAIL_F5_MB=$((GPU1_MB - 5000))
    AUTO_F5=$((AVAIL_F5_MB / 1450))
    [ "$AUTO_F5" -lt 1 ] && AUTO_F5=1
    [ "$AUTO_F5" -gt 10 ] && AUTO_F5=10
    F5_WORKERS="${F5_WORKERS:-$AUTO_F5}"
    if [ "$GPU1_MB" -ge 40000 ]; then
        WHISPER_NUM_WORKERS="${WHISPER_NUM_WORKERS:-3}"
    else
        WHISPER_NUM_WORKERS="${WHISPER_NUM_WORKERS:-2}"
    fi
else
    VLLM_CUDA_DEV="0"
    TTS_CUDA_DEV="0"
    if [ "$GPU0_MB" -ge 70000 ]; then
        # 80GB class (H100 / A100)
        VLLM_MEM="${VLLM_MEM:-0.45}"
        VLLM_MAX_SEQS="${VLLM_MAX_SEQS:-24}"
        F5_WORKERS="${F5_WORKERS:-8}"
        WHISPER_NUM_WORKERS="${WHISPER_NUM_WORKERS:-3}"
    elif [ "$GPU0_MB" -ge 42000 ]; then
        # 48GB class (L40S / RTX 6000 Ada / RTX A6000)
        VLLM_MEM="${VLLM_MEM:-0.48}"
        VLLM_MAX_SEQS="${VLLM_MAX_SEQS:-20}"
        F5_WORKERS="${F5_WORKERS:-6}"
        WHISPER_NUM_WORKERS="${WHISPER_NUM_WORKERS:-2}"
    elif [ "$GPU0_MB" -ge 20000 ]; then
        # 24GB class (RTX 4090 / 3090)
        VLLM_MEM="${VLLM_MEM:-0.65}"
        VLLM_MAX_SEQS="${VLLM_MAX_SEQS:-16}"
        F5_WORKERS="${F5_WORKERS:-3}"
        WHISPER_NUM_WORKERS="${WHISPER_NUM_WORKERS:-2}"
    else
        # <20GB fallback
        VLLM_MEM="${VLLM_MEM:-0.60}"
        VLLM_MAX_SEQS="${VLLM_MAX_SEQS:-8}"
        F5_WORKERS="${F5_WORKERS:-1}"
        WHISPER_NUM_WORKERS="${WHISPER_NUM_WORKERS:-1}"
    fi
fi

echo "=== Auto-Scale Profile: GPUs=$GPU_COUNT (GPU0=${GPU0_MB}MiB) | vLLM=$VLLM_MEM seqs=$VLLM_MAX_SEQS (dev $VLLM_CUDA_DEV) | F5_WORKERS=$F5_WORKERS | WHISPER_WORKERS=$WHISPER_NUM_WORKERS (dev $TTS_CUDA_DEV) ==="

echo "=== Stopping existing AI services (preserving cloudflared) ==="
for pat in "[v]llm.entrypoints" "[V]LLM::EngineCore" "[f]5_server.py" "[c]all_instance_server.py"; do
    PIDS=$(ps -eo pid,args | grep "$pat" | awk '{print $1}' || true)
    [ -n "$PIDS" ] && kill -9 $PIDS 2>/dev/null || true
done
sleep 2

echo "=== [1/3] Starting vLLM (Qwen2.5-14B-Instruct-AWQ) on Port 8000 (CUDA_VISIBLE_DEVICES=$VLLM_CUDA_DEV) ==="
CUDA_VISIBLE_DEVICES="$VLLM_CUDA_DEV" setsid /workspace/venv_llm/bin/python3 -m vllm.entrypoints.openai.api_server \
    --model /workspace/models/Qwen2.5-14B-Instruct-AWQ \
    --served-model-name qwen-llm \
    --port 8000 \
    --host 0.0.0.0 \
    --gpu-memory-utilization "$VLLM_MEM" \
    --max-model-len 8192 \
    --max-num-seqs "$VLLM_MAX_SEQS" \
    --enable-prefix-caching \
    --compilation-config '{"cudagraph_capture_sizes":[1,2,4,8]}' \
    </dev/null >/workspace/logs/vllm.log 2>&1 &
VLLM_PID=$!
echo "VLLM_PID=$VLLM_PID"

VLLM_READY=0
for i in $(seq 1 250); do
    sleep 2
    if curl -sf http://127.0.0.1:8000/v1/models | grep -q "qwen-llm"; then
        echo "✓ vLLM Ready on Port 8000 in $((i*2))s"
        VLLM_READY=1
        break
    fi
    if ! kill -0 $VLLM_PID 2>/dev/null; then
        echo "❌ vLLM died! Tail of log:"
        tail -n 35 /workspace/logs/vllm.log
        exit 1
    fi
done
if [ "$VLLM_READY" -ne 1 ]; then
    echo "❌ Timed out waiting for vLLM! Tail of log:"
    tail -n 35 /workspace/logs/vllm.log
    exit 1
fi

echo "=== [2/3] Starting $F5_WORKERS F5-TTS Worker(s) (CUDA_VISIBLE_DEVICES=$TTS_CUDA_DEV) ==="
cd /workspace
F5_PORTS=(8004)
for idx in $(seq 2 "$F5_WORKERS"); do
    F5_PORTS+=($((8004 + idx)))
done

F5_PIDS=()
F5_URLS=""
for p in "${F5_PORTS[@]}"; do
    CUDA_VISIBLE_DEVICES="$TTS_CUDA_DEV" setsid /workspace/venv_f5/bin/python3 /workspace/f5_server.py --port "$p" </dev/null >"/workspace/logs/f5_tts_${p}.log" 2>&1 &
    F5_PIDS+=($!)
    [ -n "$F5_URLS" ] && F5_URLS="${F5_URLS},"
    F5_URLS="${F5_URLS}http://127.0.0.1:${p}/tts"
done
echo "F5_PORTS=${F5_PORTS[*]} | F5_PIDS=${F5_PIDS[*]}"

for idx in "${!F5_PORTS[@]}"; do
    p="${F5_PORTS[$idx]}"
    pid="${F5_PIDS[$idx]}"
    READY_P=0
    for i in $(seq 1 45); do
        sleep 2
        if curl -sf "http://127.0.0.1:${p}/health" | grep -q "healthy"; then
            echo "✓ F5-TTS Ready on Port $p"
            READY_P=1
            break
        fi
        if ! kill -0 "$pid" 2>/dev/null; then
            echo "❌ F5-TTS ($p) died! Tail of log:"
            tail -n 30 "/workspace/logs/f5_tts_${p}.log"
            exit 1
        fi
    done
    [ "$READY_P" -ne 1 ] && { echo "❌ F5-TTS ($p) timeout"; exit 1; }
done

echo "=== [3/3] Starting Call Instance Server on Port 8005 (CUDA_VISIBLE_DEVICES=$TTS_CUDA_DEV) ==="
cd /workspace
CUDA_VISIBLE_DEVICES="$TTS_CUDA_DEV" F5_TTS_URLS="$F5_URLS" WHISPER_NUM_WORKERS="$WHISPER_NUM_WORKERS" \
    setsid /workspace/venv_tts/bin/python3 /workspace/call_instance_server.py </dev/null >/workspace/logs/call_instance.log 2>&1 &
CIS_PID=$!
echo "CIS_PID=$CIS_PID"

CIS_READY=0
for i in $(seq 1 40); do
    sleep 2
    H=$(curl -s http://127.0.0.1:8005/health || true)
    if echo "$H" | grep -q '"whisper_loaded":true'; then
        echo "✓ Call Instance Server Ready on Port 8005: $H"
        CIS_READY=1
        break
    fi
    if ! kill -0 $CIS_PID 2>/dev/null; then
        echo "❌ Call Instance Server died! Tail of log:"
        tail -n 35 /workspace/logs/call_instance.log
        exit 1
    fi
done
[ "$CIS_READY" -ne 1 ] && { echo "❌ Call Instance Server timeout"; exit 1; }

echo "=== GPU MEMORY SUMMARY ==="
nvidia-smi --query-gpu=index,name,memory.used,memory.total --format=csv,noheader
nvidia-smi --query-compute-apps=pid,used_memory,process_name --format=csv,noheader
