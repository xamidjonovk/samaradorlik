---
title: Audio System — Phase 4 Status
tags:
  - audio
  - phase4
  - workflow
  - temporal
date: 2026-05-18
status: in-progress
---

# Audio System — Phase 4 Status

Phase 4: Enterprise Orchestration. Tracks shipped items.

---

## projects-n01j — Durable Pipeline Workflow

> [!success] Shipped 2026-05-18
> Crash-safe resume from last checkpoint without deploying a Temporal server.

### What shipped

**New table: `pipeline_runs`** (migration `i3j4k5l6m7n8`)

Tracks per-session workflow progress. One row per session, updated after each step completes.

| Column | Purpose |
|---|---|
| `session_id` | FK → audio_sessions (UNIQUE — one run per session) |
| `status` | pending / running / completed / failed / retrying |
| `current_step` | Last step attempted |
| `step_completions` | JSONB map: step_name → {completed_at, result} |
| `retry_count` | Incremented on each Kafka redeliver |
| `error_reason` | Last failure message |

**New module: `backend/app/domains/audio/pipeline_run.py`**

Checkpoint helper API:

```python
run = await get_or_create_run(db, session_id)
if await step_needed(run, PipelineStep.DOWNLOAD_CHUNKS):
    data = await do_work()
    await mark_step_done(db, run, PipelineStep.DOWNLOAD_CHUNKS, result=data)
```

Functions:
- `get_or_create_run()` — resume or create; increments retry_count on reuse
- `step_needed()` — returns False when step already in `step_completions`
- `mark_step_done()` — writes checkpoint atomically
- `mark_run_completed/failed()` — terminal state transitions
- `get_step_result()` — read stored result for a completed step
- `list_stalled_runs()` — admin query for stuck RUNNING/RETRYING runs

**Modified: `backend/app/domains/audio/finalize.py`**

`finalize_session()` now uses PipelineRun checkpoints:

```
Step 0: idempotency guard (existing transcript → re-publish + return)
Step 1: DOWNLOAD_CHUNKS — MinIO fetch + ffmpeg concat + re-encode
        → checkpointed; on Kafka redeliver, result is read from step_completions
Step 2: TRANSCRIBE — persist AudioTranscript row (is_final=True)
        → checkpointed; on Kafka redeliver, finds existing row by session_id
Steps 3+4: ANALYZE + CREATE_TASKS via downstream Kafka consumers
           (ai_analysis_worker + ai_task_agent_worker already have manual-commit
           Kafka offset as their own durability mechanism)
```

**New endpoint: `GET /audio/sessions/{id}/pipeline-status`**

Returns PipelineRun state for admin/owner visibility:

```json
{
  "session_id": "...",
  "run_id": "...",
  "status": "completed",
  "current_step": "transcribe",
  "step_completions": {
    "download_chunks": {"completed_at": "...", "result": {"chunk_count": 5}},
    "transcribe": {"completed_at": "...", "result": {"transcript_id": "..."}}
  },
  "retry_count": 0,
  "error_reason": null,
  "started_at": "...",
  "completed_at": "..."
}
```

### Why no Temporal server

Full Temporal.io migration requires:
- Deploying Temporal server + UI + persistence backend (Postgres or Cassandra)
- Rewriting all Kafka consumer loops as Temporal workflows
- Separate Temporal worker processes

This implementation delivers the **core benefit** — resume from last checkpoint on crash — using only an additional Postgres table. The Kafka-based pipeline architecture (with manual-commit offset policy already in place for steps 3+4) provides the remaining durability guarantees.

> [!note]
> If Temporal is deployed in a future infrastructure sprint, the `PipelineRun` checkpoint model maps cleanly to Temporal workflow history: each `step_completions` entry is a "workflow activity result" and `retry_count` is Temporal's retry counter.

### Pipeline step enum

```
download_chunks  — MinIO fetch + ffmpeg concat/re-encode
transcribe       — Gemini batch STT → AudioTranscript row
analyze          — LLM task/flag/report extraction (ai_analysis_worker)
create_tasks     — write candidates / live tasks (ai_task_agent_worker)
```

---

## Remaining Phase 4 tasks

| BD ID | Task | Status |
|---|---|---|
| `projects-6ohe` | Parallel multi-agent processing pipeline | open |
| `projects-fdl1` | Mobile recording — Android | open |
| `projects-qw31` | Org-wide recording monitor | ✅ CLOSED |
| `projects-asi3` | Recurring meeting templates | ✅ CLOSED |
| `projects-f8gr` | AI decision audit trail | ✅ CLOSED |
