---
title: Task Effort Estimate & Watchdog
tags: [feature, tasks, notifications, celery, shipped]
date: 2026-07-29
status: shipped
---

# Task Effort Estimate, Review Wizard & Slack Watchdog

> [!success] Shipped — epic `samaradorlik-hpj` (4/4)
> Executors size their own work at assignment via a review wizard; a beat-driven
> watchdog nags them to start before the estimate stops fitting the remaining
> time, and re-nags until the wizard is done.

Design spec: `docs/superpowers/specs/2026-07-28-task-effort-estimate-watchdog-design.md`.
Related: [[Telegram Account Linking]].

## What shipped

| bd | Scope |
|----|-------|
| `samaradorlik-hpj.1` | DB columns, `EffortRange`, `AT_RISK_UNSTARTED`, migration |
| `samaradorlik-hpj.2` | `POST /tasks/{id}/review` |
| `samaradorlik-hpj.3` | `estimate_watchdog` celery-beat task |
| `samaradorlik-hpj.4` | Web (Next.js) + mobile (Kotlin) wizard UI |

## The two mechanics

```mermaid
flowchart TD
    A[Creator assigns task] --> B[task.review_requested notification]
    B --> C[Wizard: estimate + priority ack + deadline ack/change]
    C -->|request change| D[deadline_requests PENDING row]
    C --> E[TaskAssignee: effort_estimate, reviewed_at, acks]
    E -->|upper_bound >= remaining| F[Immediate impossible-plan warning]
    B -->|ignored| G[estimate_watchdog re-nags daily until reviewed_at set]
    E --> H{slack <= buffer?}
    H -->|yes| I[AT_RISK_UNSTARTED flag + 'start now']
```

### A. Review wizard (capture)

`POST /v1/tasks/{task_id}/review` — **assignee-only** (403 for creator/admin:
the estimate is that executor's own sizing), 400 on a closed task.

```json
{ "estimate": "2-3 days", "priority_ack": true, "deadline_ack": true }
```

Returns `estimate_exceeds_deadline` so the UI can warn without a second call.

> [!warning] The `EffortRange` wire values ARE the labels
> `<1h`, `1-4h`, `1 day`, `2-3 days`, `4-7 days`, `>1 week` — spaces and angle
> brackets included. Anything that "tidies" them into slugs (`lt_1h`) breaks
> the endpoint with a 422. Display labels are separate resources on both
> clients; `EffortRangeTest` / `TaskReviewDtoTest` lock this.

Upper bounds (hours), mirrored in `EFFORT_UPPER_BOUND_HOURS` and Kotlin
`EffortRange.upperBoundHours`: `1, 4, 24, 72, 168, 336`. `>1 week` is clamped
to two weeks so the slack math stays finite.

Requesting a deadline change and acknowledging the deadline are **mutually
exclusive**; a change needs a reason of ≥3 chars and a future date. Both
clients pre-validate so the user never sees a raw 422. The change routes into
the existing `deadline_requests` flow — `Task.deadline` does not move until
someone approves.

### B. Slack watchdog (celery beat)

`app/celery/tasks/estimate_watchdog.py::check_estimate_slack`, registered as
`estimate-watchdog` (hourly), beside `deadline_check` / `escalation_check`.

```
slack = (deadline - now) - estimate_upper_bound_hours
if slack <= WATCHDOG_SLACK_BUFFER_HOURS:
    notify "start now" + raise AT_RISK_UNSTARTED
```

Dedup rides on **flag existence** — the same trick `escalation_check` uses — so
a slow-burning task nags once, not every tick.

**Re-nag pass:** assignees with `reviewed_at IS NULL` get the wizard prompt
again, throttled by `WIZARD_RENAG_INTERVAL_HOURS` measured against the last
`TASK_REVIEW_REQUESTED` notification row (survives redeploys, matches what the
user actually saw).

Skips: no deadline, terminal/LOCKED task, paused deadline (BLOCKED), or an
assignee who already started.

## Config

| Setting | Default | Meaning |
|---|---|---|
| `WATCHDOG_SLACK_BUFFER_HOURS` | `0` | Warn when slack drops to/below this. Raise to nag earlier. |
| `ESTIMATE_WATCHDOG_SCAN_INTERVAL_MIN` | `60` | Beat cadence. |
| `WIZARD_RENAG_INTERVAL_HOURS` | `24` | Gap between wizard re-nags. |

## Gotchas found while building

> [!warning] `notificationtype` stores enum NAMES, not values
> Unlike `taskflagtype` (which uses `values_callable`), `NotificationType` has
> none — so SQLAlchemy persists `TASK_REVIEW_REQUESTED`, not
> `task_review_requested`. Migration `d8e9f0a1b2c3` added a lower-case
> `response_irrelevant` label that was therefore **unreachable**; `f1a2b3c4d5e6`
> adds `RESPONSE_IRRELEVANT` too, fixing that latent bug. Any future
> notification type must add the **upper-case** label.

> [!note] Widening an enum surfaces missing UI mappings
> Adding `at_risk_unstarted` + `irrelevant_response` to `TaskFlagType` made
> `tsc` fail on three `Record<TaskFlagType, …>` maps and made Kotlin's
> exhaustive `when` fail in `TaskLabels.kt`. Both were real gaps —
> `irrelevant_response` had been renderable by the backend with no client
> label since samaradorlik-6fo.

> [!note] `core:data` cannot depend on `feature:tasks`
> `EffortRange` lives in `:feature:tasks`, so `TaskRepository.submitReview`
> takes the **wire String**, not the enum. The feature layer converts.

> [!note] `TaskDetailViewModel` is at its `combine` arity ceiling
> It already merges ~31 flows, so the mobile wizard is a self-contained
> composable with local state rather than six more flows on that VM.

## Verification

- Backend: `tests/test_task_review_wizard.py` (7) + `tests/test_estimate_watchdog.py` (11) — 18 pass, including after a full migration downgrade→upgrade cycle.
- Watchdog verified end-to-end through the real broker (`send_task` → `{'at_risk': 0, 'renagged': 0, 'scanned': 0}`).
- Web: `tsc --noEmit` clean.
- Mobile: `:feature:tasks`, `:core:data`, `:core:network` compile; unit tests green.

> [!warning] Pre-existing, not caused by this epic
> Running the **whole** backend suite at once fails en masse (baseline on a
> clean tree: 294 failed / 152 errors) from shared-DB state between test
> modules. Per-file runs are green. Separately,
> `test_escalation_engine.py::test_create_task_rejects_locked_assignee` fails
> with 422≠409 (taskflow validation ordering) both before and after this work.
