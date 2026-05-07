---
title: Audio System — Docker Services
tags:
  - audio
  - infrastructure
  - docker
  - kafka
  - minio
date: 2026-05-07
status: live
---

# Docker Services for Audio Pipeline

Source of truth: `docker-compose.yml` at repo root. Three new long-running services were added for audio. Existing services (`postgres`, `redis`, `kafka`, `minio`, `api`, `nginx`, `celery-worker`, `celery-beat`, `next-app`, `zookeeper`) are reused as-is.

## New services

### `stt-worker` (`hokimiyat_stt_worker`)

Speech-to-text via [faster-whisper](https://github.com/SYSTRAN/faster-whisper). Standalone async runner — no Celery broker overhead — runs two consumer coroutines in one event loop so the whisper model is loaded once per process.

| Field | Value |
|---|---|
| Image | built from `./backend/Dockerfile` |
| Command | `python scripts/run_stt_worker.py` |
| Consumes | `audio.raw.chunks`, `ai.analysis.requests` |
| Produces | `audio.transcripts.partial`, `audio.transcripts.final` |
| Reads from | MinIO bucket `audio-chunks` (presigned URL) |
| Writes to | Postgres (`audio_transcripts`, `audio_sessions`) |
| Volume | `stt_model_cache:/root/.cache/huggingface` |
| Env (whisper) | `WHISPER_MODEL_SIZE=base`, `WHISPER_DEVICE=cpu`, `WHISPER_COMPUTE_TYPE=int8` |
| GPU | Override `WHISPER_DEVICE=cuda` + `WHISPER_COMPUTE_TYPE=float16` in `.env` |

### `ai-analysis-worker` (`hokimiyat_ai_analysis_worker`)

Reads finalised transcripts, calls Anthropic API, emits structured task commands.

| Field | Value |
|---|---|
| Image | built from `./backend/Dockerfile` |
| Command | `python scripts/run_ai_analysis_worker.py` |
| Consumes | `audio.transcripts.final` |
| Produces | `ai.task.commands` |
| Env | `ANTHROPIC_API_KEY` (blank in dev = no-op), `AI_MODEL=claude-3-5-haiku-20241022` |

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
| `WHISPER_MODEL_SIZE` | `base` | stt-worker | tiny / base / small / medium / large-v3 |
| `WHISPER_DEVICE` | `cpu` | stt-worker | `cuda` if GPU |
| `WHISPER_COMPUTE_TYPE` | `int8` | stt-worker | `float16` for GPU |
| `WHISPER_LANGUAGE` | `uz` | stt-worker | ISO-639-1 code passed to faster-whisper. Skip whisper auto-detect (mislabels Uzbek as ru/tr). See [[Audio System — STT Language Fix]]. |
| `ANTHROPIC_API_KEY` | empty | ai-analysis-worker | required for non-dev runs |
| `AI_MODEL` | `claude-3-5-haiku-20241022` | ai-analysis-worker | model id |

## Volumes

| Volume | Mount | Purpose |
|---|---|---|
| `kafka_data` | `/var/lib/kafka` | broker durability |
| `minio_data` | `/data` | object store |
| `postgres_data` | `/var/lib/postgresql/data` | db durability |
| `stt_model_cache` | `/root/.cache/huggingface` | avoid re-downloading whisper on every restart |

## Network

All audio services share the external `hokimiyat_network` bridge. Inside the network they address each other by service name (`kafka`, `minio`, `api`, etc.).

## Related

- [[Audio System — Operations]] — bring-up + troubleshooting
- [[Audio System — Plan]] — design rationale
- [[Audio System — Phase 1 Status]] — what's wired today
