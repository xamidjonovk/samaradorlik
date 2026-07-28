---
title: Virtual Office — Async Flow & STT Optimization
tags: [virtual-office, gemini, stt, performance, bugfix]
date: 2026-07-07
status: done
---

# Virtual Office — Async Flow & STT Optimization

Audit + fix of the `/virtual-office` session flow: slow processing, a UI crash
after task creation, and misleading progress reporting. Also assesses impact on
the [[Audio System — W5 Meetings Redesign|meetings]] pipeline.

> [!success] Result
> Audio session end-to-end dropped from **~2.5 min → ~17 s** (real measurement,
> screenshots). Progress panel now shows honest, monotonic timing. No crash on
> completion. **Meetings module untouched and unaffected.**

## Symptoms (reported)

1. Activity panel crashed after task creation: `TypeError: Cannot read properties of undefined (reading 'full_name')` — but the task was created server-side.
2. Whole flow "working so slow".
3. Progress steps stuck at "Tayyor" (blue, no checkmark) though the flow was done.
4. Sidebar log rows kept spinning after "2 ta topshiriq yaratildi".

## Root causes & fixes

### 1. Crash — `task.deputy.full_name`
`ActivityLog.tsx` read the legacy `Task.deputy` shape, but the backend
(`VoTaskOut`) sends `assignee_name`. `deputy` was `undefined`. The prop was
mistyped `Recording` and hidden behind an `any` cast in `OfficePage`.
**Fix:** read `task.assignee_name`; retype `ActivityLog` prop to `Session`.

### 2. Slowness — synchronous request + Files-API poll
The POST endpoints ran the **entire** chain in-request: S3 put → Gemini Files API
upload → ACTIVE poll loop (`sleep 0.5→5s`, up to 120 s) → STT → JSON extract,
each with 4 retries × up-to-8 s backoff. The user blocked on one HTTP call.

**Fixes:**
- **Async job + polling.** POST returns immediately (`status=transcribing`/`summarizing`) and spawns an `asyncio.create_task` background runner with its own `AsyncSessionLocal`. Frontend `pollSession` polls `GET /sessions/{id}` every 1.2 s and drives the live stage.
- **Inline small audio.** Audio ≤ `GEMINI_INLINE_AUDIO_MAX_BYTES` (19 MB) is sent inline as bytes via `types.Part.from_bytes`, skipping the Files-API upload + ACTIVE poll entirely — the main stall. Larger files still use Files API. This matches what the meetings STT already did (VO was the laggard).
- **Retry tightening.** Dropped loose transient markers (`"500"`, `"deadline"`, `"try again"`); attempts 4→2; backoff cap 8s→4s; Files-API poll floor 0.5→0.2 s, cap 5→3 s; added `max_output_tokens=2048` to JSON extract.

### 3. Progress stuck at "Tayyor"
The final step's key is `"done"`, so at done-stage it read as `isCurrent`
forever, never `isPast`. **Fix:** when `isDone`, force every step complete-green.

### 4. Lingering spinners + fake timing
Client pre-logged uploading/transcribing/summarizing **instantly** (all one
timestamp) then the poller logged them again — duplicate lines, fake burst.
Processing rows also kept `type:"processing"` (spinner) after completion.
**Fixes:** removed eager client stage logs — `_pollToDone` is the single source,
timestamped when the **server** reports each stage; added `settleLogs()` to flip
lingering `processing` rows to `success`/`error` on terminal state.

## Meetings module impact

> [!note] Meetings is NOT affected, and does NOT get sped up by this change.

- **Isolation.** All edits are confined to `app/domains/virtual_office/*` and `frontend/src/vo/*`. Only `app/main.py` and `rbac.py` reference `virtual_office`, and neither was changed. No module imports `virtual_office.gemini`.
- **Separate STT.** Meetings/audio use `app/domains/audio/gemini_client.py` and `app/celery/tasks/stt_worker.py` — different files, untouched.
- **Meetings was already optimized.** `stt_worker._transcribe_file_gemini` already had the inline-bytes/Files-API split (`GEMINI_INLINE_AUDIO_MAX_BYTES`). This change brings VO up to parity — it does not change meetings behavior or speed.
- **Shared only:** the `GEMINI_API_KEY` / `GEMINI_STT_MODEL` / `GEMINI_INLINE_AUDIO_MAX_BYTES` settings and the Gemini account/quota. VO now reuses the same inline threshold setting for consistency.

## Files touched

**Backend**
- `virtual_office/api.py` — POST returns fast, spawns background task
- `virtual_office/service.py` — `spawn` / `run_audio` / `run_document` / `run_chat` / `_finish` / `_set_status`; status stages
- `virtual_office/gemini.py` — inline-audio fast path, retry/poll tuning, `max_output_tokens`

**Frontend**
- `vo/lib/api.ts` — `pollSession`
- `vo/lib/types.ts` — `SessionStatus` in-flight stages
- `vo/components/office/useOfficeStore.ts` — `_pollToDone`, `settleLogs`, status→stage
- `vo/components/office/ActivityLog.tsx` — `assignee_name`, retype to `Session`
- `vo/components/office/OfficePage.tsx` — done-state pipeline completion

## Follow-up fix: deadline parsing (bbb314b)

Same day, separate concern from the async/perf work above: VO task creation was
mis-parsing deadlines spoken/written in Uzbek.

- **`gemini.py`** — both audio and document prompts now inject a `_date_rule()`
  block giving Gemini today's UTC date and instructing it to convert relative
  Uzbek phrases ("ertaga", "3 kun ichida", "shu hafta oxirigacha") to an exact
  `YYYY-MM-DD`, or `null` if no deadline was mentioned. The `due_date` schema
  field description was sharpened to enforce ISO-only output (`gemini.py:131` `_date_rule()`).
- **`service.py`** — local `_parse_due()` safety net hardened as a fallback for
  when Gemini leaks relative text instead of ISO: tries the shared
  `ai_task_agent_worker._parse_deadline` first, then full ISO datetime
  (`YYYY-MM-DD HH:MM[:SS]`), then a regex fallback for Uzbek durations
  (`N kun/hafta/oy` → `+N` days/weeks/months) (`service.py:40-44`).
- **Scope:** VO-local override only. `ai_task_agent_worker._parse_deadline`
  (used by the shared task-agent pipeline) is untouched.

## Notes / follow-ups

- No DB migration: reused existing `VoSession.status` (`String(16)`) with sub-states.
- Background tasks run on the FastAPI event loop (Gemini calls already in a thread-pool executor, so the loop isn't blocked). If VO volume grows, consider moving to Celery like the audio domain.
- Not verified live in this env (no `google-genai` / `pyotp` locally — runs in docker). Backend syntax + isolated service import + full frontend typecheck all clean.
