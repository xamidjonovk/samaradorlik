---
title: Audio System — Phase 3 Status
tags:
  - audio
  - status
  - phase-3
  - ai-analysis
  - speaker-mapping
date: 2026-05-18
status: in-progress
---

# Phase 3 Status (2026-05-18)

Phase 3 = "Smart AI". 2 of 5 tasks shipped: sentiment/urgency detection (`q8ro`) and speaker-specific task assignment (`fweh`). 3 remain: meeting analytics dashboard (`dcea`), plus `jg04` already closed via Gemini, and `c299` shipped in the prior session. See [[Audio System — Tasks]] for the full task list.

> [!info] Applies to sessions processed after migration `h2i3j4k5l6m7`
> Older `audio_transcripts` rows will have `flags = NULL` and `action_density = NULL`.

---

## projects-q8ro — Sentiment & Urgency Detection

### What changed

The AI analysis prompt now instructs the LLM to identify three categories of critical moment in a meeting transcript and return them as a structured `flags` list alongside an `action_density` score.

**Schema addition** — migration `h2i3j4k5l6m7` (`down_revision = g1h2i3j4k5l6`):

| Column | Type | Default |
|---|---|---|
| `flags` | JSONB nullable | NULL |
| `action_density` | Float nullable | NULL |

Both are additive columns on `audio_transcripts` — no backfill, no downtime.

### Flag types

| type | Meaning |
|---|---|
| `urgent` | Deadlines, emergencies, or high-stakes decisions explicitly mentioned |
| `blocked` | Problems or obstacles preventing progress |
| `conflict` | Disagreement or tension between participants |

Each flag carries `summary` (one sentence), plus optional `segment_start_ms` / `segment_end_ms` anchored to the relevant utterances.

`action_density` is a float in `[0.0, 1.0]`: 0.0 = purely informational meeting, 1.0 = every utterance contains actionable content. Clamped to range in `ai_analysis_worker.py:432–438`.

### Where it lives

```
ai_analysis_worker.py  _SYSTEM_PROMPT     — extended flag schema + definitions
ai_analysis_worker.py  _analyze_transcript — validates/clamps action_density; includes flags + action_density in Kafka payload
ai_task_agent_worker.py _process_command   — reads flags_data + action_density from message; persists to AudioTranscript row post-analysis (lines 532–563)
backend/app/domains/audio/models.py:181–186 — AudioTranscript.flags + .action_density columns
backend/app/domains/audio/schemas.py:158–163 — SentimentFlagOut Pydantic model
backend/app/domains/audio/api.py:782–801    — GET /sessions/{id}/utterances returns flags + action_density
```

### API surface change

`GET /api/v1/audio/sessions/{id}/utterances` now returns:

```json
{
  "session_id": "...",
  "utterances": [...],
  "flags": [
    {
      "type": "urgent",
      "summary": "Director requested the report by Friday",
      "segment_start_ms": 142000,
      "segment_end_ms": 148000
    }
  ],
  "action_density": 0.72
}
```

`flags` and `action_density` are `null` when the transcript has not yet been analysed or the LLM returned nothing.

> [!note] Flag persistence path
> `ai_task_agent_worker._process_command` writes flags **after** task/candidate creation in the same DB transaction. A failure in the flag-write block is logged as a warning and does not roll back the task rows — the broader `await db.commit()` still runs.

---

## projects-fweh — Speaker-Specific Task Assignment

### The bug

The LLM extracts an `assignee_name` field from utterances (e.g. `"assignee_name": "Ahmad Karimov"`). In the **auto-create path** (`AI_TASK_REVIEW_MODE=false`) this field was extracted from the task dict but never passed to `_resolve_assignees`, so it was silently dropped and all tasks fell back to role-based or creator-based assignment.

The review-mode (candidate) path already had `pg_trgm` name matching since the Gemini migration. The auto-create path had no equivalent.

### Fix

`_resolve_assignees` in `ai_task_agent_worker.py` gained a new step **0** before the existing role/department logic:

```
Resolution order (updated):
  0. If assignee_name provided → pg_trgm similarity() on User.full_name
     threshold 0.45; ambiguity delta 0.05 (top-2 within 0.05 → fall through)
  1. assignee_role → Role enum match
  2. assignee_role → Department.name (case-insensitive)
  3. Fall back to creator_id
```

And `_process_command` now passes `assignee_name=assignee_name` to `_resolve_assignees` in the auto-create branch (`ai_task_agent_worker.py:463–466`).

Separately, `ai_analysis_worker.py` `_SYSTEM_PROMPT` was extended to include `assignee_name` in the task schema and instruct the LLM to copy the exact full name from the utterance when the name is known (lines 96–98, 143–148).

> [!warning] pg_trgm must be installed
> `_resolve_assignees` calls `func.similarity()` which requires the `pg_trgm` extension in Postgres. It was already required by the candidate path. No new migration needed — the extension was enabled in an earlier migration.

> [!note] Ambiguity handling
> When two users score within 0.05 of each other, the worker logs the tie and falls through to role resolution rather than guessing. The reviewer can correct the assignee via the review panel even in auto-create post-the-fact via audit log.

### Where it lives

```
ai_task_agent_worker.py _resolve_assignees  — step 0 pg_trgm name match (lines 104–245)
ai_task_agent_worker.py _process_command    — passes assignee_name= in auto-create branch (lines 463–466)
ai_analysis_worker.py   _SYSTEM_PROMPT      — assignee_name field + instructions (lines 97, 143–148)
```

No schema migration for this fix — `assignee_name_hint` on `AiTaskCandidate` already existed (documented in [[Audio System — Gemini Migration]]). The auto-create path does not persist the hint since it resolves to a live `TaskAssignee` row.

---

## Phase 3 progress summary

| BD ID | Task | Status |
|---|---|---|
| `projects-jg04` | Speaker diarization | CLOSED — Gemini returns speaker_id natively |
| `projects-c299` | Speaker → user mapping | SHIPPED — PATCH /speakers endpoint + SpeakerMapModal. See [[Audio System — Speaker Mapping & RBAC]] |
| `projects-4nrh` | Speaker mapping RBAC | SHIPPED — REVIEWER/RAHBAR/SUPER_ADMIN cross-session access added to PATCH /speakers |
| `projects-fweh` | Speaker-specific task assignment | SHIPPED — pg_trgm name resolution in auto-create + review paths |
| `projects-q8ro` | Sentiment + urgency detection | SHIPPED — flags JSONB + action_density on audio_transcripts |
| `projects-dcea` | Meeting analytics dashboard | open |

---

## Gotchas

> [!warning] flags write is best-effort in the same commit
> If `AudioTranscript` row is missing at write time (e.g. transcript deleted between analysis and agent steps), the error is swallowed and flags are lost silently. The tasks/candidates are still created.

> [!warning] action_density only as reliable as the LLM
> The value is clamped to `[0.0, 1.0]` but not validated for calibration. Local llama model and Gemini may score very differently. Do not rely on absolute thresholds across sessions until a calibration baseline is established.

> [!note] assignee_name in auto-create is not stored
> In the auto-create path the `assignee_name` hint is logged but not persisted as a column. Only the resolved `TaskAssignee` UUID survives. The audit log row at `action=ai_created` includes `assignee_name_hint` in `new_data` for traceability.

---

## Related

- [[Audio System — Tasks]]
- [[Audio System — Phase 1 Status]]
- [[Audio System — Phase 2 Status]]
- [[Audio System — Gemini Migration]]
- [[Audio System — Human Review Gate]]
- [[Audio System — Speaker Mapping & RBAC]]
- [[Audio System — Operations]]
