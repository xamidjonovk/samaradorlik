---
title: Audio System — Human Review Gate
tags:
  - audio
  - ai
  - review
  - tasks
date: 2026-05-07
status: shipped
---

# Human Review Gate (projects-bhvq)

AI-extracted tasks from meetings land in a **review queue** instead of being written directly to the tasks table. The reviewer approves, edits, or rejects each candidate before any real Task row is committed.

## Feature flag

Set in `backend/app/shared/core/config.py`:

```env
AI_TASK_REVIEW_MODE=true   # default — candidates only, no auto-create
AI_TASK_REVIEW_MODE=false  # legacy — tasks created immediately (original Phase 1 behaviour)
```

> [!warning] Keep flag=true in production
> Setting `AI_TASK_REVIEW_MODE=false` reverts to automatic Task creation with no human gate. Only use in testing or batch-import scenarios.

## Pipeline shape

```mermaid
graph LR
    A[audio.transcripts.final] --> B[ai-analysis-worker]
    B --> C[ai.task.commands]
    C --> D{AI_TASK_REVIEW_MODE?}
    D -- true --> E[(ai_task_candidates\npending_review)]
    D -- false --> F[(tasks table\nautocreated)]
    E --> G[Reviewer approves / edits / rejects]
    G -- approve --> H[(tasks table\nvia approval path)]
    G -- reject --> I[candidate.status=rejected\nno Task created]
```

## New DB table

`ai_task_candidates` — migration `c2d3e4f5a6b7`.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `session_id` | UUID FK audio_sessions | nullable, SET NULL on purge |
| `transcript_id` | UUID FK audio_transcripts | nullable |
| `created_by` | UUID FK users | the recording user |
| `title` | String(500) | AI-extracted; reviewer can override |
| `description` | Text | |
| `assignee_role` | String(255) | raw role hint from AI |
| `deadline_raw` | String(100) | ISO or relative ("3 days") |
| `priority` | String(20) | low / medium / high |
| `status` | ENUM | pending_review / approved / rejected |
| `reviewed_by` | UUID FK users | null until reviewed |
| `reviewed_at` | DateTime | |
| `rejection_reason` | Text | |
| `task_id` | UUID FK tasks | populated on approve |

## API surface

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/audio/candidates` | List candidates — defaults to `status=pending_review` |
| POST | `/api/v1/audio/candidates/{id}/approve` | Approve + optional overrides → creates Task |
| POST | `/api/v1/audio/candidates/{id}/reject` | Reject with reason |

Query params on GET: `session_id` (filter to one session), `status` (all statuses).

## Frontend

- `frontend/src/lib/aiCandidateApi.ts` — typed REST client
- `frontend/src/components/AiTaskReviewPanel.tsx` — review UI
- Mounted on `/meetings` after session end via `onSessionEnd` callback on `AudioRecorder`

The panel auto-loads `pending_review` candidates for the just-ended session and renders an editable card per candidate with Approve / Edit / Reject actions.

## Related

- [[Audio System — Phase 1 Status]]
- [[Audio System — Plan]]
