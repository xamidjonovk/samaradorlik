---
title: Audio System — STT Language Fix
tags:
  - audio
  - stt
  - whisper
  - bugfix
date: 2026-05-07
status: shipped
---

# STT Language Fix (2026-05-07)

> [!info] Applies to whisper fallback only
> Default STT provider is now Gemini (`STT_PROVIDER=gemini`, commit `b143bc8`). Gemini is prompt-driven and does not need the `WHISPER_LANGUAGE` plumbing below. This note remains relevant when running `STT_PROVIDER=whisper` for offline or cost-sensitive deployments.

Uzbek transcripts came out wrong because whisper ran auto-detect on every chunk and misclassified Uzbek as Russian or Turkish. Language was fully unwired — env → config → call site.

Pair with [[Audio System — Phase 1 Status]] (pipeline) and [[Audio System — Docker Services]] (env table).

## Symptoms

- Transcripts produced but in wrong language (russian/turkish words for clearly-uzbek speech).
- 4 of 8 stt-worker tests failing with `AttributeError`, `TypeError`, "too many values to unpack".

## Root causes

| # | Layer | Bug |
|---|---|---|
| 1 | Code — `backend/app/celery/tasks/stt_worker.py:174` | `_handle_chunk_message` called `_transcribe_bytes(audio_bytes)` with no `language=` arg. `_transcribe_bytes` has an `if language:` guard, so faster-whisper always ran auto-detect. |
| 2 | Config — `backend/app/shared/core/config.py` | No `WHISPER_LANGUAGE` setting on `Settings`. |
| 3 | Compose — `docker-compose.yml` stt-worker env block | `WHISPER_LANGUAGE` not declared on container. |
| 4 | Tests — `backend/tests/test_stt_worker.py` | Stubs stale vs current 4-tuple return `(text, start, end, words)` and new `AudioTranscript` columns (`chunk_sequence`, `start_time`, `end_time`, `word_timestamps`). |

## Fix (commit `5a24869`)

```python
# backend/app/celery/tasks/stt_worker.py — _handle_chunk_message
stt_language: str | None = os.environ.get("WHISPER_LANGUAGE") or None
text, seg_start, seg_end, word_ts = _transcribe_bytes(
    audio_bytes, language=stt_language
)
```

```python
# backend/app/shared/core/config.py — Settings
WHISPER_LANGUAGE: str = "uz"
```

```yaml
# docker-compose.yml — stt-worker env block
WHISPER_LANGUAGE: ${WHISPER_LANGUAGE:-uz}
```

```python
# backend/tests/test_stt_worker.py
# - _seg stub now sets start/end/words
# - AudioTranscript stub now accepts chunk_sequence/start_time/end_time/word_timestamps
# - _transcribe_bytes mocks return 4-tuple instead of bare string
```

## Result

- Default language `uz` reaches faster-whisper on every chunk.
- Override per env: `WHISPER_LANGUAGE=ru docker compose up -d stt-worker`.
- 8 / 8 tests pass.

## Why default to `uz` and not autodetect

Whisper auto-detect on short low-bitrate chunks (~few seconds, mono 16k) frequently mislabels Uzbek as a higher-resource neighbor (ru, tr). Forcing `uz` gives the correct language model from chunk 1 — and the env override is a one-line escape if a deployment ever needs another language.

> [!note] Per-session language (future)
> If hokimiyats ever need multi-language sessions, lift this from a global env to an `AudioSession.language` column and pass it through the chunk message. Out of scope today — single language per deployment is fine.

## Verification commands

```bash
# Ensure env var visible inside the container
docker exec hokimiyat_stt_worker env | grep WHISPER_LANGUAGE
# expect: WHISPER_LANGUAGE=uz

# Tail worker logs while recording — language should appear in faster-whisper init
docker logs hokimiyat_stt_worker --tail 50 -f

# Run tests
docker exec hokimiyat_api pytest backend/tests/test_stt_worker.py -v
```

## Related

- [[Audio System — Phase 1 Status]]
- [[Audio System — Docker Services]]
- [[Audio System — Operations]]
