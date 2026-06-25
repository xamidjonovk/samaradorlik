---
title: Audio System — Session-End STT
tags:
  - audio
  - stt
  - gemini
  - architecture
date: 2026-05-13
status: shipped
---

# Session-End Full-File STT (2026-05-11)

> [!abstract] What changed
> The canonical transcript is now produced by a **single Gemini call on the full merged session audio** at session-end, not by concatenating per-chunk transcripts. Per-chunk STT stays as a live-preview signal and can be disabled outright to halve Gemini cost.

Pair with [[Audio System — STT Language Fix]] (per-chunk language plumbing), [[Audio System — Phase 1 Status]] (pipeline overview), [[Audio System — Docker Services]] (env table).

## Why

Per-chunk Gemini STT on ~2 s Opus segments produced:

- Choppy transcripts — Gemini lacked context across chunk boundaries, regularly cutting mid-word.
- Hallucinated filler — short low-energy chunks invented words to fill the prompt.
- Worse Uzbek accuracy — short clips amplified the same neighbour-language mislabel risk that whisper had.
- ~30× more Gemini billable requests than necessary for a single transcription.

Merging the whole session into one WebM/Opus file and submitting one Gemini request gives:

- Full conversational context → better grammar, fewer hallucinations.
- One API call per session → predictable cost.
- Speaker-turn paragraph hints honoured by the prompt.

## Flow

```mermaid
graph LR
    A[AudioRecorder.tsx] -->|Opus chunks| B[POST /audio/sessions/:id/chunks]
    B --> C[(MinIO audio-chunks)]
    B --> D[Kafka audio.raw.chunks]
    D -. STT_PARTIALS_ENABLED .-> E[stt-worker per-chunk Gemini]
    E -->|live preview| F[(AudioTranscript is_final=false)]
    F -->|WebSocket| G[Live transcript UI]
    H[PATCH /audio/sessions/:id/end] --> I[Kafka ai.analysis.requests]
    I --> J[stt-worker finalize]
    J -->|list + download| C
    J -->|ffmpeg concat -c copy| K[/session.webm/]
    K -->|Gemini Files API or inline| L[Gemini 2.x]
    L -->|Uzbek text| M[(AudioTranscript is_final=true)]
    M --> N[Kafka audio.transcripts.final]
    N --> O[ai-analysis-worker]
```

## Component changes

| File | Change |
|---|---|
| `backend/Dockerfile` | Install `ffmpeg` apt package so the worker image can concat WebM/Opus chunks. |
| `backend/app/domains/audio/storage.py` | Added `download_session_chunks(session_id, dst_dir)` — downloads every chunk to local files in sequence order, returns Paths. |
| `backend/app/celery/tasks/stt_worker.py` | Added `_merge_chunks_with_ffmpeg`, `_transcribe_file_gemini`, `_finalise_via_full_file`. Rewrote `_handle_session_end` to dispatch on `STT_FULL_FILE_AT_END`. Added `STT_PARTIALS_ENABLED` short-circuit in `_handle_chunk_message`. |
| `backend/app/shared/core/config.py` | Added `STT_FULL_FILE_AT_END`, `STT_PARTIALS_ENABLED`, `GEMINI_INLINE_AUDIO_MAX_BYTES`. |
| `docker-compose.yml` | Wired new env vars to the `stt-worker` service. Flipped default `STT_PROVIDER` from `whisper` to `gemini`. |
| `backend/tests/test_stt_worker.py` | Stubbed `app.shared.core.config.settings`, added `chunk_sequence`/`text` columns to `AudioTranscript` stub, forced legacy mode in existing finalize tests, added 3 new tests (full-file happy path, permanent failure → ERROR, partials disabled short-circuit). |

## ffmpeg concat strategy

> [!warning] Superseded by byte-concat + re-encode (2026-05-13, commit `8b10dc8`)
> The `-f concat` demuxer approach described below was found to silently truncate after chunk 0. See [[Audio System — Gemini Migration]] § "Finalize pipeline — byte-concat fix" for the corrected implementation. The section below is kept for historical context only.

MediaRecorder emits the EBML/Matroska header **only in chunk 0**; subsequent chunks are raw continuation segments and are NOT standalone WebM files. The ffmpeg `-f concat` demuxer treats each chunk as an independent file and exits successfully after the first chunk's EOF at ~4 KB — producing a ~4 KB Opus stub from 1.1 MB of chunks.

The old approach used:

```bash
ffmpeg -f concat -safe 0 -i list.txt -c copy session.webm
```

This appeared to work (exit 0) but silently dropped chunks 1..N. The current implementation (`_merge_and_encode_opus` in `finalize.py`) byte-concatenates all chunk files into a single `.webm` blob first, then runs one ffmpeg re-encode pass to Opus 16kbps mono 16kHz.

## Gemini submission paths

| Merged size | Path | Notes |
|---|---|---|
| ≤ `GEMINI_INLINE_AUDIO_MAX_BYTES` (default 19 MB) | `Part.from_bytes(data=..., mime_type="audio/webm")` | One generate_content call, lowest latency. |
| > 19 MB | `client.files.upload(...)` then `generate_content([uploaded, prompt])` | Polls until file state leaves `PROCESSING` (120 s cap). Required by Gemini for large media. |

Prompt template:

```
Transcribe the following meeting audio verbatim. The audio is in uz language.
Preserve speaker turns as separate paragraphs when audible.
Output only the transcript text, no commentary, no timestamps.
```

## Failure handling

| Outcome | Effect |
|---|---|
| `_PermanentSTTError` (no chunks, ffmpeg failed, Gemini 4xx non-429, Files API stuck >120 s) | Session marked `ERROR`, no transcript persisted, no Kafka publish. Operator must inspect. |
| `_TransientSTTError` (Gemini 429/5xx after 4 retries) | Exception bubbles to `_consume_sessions_loop`, offset **not** committed, Kafka redelivers the `ai.analysis.requests` message on next poll. |
| Empty Gemini text (silent meeting) | ~~Final transcript persisted with empty text, session marked `DONE`.~~ **Superseded (2026-05-13):** `gemini_empty_response` permanent failure raised instead. Session marked `ERROR`, `error_reason="gemini_empty_response"`. No transcript persisted. |

## Env reference

| Var | Default | Effect |
|---|---|---|
| `STT_PROVIDER` | `gemini` | `gemini` (default) or `whisper`. Whisper path remains for offline / cost-sensitive deploys; full-file mode currently only implemented for Gemini. |
| `STT_FULL_FILE_AT_END` | `true` | When true, finalize runs ffmpeg merge + Gemini full-file STT. Flip to `false` to fall back to per-chunk-text concat. |
| `STT_PARTIALS_ENABLED` | `true` | When false the per-chunk consumer skips STT entirely. Use with `STT_FULL_FILE_AT_END=true` to cut Gemini cost ~50% when live preview is not required. |
| `GEMINI_INLINE_AUDIO_MAX_BYTES` | `19922944` | Threshold above which Gemini Files API is used instead of inline bytes. |
| `STT_LANGUAGE` | `uz` | Language hint embedded in the Gemini prompt. |

## Verification

```bash
# 1. Image rebuild brings ffmpeg in
docker exec hokimiyat_stt_worker ffmpeg -version | head -1
# expect: ffmpeg version 5.x ...

# 2. Settings reach the container
docker exec hokimiyat_stt_worker env | grep -E "STT_FULL_FILE_AT_END|STT_PARTIALS_ENABLED|STT_PROVIDER"

# 3. Record a short session on /meetings then Stop. Tail worker logs:
docker logs -f hokimiyat_stt_worker | grep -E "Merged|full-file STT|Final transcript stored"

# 4. Inspect final transcript
docker exec hokimiyat_postgres psql -U hokimiyat -d hokimiyat -c \
  "SELECT length(text), substring(text from 1 for 120) FROM audio_transcripts \
   WHERE is_final=true ORDER BY created_at DESC LIMIT 3;"
```

## Cost lever

If a deployment doesn't need the live transcript UI, set:

```env
STT_PARTIALS_ENABLED=false
```

Per-chunk Gemini calls stop. The chunk consumer still drains `audio.raw.chunks` and commits offsets so DLQ machinery stays warm — it just skips the STT call. Session-end keeps producing the canonical transcript from the merged audio.

## Related

- [[Audio System — STT Language Fix]] — Uzbek language plumbing (still authoritative for `STT_LANGUAGE`)
- [[Audio System — Phase 1 Status]] — full pipeline overview
- [[Audio System — Docker Services]] — service + env reference
- [[Audio System — Operations]] — runbook
