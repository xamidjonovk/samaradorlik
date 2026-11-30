---
title: Audio System — Docker Services
tags:
  - audio
  - infrastructure
  - docker
  - kafka
  - minio
date: 2026-05-08
status: live
---

# Docker Services for Audio Pipeline

Source of truth: `docker-compose.yml` at repo root. Three core long-running audio services plus one optional GPU service (`llama-server`) were added. Existing services (`postgres`, `redis`, `kafka`, `minio`, `api`, `nginx`, `celery-worker`, `celery-beat`, `next-app`, `zookeeper`) are reused as-is.

## New services

### `stt-worker` (`hokimiyat_stt_worker`)

Speech-to-text. **Provider switchable**: Gemini multimodal API (default) or [faster-whisper](https://github.com/SYSTRAN/faster-whisper) fallback. Standalone async runner — no Celery broker overhead — two consumer coroutines in one event loop so the model/client loads once per process.

| Field | Value |
|---|---|
| Image | built from `./backend/Dockerfile` |
| Command | `python scripts/run_stt_worker.py` |
| Consumes | `audio.raw.chunks`, `ai.analysis.requests` |
| Produces | `audio.transcripts.partial`, `audio.transcripts.final` |
| Reads from | MinIO bucket `audio-chunks` (presigned URL) |
| Writes to | Postgres (`audio_transcripts`, `audio_sessions`) |
| Volume | `stt_model_cache:/root/.cache/huggingface` (whisper only) |
| Env (provider) | `STT_PROVIDER=gemini` (default) \| `whisper` |
| Env (gemini) | `GEMINI_API_KEY`, `GEMINI_STT_MODEL=gemini-2.5-flash` |
| Env (whisper) | `WHISPER_MODEL_SIZE=base`, `WHISPER_DEVICE=cpu`, `WHISPER_COMPUTE_TYPE=int8`, `WHISPER_LANGUAGE=uz` |
| GPU (whisper) | Override `WHISPER_DEVICE=cuda` + `WHISPER_COMPUTE_TYPE=float16` in `.env` |

> [!note] Provider switch
> Flip `STT_PROVIDER=whisper` in `.env` to revert to faster-whisper without code change. See [[Audio System — STT Language Fix]] for whisper-only Uzbek language wiring.

### `ai-analysis-worker` (`hokimiyat_ai_analysis_worker`)

Reads finalised transcripts, calls **either Anthropic Claude or local llama-server**, emits structured task commands.

| Field | Value |
|---|---|
| Image | built from `./backend/Dockerfile` |
| Command | `python scripts/run_ai_analysis_worker.py` |
| Consumes | `audio.transcripts.final` |
| Produces | `ai.task.commands` |
| Env (provider) | `LLM_PROVIDER=claude` (default) \| `local` |
| Env (claude) | `ANTHROPIC_API_KEY`, `AI_MODEL=claude-3-5-haiku-20241022` |
| Env (local) | `LLAMA_SERVER_URL=http://llama-server:8080`, `LLAMA_MODEL_PATH`, `LLAMA_NGL=28` |

> [!note] Local LLM
> Set `LLM_PROVIDER=local` and start the optional `llama-server` profile to keep all inference on-prem. Full design: [[AI Analysis — Local LLM]].

### `llama-server` (`hokimiyat_llama_server`) — optional GPU profile

Local LLM inference via llama.cpp. Activated with `docker compose --profile local-llm up llama-server`. Requires the GGUF model present at `LLAMA_MODEL_PATH` on the host (download via `scripts/download_model.sh`).

| Field | Value |
|---|---|
| Image | `ghcr.io/ggml-org/llama.cpp:server-cuda` |
| Profile | `local-llm` (off by default) |
| Mounts | `./models:/models:ro` |
| Args | `--model /models/${LLAMA_MODEL_FILE}`, `--n-gpu-layers ${LLAMA_NGL}`, `--ctx-size 4096`, `--host 0.0.0.0`, `--port 8080` |
| Default model | `Qwen2.5-7B-Instruct-Q4_K_M.gguf` (~4.5 GB) |
| GPU | NVIDIA — Docker `runtime: nvidia` (or `--gpus all`) required |

### `task-agent-worker` (script-only, no service yet)

> [!note] Currently runs inside celery-worker via existing infrastructure; verify whether a dedicated container is needed for production isolation.

`backend/scripts/run_task_agent_worker.py` consumes `ai.task.commands` and translates them into Task rows via the existing task domain service.

## Modified services

### `kafka` — auto-create audio topics

`docker-compose.yml` adds `KAFKA_CREATE_TOPICS` so producers/consumers find topics on first connect:

```
audio.raw.chunks:4:1            # high-throughput; 4 partitions for parallel consumers
audio.transcription.jobs:2:1
audio.transcripts.partial:2:1
audio.transcripts.final:2:1
ai.analysis.requests:2:1
ai.task.commands:2:1
```

Format: `<topic>:<partitions>:<replication-factor>`. RF=1 because dev has a single broker.

### `minio` — adds `audio-chunks` bucket

> [!warning] Bucket must exist before first chunk upload
> Default `MINIO_DEFAULT_BUCKETS` only declares `${MINIO_BUCKET:-hokimiyat-files}`. The audio bucket name is `${MINIO_AUDIO_BUCKET:-audio-chunks}` (set in `backend/app/shared/core/config.py`). Create it manually on first boot or extend `MINIO_DEFAULT_BUCKETS`:
>
> ```bash
> docker exec hokimiyat_minio sh -c \
>   "mc alias set local http://localhost:9000 \$MINIO_ROOT_USER \$MINIO_ROOT_PASSWORD \
>   && mc mb -p local/audio-chunks"
> ```

## Service dependency graph

```mermaid
graph TD
    subgraph infra
        zk[zookeeper] --> kafka
        kafka
        pg[postgres]
        redis
        minio
    end
    api --> pg
    api --> redis
    api --> kafka
    api --> minio
    stt-worker --> kafka
    stt-worker --> minio
    stt-worker --> pg
    ai-analysis-worker --> kafka
    ai-analysis-worker --> pg
    next-app --> api
    nginx --> api
    nginx --> next-app
```

## Required env vars

| Var | Default | Owner | Purpose |
|---|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | `kafka:29092` | api, workers | broker addr inside docker network |
| `MINIO_ENDPOINT` | `minio:9000` | api, stt-worker | s3 endpoint |
| `MINIO_ACCESS_KEY` | `${MINIO_ROOT_USER}` | api, stt-worker | s3 creds |
| `MINIO_SECRET_KEY` | `${MINIO_ROOT_PASSWORD}` | api, stt-worker | s3 creds |
| `MINIO_AUDIO_BUCKET` | `audio-chunks` | api, stt-worker | bucket name (from `app/shared/core/config.py`) |
| `STT_PROVIDER` | `gemini` | stt-worker | `gemini` \| `whisper` |
| `GEMINI_API_KEY` | empty | stt-worker | required when `STT_PROVIDER=gemini` |
| `GEMINI_STT_MODEL` | `gemini-2.5-flash` | stt-worker | Gemini multimodal model id |
| `WHISPER_MODEL_SIZE` | `base` | stt-worker | tiny / base / small / medium / large-v3 (whisper only) |
| `WHISPER_DEVICE` | `cpu` | stt-worker | `cuda` if GPU (whisper only) |
| `WHISPER_COMPUTE_TYPE` | `int8` | stt-worker | `float16` for GPU (whisper only) |
| `WHISPER_LANGUAGE` | `uz` | stt-worker | ISO-639-1 code passed to faster-whisper. Skip whisper auto-detect (mislabels Uzbek as ru/tr). See [[Audio System — STT Language Fix]]. |
| `LLM_PROVIDER` | `claude` | ai-analysis-worker | `claude` \| `local` |
| `ANTHROPIC_API_KEY` | empty | ai-analysis-worker | required when `LLM_PROVIDER=claude` (non-dev) |
| `AI_MODEL` | `claude-3-5-haiku-20241022` | ai-analysis-worker | Anthropic model id |
| `LLAMA_SERVER_URL` | `http://llama-server:8080` | ai-analysis-worker | llama.cpp endpoint when `LLM_PROVIDER=local` |
| `LLAMA_MODEL_PATH` | `/models/Qwen2.5-7B-Instruct-Q4_K_M.gguf` | llama-server | GGUF path inside container |
| `LLAMA_MODEL_FILE` | `Qwen2.5-7B-Instruct-Q4_K_M.gguf` | llama-server | filename only (compose arg) |
| `LLAMA_NGL` | `28` | llama-server | GPU layers offloaded |

## Volumes

| Volume | Mount | Purpose |
|---|---|---|
| `kafka_data` | `/var/lib/kafka` | broker durability |
| `minio_data` | `/data` | object store |
| `postgres_data` | `/var/lib/postgresql/data` | db durability |
| `stt_model_cache` | `/root/.cache/huggingface` | avoid re-downloading whisper on every restart |

## Network

All audio services share the external `hokimiyat_network` bridge. Inside the network they address each other by service name (`kafka`, `minio`, `api`, etc.).

> [!warning] Production deploy is missing `stt-worker`
> This note describes **dev** compose (`docker-compose.yml`). The separate production compose (`docker-compose.prod.yml`) has no `stt-worker` service at all — only `finalize-worker`, `ai-analysis-worker`, and `ai-task-agent-worker` (plus `llama-server`/`kafka-ui` intentionally excluded per the file's own header comment, which does not mention `stt-worker`). `finalize-worker` runs a different consumer (`audio.session.finalize`) than `stt-worker` (`audio.raw.chunks`, `ai.analysis.requests`) — it is not a replacement. Unless something outside this compose file runs `stt-worker` separately, production has no consumer for the Kafka audio-transcription topics described below. See [[Deploy — Production Compose]] and flagged to the user as a probable gap, not fixed here.

## Related

- [[Audio System — Operations]] — bring-up + troubleshooting
- [[Audio System — Plan]] — design rationale
- [[Audio System — Phase 1 Status]] — what's wired today
- [[AI Analysis — Local LLM]] — llama-server tuning + model swap
- [[Audio System — Recorder Hardening]] — front-end recorder lifecycle + auth
- [[Deploy — Production Compose]] — production compose topology (different service set)
