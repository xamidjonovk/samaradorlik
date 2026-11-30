#!/usr/bin/env bash
# Download a GGUF model from HuggingFace into ./models/
#
# Usage:
#   ./scripts/download_model.sh [MODEL_REPO] [MODEL_FILE]
#
# Defaults to Qwen2.5-7B-Instruct Q4_K_M (~4.5GB) — strong multilingual
# reasoning with good Uzbek coverage.
#
# Other tested candidates (swap MODEL_REPO + MODEL_FILE):
#   Llama-3.1-8B:  meta-llama/Meta-Llama-3.1-8B-Instruct-GGUF  Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf
#   Aya-expanse-8b: bartowski/aya-expanse-8b-GGUF               aya-expanse-8b-Q4_K_M.gguf
#
# Requirements:
#   pip install huggingface_hub[cli]   (or: pip install -U huggingface_hub)
#   huggingface-cli login              (for gated models like Llama-3.1)
#
# GPU layer tuning (LLAMA_NGL in .env):
#   RTX 3050 6GB  — Q4_K_M 7B  → ngl=28 fits ~5.5GB VRAM (leaves headroom for KV cache)
#   RTX 3050 6GB  — Q4_K_M 8B  → ngl=24 (larger model needs fewer offloaded layers)
#   CPU-only      → ngl=0
#
set -euo pipefail

MODEL_REPO="${1:-bartowski/Qwen2.5-7B-Instruct-GGUF}"
MODEL_FILE="${2:-Qwen2.5-7B-Instruct-Q4_K_M.gguf}"
MODELS_DIR="$(cd "$(dirname "$0")/.." && pwd)/models"

echo "==> Model repo : ${MODEL_REPO}"
echo "==> Model file : ${MODEL_FILE}"
echo "==> Target dir : ${MODELS_DIR}"

mkdir -p "${MODELS_DIR}"

if command -v huggingface-cli &>/dev/null; then
    huggingface-cli download \
        "${MODEL_REPO}" \
        "${MODEL_FILE}" \
        --local-dir "${MODELS_DIR}" \
        --local-dir-use-symlinks False
else
    echo "ERROR: huggingface-cli not found."
    echo "Install it with:  pip install huggingface_hub[cli]"
    exit 1
fi

echo ""
echo "==> Downloaded to: ${MODELS_DIR}/${MODEL_FILE}"
echo ""
echo "Next steps:"
echo "  1. Set in .env:  LLAMA_MODEL_FILE=${MODEL_FILE}"
echo "  2. Set in .env:  LLM_PROVIDER=local"
echo "  3. Start llama-server:"
echo "       docker compose --profile local-llm up llama-server"
echo "  4. Start ai-analysis-worker (it will use http://llama-server:8080):"
echo "       docker compose up ai-analysis-worker"
