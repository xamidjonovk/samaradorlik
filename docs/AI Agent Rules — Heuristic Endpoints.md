---
title: "AI Agent Rules — Heuristic Analysis Endpoints"
tags: [ai, heuristics, risk, task-management, backend]
date: 2026-05-18
status: active
---

# AI Agent Rules — Heuristic Analysis Endpoints

## Overview

Implements TASK_FLOW.md §14 — lightweight rule-based analysis with no ML.
Four read-only endpoints expose live heuristic signals to the frontend
and monitoring dashboards.

> [!note] BD Issue
> Implemented in `projects-3lf`. Unblocks `projects-qvz` (frontend widgets).

---

## Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/ai/risk-tasks` | High-risk tasks (deadline < 24h, not IN_REVIEW) |
| GET | `/ai/hidden-blockers` | Tasks silently stuck with no activity |
| GET | `/ai/reassignment-suggestions` | Overloaded / repeatedly delayed executors |
| GET | `/ai/prioritized` | Active tasks sorted by deadline → escalation → priority |

All endpoints require `TASK_READ` permission. Optional query params: `department_id`, `user_id`.

---

## Business Rules

### High-Risk Tasks (`/ai/risk-tasks`)

A task is high-risk when:
- `deadline` is not null
- `deadline` is within `HIGH_RISK_DEADLINE_HOURS` (default 24h)
- `status` is NOT `IN_REVIEW`, `COMPLETED`, `CANCELLED`, or `ARCHIVED`

Response includes `hours_until_deadline` for urgency sorting.

### Hidden Blockers (`/ai/hidden-blockers`)

A task is a hidden blocker candidate when:
- Status is in `{ASSIGNED, IN_PROGRESS, IN_REVIEW, BLOCKED}`
- `updated_at` is older than `HIDDEN_BLOCKER_INACTIVITY_HOURS` (default 48h)
- No open explicit `Blocker` record exists (those are already visible)

Response includes `hours_since_update`.

### Reassignment Suggestions (`/ai/reassignment-suggestions`)

A user is flagged when:
- (a) They have ≥ `REASSIGNMENT_MAX_ACTIVE_TASKS` active tasks (default 5), OR
- (b) They have ≥ `REASSIGNMENT_DELAY_COUNT` active DELAYED flags (default 2)

Response includes `reasons` list, `active_task_count`, `delayed_task_count`, and `task_ids`.

### Prioritized Tasks (`/ai/prioritized`)

Active tasks sorted by:
1. Deadline proximity (soonest first; tasks without deadline last)
2. Escalation level (ESCALATED flag active → higher priority)
3. Priority enum (HIGH > MEDIUM > LOW)

Response includes `is_escalated` bool.

---

## Code Location

```
backend/app/domains/ai/
  __init__.py      — empty package marker
  api.py           — FastAPI router (prefix /ai)
  service.py       — heuristic queries (SQLAlchemy async)
  schemas.py       — Pydantic response models
```

Router registered in `backend/app/main.py`:
```python
api_router.include_router(ai.router)
```

---

## Configurable Thresholds

Edit `backend/app/domains/ai/service.py` module-level constants:

| Constant | Default | Meaning |
|---|---|---|
| `HIGH_RISK_DEADLINE_HOURS` | 24 | Hours before deadline → high-risk |
| `HIDDEN_BLOCKER_INACTIVITY_HOURS` | 48 | Hours of silence → hidden blocker |
| `REASSIGNMENT_MAX_ACTIVE_TASKS` | 5 | Active task overload threshold |
| `REASSIGNMENT_DELAY_COUNT` | 2 | Repeated delay threshold |

> [!warning] No DB migration needed
> All heuristics are computed at query time from existing tables.
> No new tables or columns were added for this feature.

---

## Related Notes

- [[AI Analysis — Local LLM]] — LLM worker for audio transcripts
- [[Audio System — Plan]] — full audio pipeline architecture
