---
title: Telegram as Task-Management Platform (phase 2) — Design
tags: [feature, telegram, tasks, voice, rbac, notifications, spec]
date: 2026-07-29
status: approved
---

# Telegram as Task-Management Platform (phase 2) — Design

> [!success] Approved
> Builds on Telegram linking (phase 1, epic samaradorlik-47k). Every bot action
> resolves `telegram_user_id → platform user` and reuses existing backend
> services + permission dependencies. No duplicated auth, no duplicated task
> logic.

## Goal

Make Telegram a first-class surface for task management:
1. **Voice → Task** — a RAHBAR / dept head sends a voice message; it becomes
   real platform task(s), role-gated.
2. **Executor / reviewer task management** — linked users receive notifications
   in Telegram and act on tasks (view, status moves, respond with file
   attachments, review approve/reject) via inline buttons, all roles mirrored.

## Guiding principle — reuse, don't reimplement

- Voice→task reuses the **Virtual Office audio pipeline** (`virtual_office.service.run_audio` → transcribe → extract → auto-assign → real tasks), including its `_MANAGE` permission gate.
- All actions call the **same backend services** as web (`create_task`, `create_task_response`, status-transition service, review/approval service) as the resolved user.
- RBAC is enforced by the **existing permission dependencies**, never re-implemented in the bot.

## A. Voice → Task

```mermaid
sequenceDiagram
    actor M as Manager (RAHBAR / head)
    participant Bot as Bot worker
    participant API as Backend (VO service)
    participant G as Gemini STT

    M->>Bot: voice message
    Bot->>API: resolve telegram_user_id → user
    Bot->>API: reuse VO run_audio(user, bytes) [_MANAGE gate]
    alt lacks _MANAGE
        API-->>Bot: not permitted
        Bot->>M: "you can't create tasks"
    else permitted
        API->>G: transcribe
        API->>API: extract + auto-assign (same as web VO) → real tasks
        API-->>Bot: created_task_ids
        Bot->>M: "created N task(s)" + [Edit] inline button
    end
```

- Auto-assign exactly like web VO does today (no new assignee UX).
- Bot reports created task(s) with an **Edit** inline button (deep to task).

## B. Executor / reviewer task management

```mermaid
flowchart TD
    N[Platform event: assigned/deadline/at-risk/irrelevant] --> C[TELEGRAM channel sender]
    C -->|linked + not quiet-hours| T[Telegram message + inline buttons]
    T --> V[View task in-chat]
    T --> S[Start / Send to review]
    T --> R[Submit response + files]
    T --> A[Approve / Reject — reviewer roles]
    V & S & R & A --> RES[resolve tg_user → user]
    RES --> DEP[existing permission deps + STATUS_TRANSITIONS]
    DEP --> SVC[existing backend services]
```

Actions (all inline-button driven, all reuse backend as resolved user):
- **Notifications → Telegram:** assigned, deadline, at-risk (epic hpj),
  irrelevant-response (epic 6fo).
- **View task** in-chat.
- **Status moves:** ASSIGNED→IN_PROGRESS, IN_PROGRESS→IN_REVIEW — honor
  `STATUS_TRANSITIONS` + permission deps.
- **Submit response + files:** text + attachments → download from Telegram →
  MinIO `put_object` → `create_task_response`; triggers relevance analysis (6fo).
- **Review actions:** reviewer/creator roles → approve→COMPLETED /
  reject→IN_PROGRESS.

## Components

### Notifications domain
- Add `NotificationChannel.TELEGRAM`.
- Telegram sender: push to linked users via bot API; respect quiet-hours /
  push policy; skip unlinked users.
- Channel preference row support for TELEGRAM.
- Migration chained off the current single head.

### Bot worker (extends TG-3 long-poll worker)
- Callback-query router for inline buttons.
- Command/message handlers: voice, response text+files, status, review.
- Telegram file download → MinIO (cap 20 MB — Telegram bot download limit).
- Every handler calls backend services **as the resolved user**.

### Shared helper
- `resolve_telegram_user(telegram_user_id) → User` (raise / prompt-to-link if
  unlinked), feeding existing permission dependencies.

### Reuse (no new business logic)
- VO `run_audio`, `create_task`, `create_task_response`, status-transition
  service, review/approval service, RBAC permission deps, MinIO `put_object`.

### Frontend / Mobile
- None required (Telegram-only). Optional: TELEGRAM channel toggle in existing
  notification settings.

## RBAC priority (explicit requirement)
Every bot action runs through the **same permission dependency as web**.
Voice→task gated by VO `_MANAGE`; review actions gated by reviewer/creator
perms. The bot is never a role-bypass surface.

## Error handling
- Unlinked user acts → prompt to link (deeplink from phase 1).
- Permission denied → explicit bot message (same check as web).
- File too big (>20 MB) / bad type → reject with reason.
- Callback on stale task (already moved) → refresh state + inform.

## Testing
- User resolution: linked / unlinked.
- Permission-denied path per action.
- Voice→task reuse (mocked STT) → tasks created via VO path.
- Response+file submit → `TaskResponse` created, files in MinIO.
- Status move honors `STATUS_TRANSITIONS`.
- Review approve / reject transitions.
- Notification fan-out to TELEGRAM respects quiet-hours + skips unlinked.

## Open decisions (resolved)
- Voice parse: **reuse VO audio→task flow** (`run_audio`), not a new pipeline.
- Assignee: **auto-assign like VO does now**, report with Edit button.
- RBAC: **resolve to platform user, reuse existing permission deps**.
- Executor scope: **all four** — notify+view, status moves, response+files,
  review actions.
- Delivery: **new TELEGRAM channel + callback handlers in existing bot worker**.
- File cap: **20 MB** (Telegram bot download limit).

## Dependencies / follow-ups
- Requires phase-1 linking (epic samaradorlik-47k) + its first-login fix
  (epic samaradorlik-qdt).
- Unblocks epic **hpj** review-wizard interactive Telegram delivery
  (range-pick via inline buttons) — a separate follow-up, not in this scope.
- Response submission triggers epic **6fo** relevance analysis.

## Related
- [[Telegram Account Linking]]
- [[Task Response Relevance Analysis]]
- [[Task Effort Estimate & Watchdog]]
- Reuses [[Virtual Office — Async Flow & STT Optimization]] audio pipeline
