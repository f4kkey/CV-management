#!/usr/bin/env bash
set -euo pipefail

profile="${1:-qwen25}"
case "$profile" in
  qwen25)
    model="$HOME/models/qwen25-cv-4task/merged"
    gpu_memory=0.80
    ;;
  qwen3)
    model="$HOME/models/qwen3-cv-4task/merged"
    gpu_memory=0.80
    ;;
  *)
    echo "Usage: $0 {qwen25|qwen3}" >&2
    exit 2
    ;;
esac

test -f "$model/config.json" || {
  echo "Merged model is missing: $model" >&2
  exit 1
}

exec "$HOME/.venvs/vllm/bin/vllm" serve "$model" \
  --served-model-name "cv-$profile" \
  --host 0.0.0.0 \
  --port 8100 \
  --api-key local-vllm-key \
  --gpu-memory-utilization "$gpu_memory" \
  --max-model-len 8192 \
  --max-num-seqs 4 \
  --generation-config vllm \
  --enable-prefix-caching
