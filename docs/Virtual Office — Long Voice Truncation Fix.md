---
title: Virtual Office — Long Voice Truncation Fix
tags: [virtual-office, gemini, voice, bugfix, recorder]
date: 2026-07-30
status: done
---

# Virtual Office — Long Voice Truncation Fix

Long voice recordings failed task splitting with a raw JSON parser error shown
to the user:

```
Gemini topshiriq ajratish ishlamadi: Unterminated string starting at: line 1 column 738 (char 737)
```

## Root cause

Not a malformed-JSON bug. `response_schema` guarantees JSON *shape*, not that
the response *fits* the token budget.

Long recording → many tasks → Gemini output exceeded `max_output_tokens=2048`
→ response cut mid-string → `json.loads` raised `Unterminated string` → caught
by a blanket `except Exception` → `str(exc)` stored to `sess.error_message` and
rendered verbatim.

Char 737 was the truncation point, not a syntax defect.

> [!note] Same bug, second occurrence
> `_generate_single_task_json` had already hit this at 512 tokens and was
> raised to 1024. `_generate_json` was left at 2048 — the multi-task path
> carries a 36-char UUID per task plus an Uzbek summary, so it overflows
> sooner per task than the single-task path.

### Contributing defects

1. **Cap too low.** 2048 tokens ≈ 4–6 tasks. Uzbek tokenizes at ~2–3
   tokens/word; each task also carries a UUID, title, description, priority
   and due_date.
2. **Truncation misread as transient.** `JSONDecodeError` hit the same
   `except` as a 503, so the loop retried `gemini-flash-latest`. The cap lives
   in `config`, shared by every model in `_TASK_MODELS` — the retry truncated
   identically. Two full API calls for a guaranteed failure.
3. **No `finish_reason` check.** Sibling modules `audio/gemini_client.py` and
   `task_analysis/relevance_client.py` already inspect `finish_reason` before
   touching `.text`. `virtual_office/gemini.py` did not, so `MAX_TOKENS` never
   surfaced as a cause.

## Fix

| # | Change | File |
|---|---|---|
| 1 | `max_output_tokens` 2048 → 8192 | `virtual_office/gemini.py` |
| 2 | `GeminiOutputTooLong` + `_finish_reason` / `_loads_checked`; skip futile retry | `virtual_office/gemini.py` |
| 3 | 5-min recording cap, pause-aware, with 30s warning + clean auto-stop | `vo/lib/recorder.ts` |
| 4 | `VOICE_UPLOAD_MAX_BYTES` (8 MB) enforced at both upload endpoints | `config.py`, `tasks/api.py`, `virtual_office/api.py` |
| 5 | Friendly Uzbek message instead of the raw exception | `virtual_office/service.py`, `tasks/api.py` |

`_loads_checked` checks `finish_reason` **before** reading `.text`, so
truncation raises a typed error naming the real cause. `except
GeminiOutputTooLong: raise` is what makes it bypass the model loop — without
it the error would be swallowed and the pointless retry would still run.

Both `MAX_TOKENS` string forms are handled (`"MAX_TOKENS"` and
`"FinishReason.MAX_TOKENS"`); google-genai has surfaced both.

### Recorder cap

`MAX_RECORDING_SECONDS = 300` in `vo/lib/recorder.ts`, shared by all three
consumers (`VoiceTaskButton`, `vo/Recorder`, `useOfficeStore`).

- Auto-stop runs the **normal stop+submit path** — captured audio is uploaded,
  never discarded.
- Timer is **pause-aware**: paused time does not burn the cap
  (`limitRemaining` carries over on resume).
- `cleanup()` clears the timer first, so a surviving timer can't fire
  `onAutoStop` against a dead `MediaRecorder`.
- 5 min of Opus ≈ 1 MB — under `GEMINI_INLINE_AUDIO_MAX_BYTES` (19 MB), so
  every capture stays on the fast inline STT path instead of the slower
  Files-API upload + ACTIVE-poll.

> [!warning] Frontend timers are UX, not limits
> The API accepts whatever a client posts. `VOICE_UPLOAD_MAX_BYTES` is
> enforced server-side at both `/tasks/voice-draft` and
> `/virtual-office/sessions/audio`, returning **413** with an Uzbek message.

## Residual risk

8192 is a ceiling, not a guarantee — a long enough recording still overflows
it. The durable fix is chunking the transcript and merging task lists, which
was out of scope. The difference now: overflow raises `MAX_TOKENS` naming the
cause, instead of an opaque JSON error.

Rapid-fire short commands ("Aziz — hisobot ertaga; Dilnoza — smeta juma; …")
are the dense case and can produce many tasks well under 5 minutes. Duration
bounds input; it does not bound task count.

## Verification

- `tests/test_vo_gemini_truncation.py` — 7 tests: both `MAX_TOKENS` string
  forms, no `JSONDecodeError` leak, normal STOP parses, missing candidates,
  empty text. Passing.
- `npx tsc --noEmit` clean.
- `test_virtual_office_membership.py` / `test_telegram_voice_tasks.py` error
  on host with asyncpg connection refused — **pre-existing**, confirmed
  identical on stashed code. See [[Backend — Test Isolation Rules]].

Related: [[Audio System — Gemini Migration]], [[Audio System — Recorder Hardening]]
