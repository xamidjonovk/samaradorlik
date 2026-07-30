---
title: Recurrences — Structured Types
tags: [recurrences, backend, samaradorlik-5ti]
date: 2026-07-30
status: shipped
---

# Structured Recurrence Types

## Overview

`TaskRecurrence` now supports two modes:

- **Legacy (raw-cron)**: caller provides `cron_expr` + `deadline_offset_hours`. Unchanged.
- **Structured**: caller provides `recurrence_type` + structured fields; backend derives `cron_expr` automatically.

## New Fields on `TaskRecurrence`

| Column | Type | Purpose |
|---|---|---|
| `recurrence_type` | `RecurrenceType` enum (nullable) | `daily` / `weekly` / `monthly` / `quarterly`. NULL = legacy row. |
| `time_of_day` | `Time` (nullable) | Deadline time for the materialized task (local timezone). |
| `day_of_week` | `Integer` (nullable) | 0=Monday…6=Sunday. Required for `weekly`. |
| `day_of_month` | `Integer` (nullable) | 1–31. Required for `monthly` and `quarterly`. |
| `quarter_start_month` | `JSONB` (nullable) | List of months, default `[1,4,7,10]`. Used for `quarterly`. |

## Cron Expression Derivation

| Type | Generated cron (Asia/Tashkent) |
|---|---|
| `daily` | `"0 0 * * *"` |
| `weekly` | `"0 0 * * {(dow+1)%7}"` (spec 0=Mon → cron 1=Mon) |
| `monthly` | `"0 0 {dom} * *"` |
| `quarterly` | `"0 0 {dom} 1,4,7,10 *"` |

The cron fires at midnight local time. `time_of_day` sets the deadline of the materialized task (not the generation time).

## Month-End Clamping

`compute_next_structured()` in `service.py` handles edge cases. Example: `day_of_month=31`:
- January → Jan 31 ✓
- February (non-leap) → Feb 28
- February (leap) → Feb 29
- April → Apr 30

## Deadline Logic in Materialization

In `recurring.py → materialize_one()`:

```
structured row: deadline = today_local.date() + time_of_day
legacy row:     deadline = now_utc + timedelta(hours=deadline_offset_hours)
```

## Atomic Task + Recurrence Creation

`POST /tasks` now accepts an optional `recurrence` field (`TaskRecurrenceInline`). When present:
- `type` is auto-set to `RECURRING`
- Template `Task` and `TaskRecurrence` are created in a single DB transaction

## Files Changed

- `backend/app/domains/recurrences/models.py` — `RecurrenceType` enum + 5 new columns
- `backend/alembic/versions/y1a000recur01_add_structured_recurrence_fields.py` — migration (merges 2 heads)
- `backend/app/domains/recurrences/service.py` — `build_cron_expr()`, `compute_next_structured()`
- `backend/app/celery/tasks/recurring.py` — structured deadline + next_run_at
- `backend/app/domains/recurrences/schemas.py` — `TaskRecurrenceCreate` extended, `TaskRecurrenceInline` added
- `backend/app/domains/recurrences/api.py` — structured create path
- `backend/app/domains/tasks/schemas.py` — `recurrence: Optional[TaskRecurrenceInline]` on `TaskCreate`
- `backend/app/domains/tasks/api.py` — atomic create block
- `backend/tests/test_task_recurrences.py` — 41 unit tests (all passing)

## Remaining

- `samaradorlik-5ti.6` — frontend test still needed (separate pass)
- Frontend `CreateTaskForm.tsx` UI changes — separate epic tasks
