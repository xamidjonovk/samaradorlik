---
title: Task Effort Estimate & Watchdog — Design
tags: [feature, tasks, notifications, celery, spec]
date: 2026-07-28
status: approved
---

# Task Effort Estimate, Review Wizard & Slack Watchdog — Design

> [!success] Approved
> Executor sets an effort estimate at assignment via a review wizard; a
> beat-driven watchdog warns them to start when `deadline − now − estimate`
> slack runs low. Re-nags across web/mobile/telegram until the wizard is done.

## Goal

Involve executors on tasks at the right time and improve flow autonomously by:
1. Capturing a per-executor **effort estimate** at assignment.
2. Running a **slack watchdog** that nags the executor to start before the
   estimate no longer fits the remaining time.
3. **Re-nagging** until the executor completes the review wizard.

## Two mechanics

### A. Review wizard (capture)
```mermaid
flowchart TD
    A[Creator assigns task] --> B[Executor gets 'review task' notification/wizard]
    B --> C[Pick effort estimate range]
    B --> D[See priority → confirm acknowledged]
    B --> E[See deadline → acknowledge OR request change]
    E -->|request change| F[Existing deadline_requests flow]
    C & D & E --> G[POST /tasks/id/review]
    G --> H[TaskAssignee: effort_estimate, reviewed_at, acks set]
    B -->|ignored| I[Re-nag daily/escalating until reviewed_at set]
```

Effort ranges (enum `EffortRange`): `<1h`, `1-4h`, `1 day`, `2-3 days`,
`4-7 days`, `>1 week`. Each maps to an **upper-bound hours** value used by the
watchdog.

### B. Slack watchdog (celery beat)
New beat task `estimate_watchdog`, registered beside `deadline_check` /
`escalation_check`.

```
For each task NOT yet IN_PROGRESS with an estimate + deadline:
    slack = (deadline − now) − estimate_upper_bound(range)
    if slack <= WATCHDOG_SLACK_BUFFER:
        notify executor "start now — estimate no longer fits remaining time"
        raise TaskFlag AT_RISK_UNSTARTED (deduped — no spam)

At assignment, if estimate_upper_bound >= time_until_deadline:
    immediate "estimate may not fit deadline" warning (impossible-plan catch)
```

Example: deadline in 7d, estimate `2-3 days` (ub 3d) → safe until ~4d elapsed,
then warn.

## Components

### DB — extend `task_assignees`
- `effort_estimate` (enum `EffortRange`, nullable)
- `reviewed_at` (datetime, nullable)
- `priority_ack` (bool, default false)
- `deadline_ack` (bool, default false)
- New `TaskFlagType.AT_RISK_UNSTARTED`.
- Alembic migration chained off the **current single head**.

### Celery beat — `estimate_watchdog.py`
- Slack scan (warn at-risk unstarted, dedup via flag existence like escalation).
- Re-nag pass for tasks missing `reviewed_at`.
- Registered in the beat schedule.

### API
- `POST /tasks/{id}/review` — `{estimate, priority_ack, deadline_ack}`; a
  deadline-change request routes to existing `deadline_requests`.
- Estimate surfaced in task GET.

### Notifications
- Reuse notifications domain + policy / quiet-hours.
- Channels: web IN_APP/PUSH, mobile FCM, Telegram text (once linked; degrade
  gracefully if not linked).

### Frontend / Mobile
- Wizard UI: modal on assignment + entry from task detail; range picker,
  priority-ack, deadline-ack / request-change.
- Telegram: **notification text only** until Telegram bot inline actions ship
  (see boundary below).

## Boundary with Telegram
Telegram-channel *interactive* wizard (inline range buttons) depends on the
Telegram bot **phase-2 actions** — not part of the linking phase-1 spec. Until
then, F3 Telegram delivery is **notification text only**; range-pick stays on
web/mobile. See [[Telegram Account Linking]].

## Config
- `WATCHDOG_SLACK_BUFFER` (grace before deadline, default 0).
- `WIZARD_RENAG_INTERVAL` (default daily).
- Estimate range → upper-bound-hours mapping table.

## Error handling
- No deadline → skip watchdog (nothing to compute).
- No estimate → re-nag path, not watchdog.
- Task already IN_PROGRESS → dropped from watchdog.

## Testing
- Watchdog slack math: safe / at-risk boundary.
- Impossible-plan immediate warn at assignment.
- Re-nag until reviewed; dedup no-spam.
- No-deadline skip; IN_PROGRESS drop.

## Open decisions (resolved)
- Capture point: **on assignment** (task may still be NEW), not on IN_PROGRESS.
- Watchdog: **slack-based** — nag when `remaining − estimate` runs low.
- Wizard content: **estimate + confirm priority + acknowledge deadline**.
- Telegram: **notification text only** until bot phase-2 actions.

## Related
- [[Telegram Account Linking]]
- Reuses existing `deadline_check` / `escalation_check` beat patterns and
  `deadline_requests` domain.
