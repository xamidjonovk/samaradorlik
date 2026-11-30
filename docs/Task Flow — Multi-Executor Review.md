---
title: Task Flow — Multi-Executor Review
tags: [tasks, review, multi-executor, workflow]
date: 2026-07-04
status: implemented
---

# Task Flow — Multi-Executor Review

> [!success] samaradorlik-qck
> Per-executor self-completion + gated send-to-review for tasks with more than
> one executor. Implements [[TASK_FLOW]] §5. See also
> [[Task Flow — Assignment Rules]].

## Problem

`IN_PROGRESS → IN_REVIEW` is gated on **ALL executors = COMPLETED** (§5). The
old backend flipped the caller's row to COMPLETED then **threw 400** if any peer
was unfinished. On a multi-executor task the first executor to finish had no way
to signal "I'm done" — every attempt was an error, and the web UI exposed no
per-executor Complete control at all.

## Behaviour now

```mermaid
flowchart LR
  A[Executor pushes → IN_REVIEW] --> B{caller is an executor?}
  B -- yes --> C[flip own row → COMPLETED]
  B -- no --> D[no self-complete]
  C --> E{all executors COMPLETED?}
  D --> E
  E -- no --> F[200 · task stays IN_PROGRESS]
  E -- yes --> G[transition → IN_REVIEW · start approval round]
```

- Any executor marks **only their own** row done via
  `POST /tasks/{id}/assignees/{uid}/status {status: completed}` — the **"Men
  bajardim"** button. Does not touch `Task.status`.
- Pushing `→ in_review` while peers are unfinished is **not an error**: caller
  self-completes, response is `200` with the task still `IN_PROGRESS`.
- Once every executor is COMPLETED, **any assignee** sees **"Ko'rikka
  yuborish"** → transitions to `IN_REVIEW` and snapshots the approval round.
- Sole-executor task still collapses to a single click.

> [!note] Creator (non-executor) pushing → in_review
> No row to self-complete; if peers unfinished the call is a 200 no-op (task
> stays IN_PROGRESS), not a 400.

### Code map

| Layer | Location |
|---|---|
| Gate + self-complete + no-op early return | `backend/app/domains/tasks/api.py` `update_status` |
| Per-executor status endpoint | `backend/app/domains/tasks/api.py` `update_assignee_status` |
| `all_executors_done` | `backend/app/domains/tasks/aggregation.py` |
| Web: Complete btn + gated CTA + derived `allExecutorsDone`/`myAssignee` | `frontend/src/components/tasks/TaskDrawer.tsx` |
| Web shared client | `shared/src/api/index.ts` `updateAssigneeStatus` |
| Tests | `backend/tests/test_task_aggregation.py` |

## Sub-task deadline — timezone fix

Same change hardened the sub-task-within-parent deadline check.

> [!warning] The bug
> Web deadline picker is `<input type="datetime-local">` (LOCAL wall-clock) but
> the parent-deadline `max=` clamp used `new Date(parentDeadline).toISOString()`
> (UTC). In **Asia/Tashkent (+05:00)** the clamp drifted 5h — user could pick a
> sub-task deadline up to 5h past the parent, or was blocked 5h early.

- **Web** — `CreateTaskForm.tsx` now clamps via `toLocalDatetimeValue()`
  (offset-corrected local string). Submit path (`new Date(...).toISOString()`)
  was already correct.
- **Backend** — `api.py` create endpoint normalises both sides to aware-UTC
  before `>` compare (naive datetime treated as UTC) → no `TypeError`, no drift.
- **Platform (Kotlin)** — TZ already correct (`Instant` + `ISO_INSTANT`). It has
  **no** local parent-deadline clamp; presets can exceed parent → backend 400.
  Filed as follow-up **samaradorlik-wnk** (needs `parentDeadline` plumbed through
  `Route.TaskNew`).

## Mobile — exact date + time picker (samaradorlik-bj4)

> [!note] Before
> The Android task/subtask create form offered **only** fixed preset chips
> (Yo'q / Bugun / Ertaga / +3 / +7 kun), each anchored at 18:00 local. No way to
> pick an exact date or time.

Added a **"Aniq sana"** (Exact date) chip alongside the presets. Tapping it runs
a themed two-step Material 3 flow:

```mermaid
flowchart LR
  A[Aniq sana chip] --> B[DatePickerDialog · future dates only]
  B --> C[TimePicker · 24h clock]
  C --> D[LocalDate.atTime → ZoneId.systemDefault → Instant]
  D --> E[onDeadlineCustomChanged · preset=Custom]
```

- Both dialogs inherit `MaterialTheme.colorScheme` (primary `#7C5CFC` accent) →
  theme match is automatic; no per-widget color overrides.
- M3 ships no bundled time-picker dialog scaffold → `TimePicker` is wrapped in an
  `AlertDialog` (`TimePickerDialog` helper) so confirm/cancel match the date step.
- `FutureSelectableDates` blocks past calendar days.
- **TZ**: picked local date+time → `ZoneId.systemDefault()` → `Instant` →
  `ISO_INSTANT` on the wire (offset-correct, matches backend UTC).

| Concern | Location |
|---|---|
| `DeadlinePreset.Custom` | `TaskNewUiState.kt` |
| `onDeadlineCustomChanged(Instant)` | `TaskNewViewModel.kt` |
| Custom chip + `DatePickerDialog` + `TimePickerDialog` + `FutureSelectableDates` | `TaskNewScreen.kt` `DeadlineCard` |
| Route wiring | `TaskNewRoute.kt` |
| Strings | `tasks_new_deadline_custom` (uz + en) |

> [!note] Presets retained
> The preset chips still work and still anchor at 18:00. Custom is purely
> additive — it just sets `preset=Custom` + an exact `Instant`.
