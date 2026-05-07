---
title: Audio System — Phase 1 Status
tags:
  - audio
  - status
  - phase-1
date: 2026-05-07
status: shipped
---

# Phase 1 Status (2026-05-07)

End-to-end pipeline shipped + wired + hardened. Browser → IDB → SW → API → MinIO → Kafka → STT → AI → Task rows. Live waveform + transcript on `/meetings`. Mic-only by default; system-audio opt-in via getDisplayMedia. See [[Audio System — Plan]] for design and [[Audio System — Docker Services]] for runtime setup.

## What shipped

```mermaid
graph LR
    A[AudioRecorder.tsx] -->|getDisplayMedia + getUserMedia| B[useAudioRecorder]
    B -->|Opus chunk every 2s| C[useAudioUploadSW]
    C -->|enqueue| D[(IndexedDB)]
    C -->|trigger| E[audio-upload-sw.js]
    E -->|POST /api/v1/audio/sessions/:id/chunks| F[FastAPI /audio]
    F -->|MinIO put| G[(audio-chunks bucket)]
    F -->|Kafka send_and_wait| H[audio.raw.chunks]
    F -->|201 ACK| E
    E -->|delete record| D
    H --> I[stt-worker]
    I -->|whisper| J[audio.transcripts.partial]
    I -->|whisper| K[audio.transcripts.final]
    K --> L[ai-analysis-worker]
    L -->|Anthropic| M[ai.task.commands]
    M --> N[task-agent-worker]
    N -->|create Task rows| O[(postgres tasks table)]
    J --> P[WebSocket]
    P --> Q[LiveTranscriptPanel.tsx]
    B -->|mergedStream FFT| R[AudioVisualizer.tsx]
    R -->|silence detect| S[Auto-stop after holdoff]
```

## BD issue → code mapping

| BD ID | Status | Where |
|---|---|---|
| `projects-t3u6` Kafka topics | ✓ closed | `backend/app/shared/kafka/producer.py` (Topics class), `docker-compose.yml` (KAFKA_CREATE_TOPICS) |
| `projects-ednt` MinIO storage | ✓ closed | `backend/app/domains/audio/storage.py`, bucket `audio-chunks` |
| `projects-ctk0` FastAPI ingest | ✓ closed | `backend/app/domains/audio/api.py`, mounted at `/v1/audio` in `app/main.py` |
| `projects-i33a` STT worker | ✓ closed | `backend/scripts/run_stt_worker.py`, service `stt-worker` |
| `projects-xfla` AI analysis | ✓ closed | `backend/scripts/run_ai_analysis_worker.py`, service `ai-analysis-worker` |
| `projects-im32` IndexedDB queue | ✓ closed | `frontend/src/lib/audioChunkQueue.ts`, `hooks/use-audio-chunk-queue.ts` |
| `projects-ht61` SW uploader | ✓ closed | `frontend/public/audio-upload-sw.js`, `lib/audioUploadSW.ts`, `hooks/use-audio-upload-sw.ts` |
| `projects-27aq` Browser recorder | ✓ closed | `frontend/src/hooks/use-audio-recorder.ts`, `components/AudioRecorder.tsx` |
| `projects-u0qb` Live transcript UI | ✓ closed | `frontend/src/components/LiveTranscriptPanel.tsx`, `hooks/use-transcript-stream.ts` |
| `projects-s1pj` Task agent | ✓ closed | `backend/scripts/run_task_agent_worker.py` |

## Wiring fixes applied this session

> [!warning] Subagents reported "done" but left work stranded
> Three issues (`ednt`, `ctk0`, `27aq`) had untracked files only — closed the bd issues, but `git status` showed 1361 LoC outside git. Fix commit: `16f6407 feat(audio): wire phase-1 pipeline end-to-end`.

| Fix | File | Why |
|---|---|---|
| Register audio router | `backend/app/main.py` | Without `api_router.include_router(audio.router)` every `/audio/*` returned 404 |
| Import audio models in alembic | `backend/alembic/env.py` | Without it autogen would not see audio tables |
| Mount recorder on a route | `frontend/src/app/(app)/meetings/page.tsx` | New `/meetings` page hosts `AudioRecorder` |
| Sidebar nav item | `frontend/src/app/(app)/layout.tsx` | Added "🎙️ Yig'ilishlar" → `/meetings` |
| Register SW on visit | `meetings/page.tsx` `useEffect` | `audio-upload-sw.js` registered with `access_token` from cookie |
| `getDisplayMedia` spec compliance | `hooks/use-audio-recorder.ts` | Chrome rejects `video: false` with `NotSupportedError`. Now requests `video: true`, drops video tracks immediately, falls back to mic-only on cancel/unsupported |
| Wrong SW URL | `public/audio-upload-sw.js` | Was `/api/audio/...` → 404. Now `/api/v1/audio/...` |
| No server session created | `components/AudioRecorder.tsx` | Browser invented a UUID locally; SW POSTed chunks for a session with no DB row → 404 "Session not found". Now `POST /audio/sessions` first, use server id |
| SW never triggered | `components/AudioRecorder.tsx` | Used `useAudioChunkQueue` (IDB only). Switched to `useAudioUploadSW` which writes IDB **and** signals SW |
| End session call | `components/AudioRecorder.tsx` | Stop now `PATCH /audio/sessions/:id/end` to fire AI analysis |

## Hardening fixes (post-wiring, same day)

| Fix | File | Why |
|---|---|---|
| Repair alembic chain | `backend/alembic/versions/...audio.py` | `down_revision` pointed to non-existent `f3d4e5a6b7c8` → two heads. Reparented to `c1d2e3f4a5b6`. Switched to `postgresql.ENUM(create_type=False)` + idempotent `DO $$ ... CREATE TYPE`. Plain `sa.Enum(create_type=False)` is silently ignored — alembic emits `CREATE TYPE` before `CREATE TABLE` and fails on second run. |
| Enum value vs name mismatch | `backend/app/domains/audio/models.py` | SA defaults to sending Python enum **name** (`RECORDING`), Postgres expects enum **value** (`recording`). Added `values_callable=lambda e: [m.value for m in e]` to every enum column. |
| Stale closure on sessionId | `frontend/src/hooks/use-audio-upload-sw.ts`, `components/AudioRecorder.tsx` | `setSessionId` then `recorder.start()` in same tick captured old uploader closure → chunks got null sessionId. Now mirror sessionId into a ref and read it at chunk-enqueue time, not at hook bind time. |
| Mic-only mode + drain | `components/AudioRecorder.tsx`, `hooks/use-audio-recorder.ts` | `/meetings` defaults to `micOnly` (no system-audio prompt). On Stop, wait 1.5 s for in-flight chunks to drain before `PATCH /end` so AI analysis sees the tail. SW now drops 404/409/410 (late chunks after end). |
| Live waveform + silence detect | `components/AudioVisualizer.tsx`, `hooks/use-audio-recorder.ts` | 32-bar canvas FFT off the merged stream. Silence threshold 6/255 with 1.2 s holdoff before flagging silence. Visual feedback that mic is hot; surfaces stuck/muted-track bugs at a glance. |

## Reliability hardening (later same day)

Three loss / overload vectors discovered during sustained recording; all fixed.

| Fix | Files | Why |
|---|---|---|
| Graceful stop (drain before end) | `hooks/use-audio-recorder.ts`, `components/AudioRecorder.tsx` | Old code waited a fixed 1.5 s after Stop, then `PATCH /end`. The race was real — trailing chunks that hadn't yet uploaded got 409 (session already finalised) and were dropped. New: `recorder.stop()` is async, awaits `MediaRecorder.onstop` + the final `ondataavailable`'s `onChunk(...)` promise → trailing chunk guaranteed in IDB before tear-down. `handleStop()` then polls `getBySession(sessionId)` every 200 ms, nudging `triggerSWUpload()`, until the queue is empty (or a 30 s safety cap is hit). UI shows "Finalizing — uploading remaining chunks…" + an amber notice on timeout. |
| SW upload pass — loop until empty | `public/audio-upload-sw.js` | `runUploadPass` snapshotted pending chunks once, iterated, exited. While `isUploading=true`, every `TRIGGER_UPLOAD` was no-op'd by the `scheduleUpload` debounce. Result: chunks produced during a slow upload had to wait for the *next* MediaRecorder tick to fire a fresh pass — accumulating into multi-chunk bursts that overloaded nginx. New: outer `while (true)` re-fetches pending after every batch + filters out chunks currently in exp-backoff. Loop exits only when the queue is empty (or every remaining chunk is in back-off, in which case the back-off timer re-triggers a pass). |
| Idempotent chunk ingest — no double-store on retry | `backend/app/domains/audio/{models,api}.py`, alembic `e1f2a3b4c5d6` | A transient 503 (Kafka produce timeout) caused the SW to retry the same `(session_id, sequence)` pair. Server happily inserted a duplicate `audio_chunks` row with a fresh `chunk_id`, ran MinIO put twice, emitted Kafka twice → STT transcribed twice → AI saw double text → duplicate task candidates. New: `UniqueConstraint(session_id, sequence)` + API pre-check. QUEUED match → return prior 201 ACK with the original `chunk_id` and `minio_key`, skipping MinIO and Kafka entirely. PENDING/STORED/ERROR match (a prior attempt that crashed mid-way) → delete + recreate so the constraint doesn't reject. |

## API surface

| Method | Path | Purpose | Auth |
|---|---|---|---|
| POST | `/api/v1/audio/sessions` | Create session, returns `{id, status, ...}` | Bearer |
| POST | `/api/v1/audio/sessions/{id}/chunks` | Upload one Opus/WebM chunk; ACK only after Kafka commit | Bearer |
| PATCH | `/api/v1/audio/sessions/{id}/end` | Mark session PROCESSING + emit `ai.analysis.requests` | Bearer |
| GET | `/api/v1/audio/sessions` | Paginated session list with `has_transcript` flag | Bearer |
| GET | `/api/v1/audio/sessions/{id}/audio` | Stream merged Opus/WebM for playback | Bearer |
| GET | `/api/v1/audio/sessions/{id}/transcript` | Ordered segments with start/end/word_timestamps | Bearer |

> [!success] POST `/sessions/{id}/chunks` is now idempotent
> Re-sending a chunk with the same `(session_id, sequence)` pair returns the original 201 ACK without re-executing MinIO put or Kafka produce. Required by the SW retry path; closes a duplicate-store loss vector that was producing double STT runs and double AI tasks.

## Gotchas

> [!warning] Stale IDB chunks from earlier sessions
> If you tested before the wiring fix, IDB still holds chunks tagged with locally-generated UUIDs. They will 404 forever. Clear via DevTools → Application → IndexedDB → `audio_chunk_queue` → delete database, or call `destroyDB()` from `audioChunkQueue.ts`.

> [!warning] System-audio requires Chromium + tab/window with audio
> Safari and Firefox have no `getDisplayMedia` audio. Code falls back to mic-only. In Chrome the user **must check "Share tab audio"** in the picker — otherwise no system audio captured (mic still records).

> [!warning] First STT chunk is slow
> `stt-worker` lazy-loads the whisper model on first message. With `WHISPER_MODEL_SIZE=base` on CPU/int8 expect ~30 s before partial transcripts begin to flow.

> [!warning] Whisper auto-detect mislabels Uzbek
> Without `WHISPER_LANGUAGE`, faster-whisper tags short Uzbek chunks as Russian or Turkish. Default is now `uz` (env → `Settings` → call site, fixed 2026-05-07). See [[Audio System — STT Language Fix]].

> [!warning] Subagent file-tracking discipline
> Subagents close bd issues but routinely leave files **untracked** — always `git status` after a multi-issue subagent run. Lost a docs/overview/ batch this session that had to be recovered from disk.

> [!note] Alembic enum gotcha — re-runs
> If you `downgrade base` and re-`upgrade head`, the second run will fail with `type ... already exists` unless the migration uses `postgresql.ENUM(create_type=False)` **and** wraps `CREATE TYPE` in a `DO $$ ... IF NOT EXISTS` block. Both are now applied.

## Loss vectors — audited

After the reliability hardening fixes above, the loss surface is documented end-to-end.

| Vector | Loss? | Why |
|---|---|---|
| Network drop mid-upload | No | fetch fails → SW exp-backoff retry. IDB persists the chunk. |
| SW evicted by browser | No | IDB persists. Next page load / `TRIGGER_UPLOAD` wakes SW, resumes. |
| Tab close mid-recording (user reopens) | No | IDB survives close. SW picks up pending chunks on next visit. |
| MediaRecorder Stop button | No | Graceful stop awaits final `ondataavailable` + `onChunk(...)` → IDB has the trailing chunk before tear-down. |
| Server crash between MinIO put + 201 | No (idempotent) | 503 → SW retries → server pre-check sees prior QUEUED row → returns original ACK without re-emitting. |
| Auth 401/403 mid-session | No | Chunk stays pending; new token from cookie refresher triggers next pass. |
| Drain timeout (30 s) on Stop | Possible (rare) | If a chunk is stuck in long back-off when Stop fires, the cap may finalise the session before that chunk lands. UI shows the remaining count. |
| Permanent 4xx (400 corrupt / 410 deleted) | By design | SW drops to avoid infinite retry. |
| User never reopens tab after closing mid-record | Yes | IDB orphaned, session never PATCH-ended. Phase-2 `8lo4` (background recording) reduces but does not eliminate this. |
| `enqueue()` IDB write fails | Yes (rare) | Storage quota exceeded or site data cleared. Logged + chunk dropped. |
| Browser clears site data | Yes | IDB wiped. Out of scope for app fixes. |

## Untested

- WS transcript channel routing for sessions belonging to other users (RBAC)
- AI analysis worker behavior with empty transcript
- SW retry back-off after extended offline periods (>30 min)
- Concurrent recording from two tabs same user (session collision behavior)
- Idempotent ingest under truly concurrent retries (UniqueConstraint will catch the second insert and the API will need to handle the IntegrityError gracefully — currently the pre-check is the primary path)

## Tested this session

- Alembic upgrade against a fresh DB (idempotent on full down/up cycle)
- End-to-end: record on `/meetings` → live transcript appears → Stop → Tasks created from speech

## Related

- [[Audio System — Plan]]
- [[Audio System — Tasks]]
- [[Audio System — Docker Services]]
- [[Audio System — Operations]]
