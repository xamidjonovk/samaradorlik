---
title: Audio System — Operations
tags:
  - audio
  - operations
  - runbook
  - troubleshooting
date: 2026-05-13
status: live
---

# Operations Runbook

Bring-up + troubleshooting for the audio pipeline. Pair with [[Audio System — Docker Services]].

## First-time bring-up

```bash
# 1. Bring up all infra + workers
docker compose up -d

# 2. Wait for kafka + minio + postgres healthy
docker compose ps

# 3. Create the audio MinIO bucket (one time)
docker exec hokimiyat_minio sh -c \
  'mc alias set local http://localhost:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" \
   && mc mb -p local/audio-chunks'

# 4. Run alembic migrations (creates audio_sessions, audio_chunks, audio_transcripts)
docker exec hokimiyat_api alembic upgrade head

# 5. Verify Kafka topics
docker exec hokimiyat_kafka kafka-topics --bootstrap-server localhost:29092 --list | grep audio
```

Expected topic list:

```
audio.raw.chunks
audio.transcripts.partial
audio.transcripts.final
audio.transcription.jobs
ai.analysis.requests
ai.task.commands
```

## Smoke test

1. Login at `https://<host>/login`
2. Sidebar → 🎙️ **Yig'ilishlar**
3. Click **Start Recording**
4. Browser shows screen-share picker → pick a tab/window → **check "Share tab audio"** → Share
5. Speak for ≥10 s
6. Live transcript should appear within ~30 s (whisper cold-start)
7. Click **Stop**
8. AI analysis fires within ~10 s; new tasks land on `/tasks`

## Troubleshooting matrix

> [!warning] When the recorder reports an error, check **API logs first** (`docker logs hokimiyat_api --tail 50`) — the SW masks status codes behind generic strings.

| Symptom | HTTP code | Root cause | Fix |
|---|---|---|---|
| `Could not capture system audio: No supported` | n/a (browser) | `getDisplayMedia({ video: false })` rejected by Chromium | Already fixed (commit `da28990`); requires `video: true` |
| Chunks pending in IDB, never sent | n/a | Service Worker not registered or token missing | Check `navigator.serviceWorker.getRegistrations()` in DevTools; verify `access_token` cookie exists |
| Session ends in `ERROR` `"no chunks in MinIO for session=..."` despite recording audio | n/a | **Root cause (2026-07-03, fixed):** startup race in `audio-upload-sw.js`. `useAudioUploadSW`'s SW registration + first `auth/token` postMessage happens asynchronously (`Cookies.get` → dynamic `import(authStore)` → `postMessage`), which can race `MediaRecorder`'s first chunk (`CHUNK_INTERVAL_MS` ≈ 2s). `runUploadPass()` used to `return` silently with **nothing scheduled to retry** when `authToken` was still `null` — the chunk sat in IndexedDB, invisible, until an unrelated ~60s token-refresh broadcast woke the uploader. For meetings shorter than that window, `PATCH /end` already fired by then, so the late `POST /chunks` got a correct-but-useless `409` and was dropped. `audio_chunks` DB table shows 0 rows the whole session in this failure mode (confirms it's not a MinIO-side bug — the chunk never even got a DB row). | Fixed in `frontend/public/audio-upload-sw.js`: `runUploadPass()` now calls `scheduleUpload(NO_TOKEN_RETRY_MS)` (1s) instead of returning silently when there's no token yet. Diagnose a recurrence: `docker logs hokimiyat_api -t | grep <session_id>` — look for `POST .../chunks` timestamps arriving *after* `PATCH .../end` with `409`. |
| `POST /audio/sessions/{id}/chunks` 404 | 404 | Either router not mounted, **or** session row missing in DB | (a) confirm `app/main.py` includes `audio.router`; (b) confirm browser called `POST /audio/sessions` first and uses returned id |
| Same as above but path is `/audio/...` not `/v1/audio/...` | 404 | SW URL missing `/v1` prefix | Already fixed; SW now writes `/api/v1/audio/...` |
| 503 "Audio storage unavailable" | 503 | MinIO put failed; bucket missing or creds wrong | Create `audio-chunks` bucket; verify `MINIO_*` env in `api` container |
| 503 "Event bus unavailable" | 503 | Kafka produce failed | `docker compose ps kafka` healthy? topics created? `docker logs hokimiyat_kafka` |
| 401 on chunk POST | 401 | Access token expired and SW not refreshed | `useAudioUploadSW` re-pushes token every 60 s; force refresh by re-visiting `/meetings` |
| 409 "Session is processing" | 409 | Trying to upload after session ended | Start a new session; old session is read-only |
| 400 "Checksum mismatch" | 400 | Chunk corrupted in transit | SW retries; if persistent, inspect `audioChunkQueue.computeChecksum` |
| Live transcript empty after Stop | n/a | `stt-worker` not consuming | `docker logs hokimiyat_stt_worker --tail 100`; verify whisper model loaded |
| Transcript text in wrong language (ru/tr instead of uz) | n/a | `WHISPER_LANGUAGE` not set → faster-whisper auto-detect mislabels Uzbek | Set `WHISPER_LANGUAGE=uz` in stt-worker env, restart worker. Default since 2026-05-07. See [[Audio System — STT Language Fix]] |
| AI tasks not created | n/a | `ai-analysis-worker` failing — likely missing `ANTHROPIC_API_KEY` | Set in `.env`; `docker compose restart ai-analysis-worker` |
| `GET /utterances` returns **422** `"Transcription failed: audio_too_short"` | 422 | Recording was < ~5 s of actual audio (opus < 10 000 bytes). Gemini call was skipped deliberately. | Check `audio_sessions.error_reason`. Re-record with speech. |
| `GET /utterances` returns **422** `"Transcription failed: gemini_empty_response"` | 422 | Gemini returned 0 utterances and empty text after 5 in-call retries — genuinely silent/near-silent recording. `gemini_client.py` now logs `finish_reason`/`safety_ratings` per attempt; if `finish_reason=STOP` across all attempts (as opposed to `SAFETY`/`RECITATION`/etc.), this is confirmed real silence, not a block. | Inspect raw audio in MinIO (`audio-chunks/sessions/{id}/`), or check `docker logs hokimiyat_finalize_worker \| grep finish_reason` for the session. Re-record with audible speech. See [[Audio System — Gemini Migration]] and bd issue `samaradorlik-2v5` (pre-flight silence check follow-up). |
| `GET /utterances` returns **422** `"Transcription failed: gemini_blocked_<reason>"` | 422 | **New (2026-07-03).** Gemini returned empty text with a non-`STOP` `finish_reason` (e.g. `SAFETY`, `RECITATION`, `PROHIBITED_CONTENT`, `MAX_TOKENS`). Previously this was indistinguishable from `gemini_empty_response` because `response.text`/`finish_reason` were never both inspected together. | Check `docker logs hokimiyat_finalize_worker \| grep finish_reason` for `safety_ratings` detail. Not fixable by retry alone if content is genuinely flagged; escalate for prompt/content review. |
| `GET /utterances` returns **422** with `error_reason` set | 422 | Finalize failed permanently; reason code stored in `audio_sessions.error_reason`. | `SELECT error_reason FROM audio_sessions WHERE id='...'` then triage by code. |
| `GET /utterances` returns **404** `"No utterances available"` | 404 | Session is `done` but transcript row has no utterances yet (race), or session is still processing. | Wait and retry; if session shows `done` and the gap persists, check finalize-worker logs. |
| Finalize-worker logs `"ffmpeg merge+encode failed"` | n/a | ffmpeg not in worker image, or chunk files are corrupt. | Confirm `docker exec hokimiyat_finalize_worker ffmpeg -version` succeeds. Rebuild image if missing. |

## Quick diagnostic commands

```bash
# All audio services status
docker compose ps api stt-worker ai-analysis-worker kafka minio postgres

# API audio routes only
docker logs hokimiyat_api --tail 100 2>&1 | grep -E "POST|PATCH" | grep audio

# Kafka topic offsets (ensure messages flowing)
docker exec hokimiyat_kafka kafka-consumer-groups --bootstrap-server localhost:29092 --all-groups --describe

# MinIO contents
docker exec hokimiyat_minio mc ls local/audio-chunks/sessions

# Alembic head matches code
docker exec hokimiyat_api alembic current
```

## Reset state during dev

> [!warning] Destructive — clears all audio data
>
> ```bash
> # Browser side: clear IDB queue (DevTools → Application → IndexedDB → audio_chunk_queue → Delete)
> # Or programmatically:
> import { destroyDB } from "@/lib/audioChunkQueue";
> await destroyDB();
>
> # Server side
> docker exec hokimiyat_postgres psql -U hokimiyat -d hokimiyat -c \
>   "TRUNCATE audio_transcripts, audio_chunks, audio_sessions CASCADE;"
> docker exec hokimiyat_minio mc rb --force local/audio-chunks && \
>   docker exec hokimiyat_minio mc mb local/audio-chunks
> docker exec hokimiyat_kafka kafka-topics --bootstrap-server localhost:29092 \
>   --delete --topic 'audio\..*'
> docker compose restart kafka  # topics auto-recreate from KAFKA_CREATE_TOPICS
> ```

## Utterances endpoint — 422 vs 404

`GET /api/v1/audio/sessions/{id}/utterances` uses two distinct non-2xx codes:

| Code | Condition | What to do |
|---|---|---|
| **422** | `session.status == ERROR` | Transcription failed permanently. `detail` contains `"Transcription failed: {error_reason}"`. Query `audio_sessions.error_reason` for the full code. |
| **404** | Session not found, **or** session is `done`/in-progress but no utterances row yet | Retry or check finalize-worker progress. |

> [!note] 422 is intentional for permanent failures
> Previously the endpoint returned bare 404 with no reason even for permanently-failed sessions. The 422 + `error_reason` field lets the reviewer UI surface a meaningful error message without a separate status call.

## Migration gotchas (encountered + fixed)

> [!warning] Audio migration shipped with broken `down_revision`
> `a1b2c3d4e5f6` originally pointed to `f3d4e5a6b7c8` which never existed in this repo. Result: alembic showed two heads (`b1c2d3e4f5a6` and `c1d2e3f4a5b6`) and `alembic upgrade head` refused to run with "Multiple head revisions". **Fix:** re-parented to `c1d2e3f4a5b6` (commit included this session).

> [!warning] `sa.Enum(create_type=False)` not honored by alembic
> Generic `sa.Enum` always auto-emits `CREATE TYPE` before `CREATE TABLE` even with `create_type=False`. Combined with our explicit `op.execute("CREATE TYPE ...")` this triggered `DuplicateObjectError: type "audiosessionstatus" already exists` even though `\dT audio*` showed zero types. **Fix:** switched the enum columns in the migration to `postgresql.ENUM(..., create_type=False)` (the dialect-specific class actually honors the flag) and wrapped the explicit `CREATE TYPE` in `DO $$ ... EXCEPTION WHEN duplicate_object THEN null; END $$;` for idempotence.

> [!note] Migration g1h2i3j4k5l6 — `audio_sessions.error_reason` (2026-05-13)
> Adds `error_reason VARCHAR(255) nullable` to `audio_sessions`. Populated on permanent finalize failure (e.g. `audio_too_short`, `gemini_empty_response`). `down_revision = f0a1b2c3d4e5`. Run `alembic upgrade head` after pulling commit `8b10dc8`.

> [!note] Recovering after a half-applied audio migration
> If you ever see `audiosessionstatus already exists` plus zero `audio_*` tables, drop the orphan enums first then re-run upgrade:
>
> ```bash
> docker exec hokimiyat_postgres psql -U hokimiyat -d hokimiyat -c \
>   "DROP TYPE IF EXISTS audiosessionstatus CASCADE; DROP TYPE IF EXISTS audiochunkstatus CASCADE;"
> docker exec hokimiyat_api alembic upgrade head
> ```

## Known issues / TODO

- `audio-chunks` bucket not in `MINIO_DEFAULT_BUCKETS` — must be created manually on first boot
- No retention policy on `audio.raw.chunks` — set `retention.ms` if disk pressure
- SW upload back-off cap not validated under multi-hour offline scenarios
- WS transcript channel does not enforce session ownership at broadcast time

## Related

- [[Audio System — Plan]]
- [[Audio System — Docker Services]]
- [[Audio System — Phase 1 Status]]
- [[Session Auth — Plan]] — SW chunk-upload 403 data-loss risk during meetings > 60 min
- [[Session Auth — Status]] — tracks projects-lvco (SW token bridge fix)
