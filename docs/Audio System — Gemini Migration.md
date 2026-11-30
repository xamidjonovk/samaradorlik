---
title: Audio System — Gemini Migration
tags:
  - audio
  - stt
  - gemini
  - migration
  - finalize
  - webm
  - structured-output
date: 2026-05-13
status: active
---

# Audio System — Gemini Batch STT Migration

> [!abstract] Goal
> Replace the realtime per-chunk STT path with a post-meeting batch flow:
> WS heartbeat detects meeting end → finalize worker concatenates chunks
> from MinIO → uploads to Gemini Files API → single `gemini-2.5-pro` call
> returns diarized, timestamped JSON transcript → llama-server extracts
> task suggestions → reviewer (new role) approves into the real task table.

This note supersedes [[Audio System — Session-End STT]] (which already moved
the canonical transcript to session-end) by:

1. Killing the per-chunk STT path entirely (`STT_PARTIALS_ENABLED` removed,
   not just disabled).
2. Switching the prompt from plain-text concatenation to a structured JSON
   payload with diarization + per-utterance timestamps.
3. Introducing a WebSocket heartbeat as the **authoritative meeting end
   trigger**. The browser PATCH-end signal becomes a fast path; WS drop +
   2-min grace is the safety net.
4. Adding a dedicated `reviewer` role + audio-anchored review UI.

Pair with: [[Audio System — Phase 1 Status]] (current pipeline), [[Audio
System — Docker Services]] (env reference), [[Audio System — Human Review
Gate]] (existing review wiring this plan extends), [[AI Analysis — Local
LLM]] (llama-server target).

## Why

The current realtime path produces choppy transcripts, double-bills Gemini
for live-preview + final, and leaks complexity into the UI (live transcript
panel, partial WS events, chunk-sequence math in the player). The user-facing
artefact is the **post-meeting** review screen — there is no demoable value
in live transcription.

Gemini 2.5 Pro on the full session audio gives:

- One API call → predictable cost.
- Better Uzbek / Russian mixed-language accuracy with full conversational
  context.
- Native diarization + utterance-level timestamps from a single prompt → no
  faster-whisper word-timestamp plumbing.
- JSON schema response → consumer parses, no NLP heuristics for speaker
  splits.

## Target architecture

```mermaid
graph TD
    A[Browser AudioRecorder] -->|Opus chunks + ACK| B[POST /audio/sessions/:id/chunks]
    A -. WS heartbeat 10s .-> WSH[WS /ws/meeting/:id<br/>heartbeat tracker]
    B --> C[(MinIO audio-chunks)]
    B --> D[Kafka audio.raw.chunks<br/>STT consumer REMOVED]
    WSH -- drop + 2min grace --> END[finalize_session<br/>internal call]
    A -- explicit Stop --> ENDA[PATCH /audio/sessions/:id/end]
    ENDA --> END
    END --> E[Kafka audio.session.finalize]
    E --> F[finalize-worker]
    F -->|list + download| C
    F -->|ffmpeg concat<br/>+ re-encode opus 16kbps mono| G[/session.opus/]
    G -->|Gemini Files API| H[gemini-2.5-pro]
    H -->|JSON: utterances<br/>speakers, timestamps| I[(audio_transcripts<br/>JSONB utterances)]
    I --> J[Kafka audio.transcripts.final]
    J --> K[llama-server task extractor]
    K -->|tasks with<br/>segment_start_ms| L[(ai_task_candidates)]
    L --> M[Reviewer UI /review]
    M -- approve --> N[(tasks table)]
    M -- reject --> O[candidate.status=rejected]
```

> [!warning] What gets removed
> - `_handle_chunk_message` + `_consume_chunks_loop` in
>   `backend/app/celery/tasks/stt_worker.py`
> - `audio.transcripts.partial` topic + producer
> - `useTranscriptStream`, `LiveTranscriptPanel`, partial WS event routing
>   in `backend/app/api/v1/ws.py` (live transcript handlers only — the WS
>   route stays; we add a meeting-heartbeat handler instead)
> - `STT_PARTIALS_ENABLED` + `WHISPER_*` envs (whisper provider removed)
> - DLQ topic `audio.raw.chunks.dlq` (no consumer)

## Design decisions (locked)

| Decision | Choice | Tradeoff accepted |
|---|---|---|
| STT model | `gemini-2.5-pro` single batch | Higher latency (~30-60s per hour of audio) for better accuracy vs `2.0-flash` |
| End trigger | WS heartbeat (sessionId-keyed) + 2-min grace timer | False finalize if user keeps tab open but network drops >2min (rare; rerun is idempotent) |
| Finalize audio | byte-concat chunks → single `.webm`, then ffmpeg re-encode opus 16kbps mono 16kHz | MediaRecorder chunks are not standalone WebM files; `-f concat` demuxer silently drops chunks 1..N. See § "Finalize pipeline — byte-concat fix". |
| Output schema | `response_schema=_GeminiResponseSchema` (Pydantic) via `GenerateContentConfig` | Schema echoed back as ~1026 output tokens when appended to prompt text; native structured-output eliminates the echo and guarantees parseable JSON. |
| Speaker name | "When a speaker introduces themselves or is addressed by name, use that name; otherwise `Speaker 1/2/...`" | Names will be best-effort; reviewer can correct |
| Task extractor | Local `llama-server` (Qwen 2.5 7B) via OpenAI-compat HTTP | Stays on-prem; ~15-30s on 7B Q4 vs paid API. Already in stack. |
| Reviewer role | New `REVIEWER` enum value in `Role` | Touches RBAC matrix everywhere; adds one row + permission keys |
| Audio retention | Forever in MinIO | Storage growth; OK for compliance + replay |
| Live transcript | Removed entirely | Demo loses "live caption" wow-factor; reviewer UI compensates |

## Finalize pipeline — byte-concat fix

> [!success] Shipped in commit `8b10dc8` (2026-05-13)
> 34 chunks × ~32 KB (1.1 MB total) now produces a 138 KB Opus file. Before the fix the output was ~4 KB — effectively only chunk 0.

### Why `-f concat` failed silently

Browser `MediaRecorder` writes the full EBML/Matroska header into chunk 0 only. Chunks 1..N are raw continuation segments and are not valid standalone WebM files. When ffmpeg's `-f concat` demuxer reads a continuation segment as an independent file it hits EOF at the first cluster boundary (~32 KB into chunk 1) and exits with code 0 — no error, no warning, silently truncated output.

### Fixed approach (`finalize.py:_merge_and_encode_opus`)

1. Open all chunk files in sequence order and write their bytes into a single `session.concat.webm`. The first chunk's EBML header now applies to the entire byte stream.
2. Run one ffmpeg pass to decode and re-encode:

```bash
ffmpeg -hide_banner -loglevel error -y \
  -i session.concat.webm \
  -c:a libopus -b:a 16k -ac 1 -ar 16000 \
  session.opus
```

The stream is non-seekable but ffmpeg decode-only does not require seeking.

`finalize.py:46–86` implements this. The 1 MB read buffer keeps memory flat on long sessions.

> [!warning] File not found vs EBML parse error
> If `ffmpeg` is not installed in the worker image the error is `_PermanentSTTError("ffmpeg not installed in worker image")`. If the chunk bytes are corrupt (e.g. truncated MinIO upload) ffmpeg exits non-zero and the stderr is captured in the error message.

## Gemini structured-output config

> [!success] Shipped in commit `8b10dc8` (2026-05-13)
> Schema-as-prompt caused Gemini to echo the schema definition back as ~1026 output tokens. Native structured output eliminated the echo.

### Before (broken)

The schema JSON was appended to the prompt text. `generate_content` was called with no `config` argument. Gemini returned the schema definition as its response body instead of a real transcript.

### After (`gemini_client.py:62–68`, `242–248`)

A minimal Pydantic class captures only what Gemini must produce:

```python
class _GeminiResponseSchema(BaseModel):
    utterances: List[Utterance]
```

The prompt contains only transcription instructions. The API call passes the schema via `GenerateContentConfig`:

```python
response = client.models.generate_content(
    model=model_name,
    contents=contents,
    config=gtypes.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=_GeminiResponseSchema,
    ),
)
```

`model_name` and `gemini_file_uri` are filled in Python after the response returns and are intentionally absent from `_GeminiResponseSchema` — adding them would ask Gemini to invent its own model name.

### Response parsing

Even with structured output, `response.text` is stripped of markdown code fences before `json.loads`. A Pydantic `ValidationError` on the utterances list raises `_PermanentSTTError` (permanent — not worth retrying with same payload). See `gemini_client.py:268–286`.

## Error reason codes

`audio_sessions.error_reason` (migration `g1h2i3j4k5l6`, `down_revision=f0a1b2c3d4e5`) stores a short code on permanent finalize failure.

| Code | Trigger | Details |
|---|---|---|
| `audio_too_short` | `opus_bytes < 10_000` (≈ < 5 s at 16kbps) | Gemini call is skipped. `finalize.py:153–158`. |
| `gemini_empty_response` | Gemini returned 0 utterances and empty text after 5 in-call attempts | Valid JSON, `finish_reason=STOP` — genuinely silent/inaudible audio. `gemini_client.py` retries in-loop (transient model hiccup) before giving up. |
| `gemini_blocked_<reason>` | **New (2026-07-03).** Gemini returned empty text with a non-`STOP` `finish_reason` (`safety`, `recitation`, `prohibited_content`, `max_tokens`, `other`, ...) | Distinguishes a genuine block/truncation from silent audio — previously both collapsed into `gemini_empty_response`, making them indistinguishable from `error_reason` alone. See `gemini_client.py::transcribe_meeting` — reads `response.candidates[0].finish_reason` / `.safety_ratings` before touching `.text`. Logged as `Gemini batch STT finish_reason=... safety_ratings=... model=...`. |
| `ffmpeg merge+encode failed: <stderr>` | ffmpeg non-zero exit | Chunk corruption or missing binary. |
| `no chunks in MinIO for session=...` | `download_session_chunks()` returned an empty list | Zero `audio_chunks` DB rows for the session (not just zero MinIO objects) — the browser's chunk-upload SW never got an ACKed POST through. See § "Chunks never sent" below. |
| `audio_too_short: opus_bytes=...` | Same as first row | Full message includes byte count for diagnostics. |

### `no chunks in MinIO` — SW auth-token startup race (fixed 2026-07-03)

> [!success] Root cause found + fixed
> `frontend/public/audio-upload-sw.js`'s `runUploadPass()` returned immediately with **no retry scheduled** when `authToken` was still `null`. `useAudioUploadSW`'s SW registration + first `auth/token` postMessage is asynchronous (`Cookies.get` → dynamic `import(authStore)` → `postMessage`) and can race `MediaRecorder`'s first chunk (`CHUNK_INTERVAL_MS` ≈ 2s). A chunk enqueued before the token lands triggers `scheduleUpload(0)` → `runUploadPass()` → silent no-op — the chunk then sits in IndexedDB, invisible, until an unrelated ~60s token-refresh broadcast happens to wake the uploader. For meetings shorter than that window, `PATCH /end` already fired, so the eventually-flushed `POST /chunks` arrives after the session left `RECORDING` and gets a correct-but-useless `409`, which the SW's permanent-error branch then drops.
>
> Confirmed via `docker logs hokimiyat_api -t | grep <session_id>` for session `147706e5-5b7b-4563-adbd-f3d9fdfabebf`: both `POST .../chunks` calls arrived at `+2m30s` after `PATCH .../end` (`+0s`), both `409`. `audio_chunks` DB table had 0 rows the entire session (not a MinIO-side issue — confirms the DB record was never even created, ruling out a MinIO-write race).
>
> **Fix:** `runUploadPass()` now calls `scheduleUpload(NO_TOKEN_RETRY_MS)` (1000ms) instead of returning silently when there's no token, so it keeps polling until the token arrives instead of relying on an incidental later trigger.

`GET /api/v1/audio/sessions/{id}/utterances` returns HTTP 422 with `detail="Transcription failed: {error_reason}"` when `session.status == ERROR`. Previously returned bare 404 with no reason.

> [!note] Reason code extraction convention
> `finalize.py:279` splits the `_PermanentSTTError` message on the first `:` and trims to 255 characters. Error messages must therefore begin with `<reason_code>: <detail>` to produce a clean code. `audio_too_short` and `gemini_empty_response` already follow this convention.

## Verified end-to-end

Sessions `571a79d9` (7 utterances) and `ef0486d5` (4 utterances) completed `status=done` after commit `8b10dc8` with the byte-concat and structured-output fixes applied.

## Data model deltas

### `audio_transcripts` — extend, don't replace

| Column | Change | Notes |
|---|---|---|
| `utterances` | **NEW** JSONB nullable | `[{speaker_id, speaker_name?, start_ms, end_ms, text, language}]`. Set on final; null on legacy rows. |
| `gemini_file_uri` | **NEW** String(512) nullable | Files API URI for re-runs; null when inline path used |
| `model_name` | **NEW** String(64) nullable | `gemini-2.5-pro` etc. for audit |
| `text` | KEEP | Concatenated plain text for full-text search / legacy compat |
| `word_timestamps` | DROP (post-migration) | Superseded by `utterances` |
| `is_final` | KEEP but always True for new rows | partial path gone |
| `chunk_sequence`, `start_time`, `end_time` | DROP (post-migration) | Per-chunk fields no longer meaningful |

### `ai_task_candidates` — extend

| Column | Change | Notes |
|---|---|---|
| `segment_start_ms` | **NEW** Integer nullable | For audio playback seek |
| `segment_end_ms` | **NEW** Integer nullable | |
| `assignee_name_hint` | **NEW** String(255) nullable | Raw name from transcript; reviewer maps to user |
| `suggested_assignee_id` | **NEW** UUID nullable FK users | Best-effort fuzzy match by full_name |
| `assignee_role` | KEEP but optional | Used when name unavailable |

### Audio session — add WS heartbeat state

| Column | Change | Notes |
|---|---|---|
| `last_heartbeat_at` | **NEW** DateTime nullable | Updated by WS heartbeat handler |
| `heartbeat_grace_seconds` | **NEW** Integer default 120 | Per-session override |

## API surface deltas

### Add

| Method | Path | Purpose |
|---|---|---|
| WS | `/ws/meeting/{session_id}` | Heartbeat channel. Reconnect with same sessionId cancels grace timer. |
| GET | `/api/v1/audio/sessions/{id}/utterances` | Reviewer fetches structured transcript |
| GET | `/api/v1/audio/sessions/{id}/audio-stream?t={ms}` | Range-supported audio for review-player seek (already streams, add Range header support) |
| GET | `/api/v1/users/search?q={name}` | Reviewer assignee dropdown — fuzzy by full_name |
| POST | `/api/v1/audio/candidates/{id}/approve` | EXTEND: accept `assignee_user_id` override |

### Remove

| Method | Path | Reason |
|---|---|---|
| WS event `audio.transcripts.partial` | n/a | No partial path |
| Backend produce to `audio.transcripts.partial` | n/a | |

## Backend module changes

```
backend/app/domains/audio/
  api.py                    EDIT — drop partial-transcript shapes, add /utterances, extend approve
  models.py                 EDIT — new columns per section above
  schemas.py                EDIT — UtteranceOut, ReviewerApproveBody
  ws_heartbeat.py           NEW  — WS /ws/meeting/{id} handler + grace timer registry
  finalize.py               NEW  — moved from stt_worker._handle_session_end, owns ffmpeg + Gemini
  gemini_client.py          NEW  — wraps google-genai Files API + structured JSON parsing
  task_extractor.py         NEW  — llama-server prompt + parser, anchors utterances → segment_ms

backend/app/celery/tasks/
  stt_worker.py             DELETE _handle_chunk_message + _consume_chunks_loop
                            RENAME finalize loop → finalize_worker.py
  finalize_worker.py        NEW  — single consumer on audio.session.finalize
  ai_analysis_worker.py     EDIT — input is now utterances JSON, output gets segment_ms

backend/scripts/
  run_stt_worker.py         DELETE
  run_finalize_worker.py    NEW
  run_ai_analysis_worker.py KEEP (unchanged invocation)

backend/app/shared/core/
  config.py                 EDIT — drop STT_PARTIALS_ENABLED, WHISPER_*, STT_PROVIDER
                                  add GEMINI_BATCH_MODEL=gemini-2.5-pro, MEETING_GRACE_SECONDS=120
  rbac.py                   EDIT — add Role.REVIEWER + permissions
```

## Frontend deltas

```
frontend/src/
  hooks/use-transcript-stream.ts       DELETE
  components/LiveTranscriptPanel.tsx   DELETE
  components/AudioRecorder.tsx         EDIT — remove transcriptState, add WS heartbeat ping loop
  hooks/use-meeting-heartbeat.ts       NEW  — 10s ping loop on WS /ws/meeting/{id}
  app/(app)/review/                    NEW  — reviewer landing page
  app/(app)/review/[sessionId]/page.tsx NEW  — per-session review queue
  components/ReviewerTaskCard.tsx      NEW  — approve/edit/reject + audio seek widget
  components/AudioPlayerWithSeek.tsx   NEW  — wraps <audio>, exposes seekToMs(ms)
  components/AssigneeAutocomplete.tsx  NEW  — debounced /users/search dropdown
  lib/reviewApi.ts                     NEW  — typed REST client
  app/(app)/layout.tsx                 EDIT — add "Ko'rib chiqish" sidebar item gated on REVIEWER
```

## Phase plan

> [!note] Phase 1 is the demoable MVP
> Phase 1 ends with: record meeting → stop → reviewer logs in on `/review`,
> sees diarized transcript with audio seek + suggested tasks, approves one,
> task appears in task list. All other phases are polish.

### Phase 1 — End-to-end batch flow (demo MVP)

1. Remove live transcript code (backend producer + frontend hook/panel).
2. New `audio.session.finalize` Kafka topic + finalize-worker container.
3. `gemini_client.py` — wraps Files API + JSON schema prompt for 2.5-pro.
4. `finalize.py` — ffmpeg re-encode opus 16k mono → upload → store utterances.
5. WS `/ws/meeting/{id}` heartbeat + grace timer → call finalize.
6. `task_extractor.py` — llama-server prompt that outputs JSON tasks with
   `segment_start_ms` derived from utterance match.
7. RBAC: `Role.REVIEWER` + permission keys.
8. Reviewer UI: list pending candidates per session, audio player with seek,
   approve/reject, assignee autocomplete.
9. Migration: alembic for new columns; old `word_timestamps` left nullable
   until phase 3.
10. Integration tests: end-to-end fixture session through finalize.

### Phase 2 — Hardening

11. WS reconnect with same sessionId cancels grace timer.
12. Idempotent finalize (rerun on same session = upsert utterances).
13. Failure UX: ERROR session surfaces a Retry button in reviewer.
14. Reviewer name → user fuzzy match (`pg_trgm` on `users.full_name`).

### Phase 3 — Cleanup

15. Drop `word_timestamps`, `chunk_sequence`, `start_time`, `end_time`
    columns from `audio_transcripts`.
16. Drop `audio.transcripts.partial` topic from `KAFKA_CREATE_TOPICS`.
17. Drop whisper apt deps from `backend/Dockerfile` to slim image.

## Open risks

> [!warning] 2-hour meeting under 20 MB inline?
> Opus 16k mono ≈ 14.4 MB/hour. 2h ≈ 28.8 MB → above 19 MB cap → Files API
> path. Gemini Files API is already supported in
> `stt_worker._transcribe_file_gemini`; finalize.py inherits that branch.

> [!warning] gemini-2.5-pro cost
> Pro is ~5x flash. Acceptable because: one call per meeting, audio is
> retained so we never re-run, removed the live-preview double-bill.

> [!warning] Reviewer is a new role
> Adds a row to every place that lists roles: rbac.py, frontend gates,
> seed scripts, user-create UI. Track as a single bd task with a checklist.

## Related

- [[Audio System — Phase 1 Status]] — what gets ripped out
- [[Audio System — Session-End STT]] — current finalize path this builds on
- [[Audio System — Human Review Gate]] — review table this extends
- [[AI Analysis — Local LLM]] — task extractor target
- [[Audio System — Docker Services]] — env table to update post-migration
