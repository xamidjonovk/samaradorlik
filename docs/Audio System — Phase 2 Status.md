---
title: Audio System — Phase 2 Status
tags:
  - audio
  - status
  - phase-2
date: 2026-05-07
status: in-progress
---

# Phase 2 Status (2026-05-07)

Phase 2 = "Human Review + Desktop". 2 of 5 tasks shipped today (`bhvq` + `asmk`). 3 still open: `8lo4`, `plii`, `t8ve`.

See [[Audio System — Plan]] for design, [[Audio System — Phase 1 Status]] for the underlying pipeline, and [[Audio System — Human Review Gate]] for the review-gate deep dive.

## Progress

| BD ID | Task | Status | Where |
|---|---|---|---|
| `projects-bhvq` | Human review UI — approve AI tasks before save | ✓ shipped | `backend/app/domains/audio/{models,api,schemas}.py`, `backend/app/celery/tasks/ai_task_agent_worker.py`, `frontend/src/components/AiTaskReviewPanel.tsx`, migration `c2d3e4f5a6b7`. See [[Audio System — Human Review Gate]]. |
| `projects-asmk` | Audio playback with transcript sync | ✓ shipped | New endpoints `GET /audio/sessions`, `GET /audio/sessions/{id}/audio`, `GET /audio/sessions/{id}/transcript`. New page `frontend/src/app/(app)/meetings/[id]/page.tsx`. STT now emits per-word timestamps. Migration `d1a2b3c4e5f6`. |
| `projects-8lo4` | Background recording — capture when minimized | ○ open | Likely SW keepalive + page-visibility handling. Mostly browser-side. |
| `projects-plii` | Tauri desktop app — wrap Next.js for native audio | ○ open | Architectural shift. Introduces Rust/Tauri build pipeline + native packaging. |
| `projects-t8ve` | SQLite local queue inside Tauri | ● blocked by `plii` | Replaces IndexedDB queue with SQLite via Tauri sql plugin. |

## What shipped today

```mermaid
graph TB
    subgraph "Phase 2 review gate (bhvq)"
        A1[ai-analysis-worker] --> A2{AI_TASK_REVIEW_MODE}
        A2 -- true --> A3[(ai_task_candidates pending_review)]
        A3 --> A4[AiTaskReviewPanel /meetings]
        A4 -->|approve| A5[(tasks table)]
        A4 -->|reject| A6[candidate rejected]
    end
    subgraph "Phase 2 playback (asmk)"
        B1[(audio_chunks MinIO)] --> B2[GET /audio/sessions/:id/audio]
        B3[(audio_transcripts + word_timestamps)] --> B4[GET /audio/sessions/:id/transcript]
        B2 --> B5[/meetings/:id page]
        B4 --> B5
        B5 -->|currentTime tick| B6[Active word highlight + auto-scroll]
        B5 -->|click word| B7[seek audio]
    end
```

### Review gate (`projects-bhvq`)

Default flag `AI_TASK_REVIEW_MODE=true` — analysis worker now writes `AiTaskCandidate(pending_review)` rows instead of live `Task` rows. Reviewer hits the panel that mounts on `/meetings` after session end → approve / edit / reject. Approve reuses worker's existing `_parse_deadline` + `_resolve_assignees` so no validation drift.

Full breakdown in [[Audio System — Human Review Gate]].

### Playback + transcript sync (`projects-asmk`)

- Backend streams the merged audio for a session by concatenating MinIO chunks in sequence order via `StreamingResponse`.
- STT worker now passes `word_timestamps=True` to faster-whisper. `AudioTranscript` got 4 nullable additive columns: `word_timestamps` (JSONB), `start_time` (Float), `end_time` (Float), `chunk_sequence` (Int). Older rows with NULL fall back to segment-level highlighting only.
- Frontend `/meetings/[id]` page binds an `<audio>` element. `currentTime` updates drive word-level highlight via `WordToken`. Click a word → seek. Active segment auto-scrolls. Sessions list on `/meetings` routes into the detail page.

Session-relative time per segment computed as `chunk_sequence * 2 + offset_in_chunk` (chunks are 2-second Opus blobs).

## API surface added in phase 2

| Method | Path | Purpose | Phase 2 task |
|---|---|---|---|
| GET | `/api/v1/audio/candidates` | List AI-extracted task candidates | bhvq |
| POST | `/api/v1/audio/candidates/{id}/approve` | Approve + create Task | bhvq |
| POST | `/api/v1/audio/candidates/{id}/reject` | Reject with reason | bhvq |
| GET | `/api/v1/audio/sessions` | Paginated session list with `has_transcript` | asmk |
| GET | `/api/v1/audio/sessions/{id}/audio` | Stream merged Opus/WebM for playback | asmk |
| GET | `/api/v1/audio/sessions/{id}/transcript` | Ordered segments with word timestamps | asmk |

Existing phase-1 surface (`POST /audio/sessions`, `POST /audio/sessions/{id}/chunks`, `PATCH /audio/sessions/{id}/end`) is unchanged.

## Schema migrations added

| Migration | Adds |
|---|---|
| `c2d3e4f5a6b7_add_ai_task_candidates` | `ai_task_candidates` table + `aitaskcandidatestatus` enum (pending_review / approved / rejected) |
| `d1a2b3c4e5f6_add_word_timestamps` | 4 nullable columns on `audio_transcripts`: `word_timestamps` jsonb, `start_time` float, `end_time` float, `chunk_sequence` int |
| `e1f2a3b4c5d6_add_audio_chunk_idempotency` | Defensive de-dup of any existing `(session_id, sequence)` collisions, then `UniqueConstraint(session_id, sequence)` on `audio_chunks` named `uq_audio_chunks_session_sequence`. Backs the idempotent ingest fix in [[Audio System — Phase 1 Status]]. |

All three follow phase-1 alembic rules: `postgresql.ENUM(create_type=False)`, idempotent `DO $$` blocks, single-head chain, `values_callable` on enum cols.

## Config flags

| Var | Default | Effect |
|---|---|---|
| `AI_TASK_REVIEW_MODE` | `true` | When true, AI candidates land in review queue. When false, original phase-1 auto-create behavior. Set in `backend/app/shared/core/config.py`. |

## Gotchas

> [!warning] Older sessions lack word timestamps
> Transcripts produced before migration `d1a2b3c4e5f6` have NULL `word_timestamps`. Detail page falls back to segment-level click-to-seek for those — word-level highlight only works for sessions recorded after the migration.

> [!warning] Streaming endpoint sequence-orders by chunk index
> `GET /audio/sessions/{id}/audio` concatenates chunks **in sequence order** from MinIO. If a chunk is missing (upload failed permanently — 400/404/409/410 path) the audio will skip that span without warning. The transcript timestamps will still be correct relative to the original recording, so playback may feel off-sync at gaps. Consider a follow-up that flags missing-chunk gaps in the UI.

> [!warning] Browser must support Opus/WebM playback
> All major browsers do; Safari historically lagged on WebM but now plays it. No transcoding on the server.

> [!note] Approve path reuses worker validation
> `POST /audio/candidates/{id}/approve` calls into `_parse_deadline` and `_resolve_assignees` from `ai_task_agent_worker.py`. Don't fork those — change them in the worker and the API picks it up.

## Untested

- `GET /audio/sessions/{id}/audio` for very long sessions (>30 min) — full-buffer streaming may need `Content-Range` for scrubbing
- Playback with > ~500 transcript segments (DOM render cost on highlight tick)
- Approve flow when AI suggested an assignee role that resolves to no users
- Concurrent reviewers on the same candidate (no row-level locking — last write wins)

## Reliability fixes shipped same day

Three loss / overload vectors were closed after phase-2 went live. Full detail in the **Reliability hardening** section of [[Audio System — Phase 1 Status]] — short summary here:

1. **Graceful stop with active queue drain** — `recorder.stop()` is async, awaits MediaRecorder `onstop` + the final `onChunk(...)` promise; `handleStop()` polls IDB until empty before `PATCH /end`. Replaces the fragile fixed 1.5 s sleep that produced 409 "session already finalised" drops on trailing chunks.
2. **SW upload pass loops until empty** — old pass snapshotted pending once; `TRIGGER_UPLOAD` was no-op'd while `isUploading=true`, causing chunks to pile up and burst when the next external trigger arrived (nginx overload). New: `while (true)` re-fetches pending after every batch + filters back-off chunks.
3. **Idempotent chunk ingest** — `(session_id, sequence)` UNIQUE + API pre-check. QUEUED hit returns prior 201 ACK; PENDING/STORED/ERROR hit gets replaced. Closes a duplicate-store + duplicate-Kafka + double-STT + double-AI-task path that surfaced on every 503 retry.

## Remaining phase 2 work

- **`projects-8lo4` Background recording** — small scope. SW keepalive + Page Visibility API; verify MediaRecorder keeps producing chunks when tab is hidden. Likely a "tray indicator" pseudo via favicon/title flicker since there's no tray API in browser-only mode.
- **`projects-plii` Tauri desktop wrap** — large scope. Introduces Rust toolchain, Tauri config, native packaging (deb/AppImage/dmg/msi), and a separate CI lane. Unblocks `t8ve`.
- **`projects-t8ve` SQLite queue replace IndexedDB** — only doable inside Tauri (uses Tauri's `sql` plugin). Blocked by `plii`.

## Related

- [[Audio System — Plan]]
- [[Audio System — Tasks]]
- [[Audio System — Phase 1 Status]]
- [[Audio System — Human Review Gate]]
- [[Audio System — Docker Services]]
- [[Audio System — Operations]]
