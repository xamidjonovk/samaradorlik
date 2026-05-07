---
title: Audio System — Phase 1 Status
tags:
  - audio
  - status
  - phase-1
date: 2026-05-07
status: in-progress
---

# Phase 1 Status (2026-05-07)

End-to-end pipeline shipped + wired. See [[Audio System — Plan]] for design and [[Audio System — Docker Services]] for runtime setup.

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

## API surface

| Method | Path | Purpose | Auth |
|---|---|---|---|
| POST | `/api/v1/audio/sessions` | Create session, returns `{id, status, ...}` | Bearer |
| POST | `/api/v1/audio/sessions/{id}/chunks` | Upload one Opus/WebM chunk; ACK only after Kafka commit | Bearer |
| PATCH | `/api/v1/audio/sessions/{id}/end` | Mark session PROCESSING + emit `ai.analysis.requests` | Bearer |

## Gotchas

> [!warning] Stale IDB chunks from earlier sessions
> If you tested before the wiring fix, IDB still holds chunks tagged with locally-generated UUIDs. They will 404 forever. Clear via DevTools → Application → IndexedDB → `audio_chunk_queue` → delete database, or call `destroyDB()` from `audioChunkQueue.ts`.

> [!warning] System-audio requires Chromium + tab/window with audio
> Safari and Firefox have no `getDisplayMedia` audio. Code falls back to mic-only. In Chrome the user **must check "Share tab audio"** in the picker — otherwise no system audio captured (mic still records).

> [!warning] First STT chunk is slow
> `stt-worker` lazy-loads the whisper model on first message. With `WHISPER_MODEL_SIZE=base` on CPU/int8 expect ~30 s before partial transcripts begin to flow.

## Untested

- Alembic upgrade against a fresh DB (only run incrementally)
- WS transcript channel routing for sessions belonging to other users (RBAC)
- AI analysis worker behavior with empty transcript
- SW retry back-off after extended offline periods (>30 min)

## Related

- [[Audio System — Plan]]
- [[Audio System — Tasks]]
- [[Audio System — Docker Services]]
- [[Audio System — Operations]]
