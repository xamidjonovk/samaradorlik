---
title: "AI Analysis — Local LLM via llama.cpp"
tags: [ai-analysis, llm, llama-cpp, local-inference, architecture]
date: 2026-05-08
status: active
---

# AI Analysis — Local LLM via llama.cpp

## Decision

Replace Anthropic Claude in the AI analysis worker with local llama.cpp inference, keeping Claude as a fallback via an env flag. Mirrors the `STT_PROVIDER` pattern used in the STT worker.

> [!note] Provider switch
> Set `LLM_PROVIDER=local` in `.env` to use llama-server.
> Set `LLM_PROVIDER=claude` (default) to fall back to Anthropic API.

---

## Model Choice

**Selected: Qwen2.5-7B-Instruct-GGUF Q4_K_M (~4.5GB)**

| Candidate | Size (Q4_K_M) | Multilingual | Uzbek | Reasoning |
|---|---|---|---|---|
| Qwen2.5-7B-Instruct | ~4.5GB | Strong | Good | Best balance |
| Llama-3.1-8B-Instruct | ~4.9GB | Good | Limited | Strong English/Russian |
| aya-expanse-8b | ~4.8GB | 23-lang | Uzbek-adjacent | Cohere, less reasoning |
| gemma-2-9b-it | ~5.5GB | Good | Limited | Tight on 6GB VRAM |

Qwen2.5-7B selected for:
- Strongest multilingual reasoning at 7B scale
- Uzbek included in training data (Cyrillic + Latin scripts)
- Fits comfortably in 6GB VRAM at Q4_K_M with ngl=28

---

## Architecture

```
Kafka: audio.transcripts.final
        │
        ▼
_analyze_transcript()
        │
        ├── LLM_PROVIDER=claude → _call_claude() → anthropic SDK
        │
        └── LLM_PROVIDER=local  → _call_llama()  → httpx POST
                                                     llama-server
                                                     /v1/chat/completions
        │
        ▼
Kafka: ai.task.commands
```

- `_call_llama` uses `response_format={"type": "json_object"}` for guaranteed JSON output.
- `temperature=0.2` for deterministic task extraction.
- 120s timeout — 7B model on RTX 3050 is ~15-25 tok/s, 512-token response ~20-35s.
- Latency and tok/s logged per request.
- Any error (server down, timeout, JSON parse failure) → graceful empty result, consumer never crashes.

---

## GPU Layer Tuning (LLAMA_NGL)

Hardware: NVIDIA RTX 3050 6GB Laptop (compute 8.6)

| Model | Quant | ngl | VRAM used | Notes |
|---|---|---|---|---|
| Qwen2.5-7B | Q4_K_M | 28 | ~5.5GB | KV cache fits in leftover VRAM |
| Qwen2.5-7B | Q4_K_M | 32 | ~6.0GB | Tight — may OOM under load |
| Llama-3.1-8B | Q4_K_M | 24 | ~5.3GB | Larger model, fewer layers fit |
| Any | any | 0 | 0 | CPU-only fallback |

Default `LLAMA_NGL=28` — set in `.env` or `docker-compose.yml`.

> [!warning] KV cache pressure
> With `--ctx-size 4096` and `ngl=28` the model uses ~5.5GB. If you see VRAM OOM, reduce ngl to 24 or ctx-size to 2048.

---

## llama-server Setup

### Docker (recommended)

```bash
# 1. Download model
./scripts/download_model.sh

# 2. Start llama-server with GPU
docker compose --profile local-llm up llama-server

# 3. Enable local LLM in .env
echo "LLM_PROVIDER=local" >> .env
echo "LLAMA_SERVER_URL=http://llama-server:8080" >> .env

# 4. Restart ai-analysis-worker
docker compose up -d ai-analysis-worker
```

### Bare metal (dev)

```bash
# llama-cli is at /usr/bin/llama-cli (build 7376, CUDA enabled)
llama-server \
  --model models/Qwen2.5-7B-Instruct-Q4_K_M.gguf \
  --n-gpu-layers 28 \
  --ctx-size 4096 \
  --host 0.0.0.0 \
  --port 8080

# Then set in .env:
# LLM_PROVIDER=local
# LLAMA_SERVER_URL=http://localhost:8080
```

---

## Swapping Model Files

To try a different model:

1. Download it: `./scripts/download_model.sh <HF_REPO> <FILENAME>`
2. Update `.env`: `LLAMA_MODEL_FILE=<FILENAME>`
3. Adjust `LLAMA_NGL` based on model size (see table above)
4. Restart llama-server: `docker compose --profile local-llm restart llama-server`

No code changes needed — `LLAMA_MODEL_PATH` / `LLAMA_MODEL_FILE` is purely runtime config.

---

## Config Reference

| Env var | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `claude` | `local` or `claude` |
| `LLAMA_MODEL_PATH` | `/models/Qwen2.5-7B-Instruct-Q4_K_M.gguf` | Full path inside container |
| `LLAMA_MODEL_FILE` | `Qwen2.5-7B-Instruct-Q4_K_M.gguf` | Filename only (docker-compose) |
| `LLAMA_SERVER_URL` | `http://localhost:8080` | Base URL of llama-server |
| `LLAMA_NGL` | `28` | GPU layers to offload |

---

## Related Notes

- [[Audio System — Plan]] — audio pipeline overview
- [[Audio System — Docker Services]] — all services map
- [[Audio System — Tasks]] — bd task list
