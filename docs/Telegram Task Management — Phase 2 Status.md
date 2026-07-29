---
title: Telegram Task Management — Phase 2 Status
tags:
  - telegram
  - tasks
  - voice
  - rbac
  - notifications
  - status
  - phase-2
date: 2026-07-29
status: shipped
---

# Telegram Task Management — Phase 2 Status (2026-07-29)

Epic `samaradorlik-0z6`, all 6 tasks closed. Turns Telegram into a first-class
task surface on top of the phase-1 binding ([[Telegram Account Linking — Phase 1 Status]]):
voice → tasks, inline-button status moves, response submission with files, and
reviewer approve/reject. Design:
`docs/superpowers/specs/2026-07-29-telegram-task-management-design.md`.

## Guiding principle — reuse, don't reimplement

> [!warning] The bot is never a role-bypass surface
> Every action resolves `telegram_user_id → User` and then calls **the same
> function the web API routes to**, passing that user as `current_user`. The
> route handlers are plain async functions whose `Depends(...)` defaults only
> bind when FastAPI invokes them, so calling them directly runs the identical
> body — every permission check, `STATUS_TRANSITIONS` guard, audit-log write,
> notification fan-out and Kafka publish fires exactly once, exactly as on web.

`app/domains/telegram/actions.py` is that seam and holds **no** business logic;
it only translates `HTTPException` into `ActionError`, which the bot renders as
a reply.

## Flow

```mermaid
flowchart TD
    N[Platform event: assigned/deadline/at-risk/irrelevant] --> C[consumer.py allowlist]
    C -->|linked + channel on + not quiet-hours| T[Telegram message + inline buttons]
    T --> V[View task]
    T --> S[Start / Send to review]
    T --> R[Respond + files]
    T --> A[Approve / Reject]
    V & S & R & A --> RES[resolve tg_user → User]
    RES --> ACT[actions.py → existing web handler]
    ACT --> SVC[permission deps + STATUS_TRANSITIONS + services]
```

## BD ↔ code map

| Task | What shipped |
|---|---|
| `0z6.1` TGP2-1 | `identity.py` (`resolve_telegram_user`), `sender.py` (TELEGRAM channel), `NotificationChannel.TELEGRAM`, migration `a3b4c5d6e7f8`; 14 tests |
| `0z6.2` TGP2-2 | `actions.py` + callback-query router, task view, status moves in `bot.py`; covered by 18 tests |
| `0z6.3` TGP2-3 | `voice_tasks.py` — VO `run_audio` reuse behind `VIRTUAL_OFFICE_MANAGE`; 5 tests |
| `0z6.4` TGP2-4 | `handle_response_message` + `_store_attachment` (Telegram file → MinIO → `TaskFile` → `create_task_response`) |
| `0z6.5` TGP2-5 | `CB_APPROVE` / `CB_REJECT` + `handle_reject_reason` two-step flow |
| `0z6.6` TGP2-6 | `consumer.py` — second handler on the shared notification publisher; 13 tests |

## Design decisions

- **Callback data is `verb:task_hex[:arg]`, not JSON.** Telegram caps
  `callback_data` at 64 bytes; a bare `uuid.hex` is 32, leaving room for a verb
  and one short argument.
- **Buttons are derived from real task state.** `build_task_keyboard` reads
  `STATUS_TRANSITIONS` via `actions.allowed_status_targets`, so a rendered
  button can never offer an illegal transition. A callback that lost the race
  (someone else moved the task) replies `MSG_STALE_CALLBACK` and re-renders
  instead of surfacing a raw 400.
- **Only executor moves are offered** (`ASSIGNED→IN_PROGRESS`,
  `IN_PROGRESS→IN_REVIEW`). `CANCELLED` is a manager action and stays on web —
  it is not a one-tap button.
- **Reject is two-step.** The backend requires a reason of ≥3 chars, so the
  task id parks in `_awaiting_reject` and the next text message becomes the
  reason. Approve stays one tap.
- **Quiet hours skip rather than defer.** The FCM path re-enqueues via Celery
  with an eta; a Telegram message carries inline buttons whose task state would
  likely be stale hours later, so deferring would surface dead buttons.
- **Fan-out is an allowlist** (`consumer.TELEGRAM_EVENTS`, 8 events). Telegram
  is a chat surface — mirroring every in-app notification there would be spam.
  A new platform event stays off Telegram until explicitly opted in.
- **The settings toggle needed no API change.** `PreferenceUpdate.channel` is
  typed as the `NotificationChannel` enum, so `PATCH /notifications/preferences`
  accepted `TELEGRAM` the moment the member existed. Absent row = enabled,
  matching how the other channels treat a missing preference.

## Gotchas

> [!warning] The channel enum stores member NAMES, not values
> `notificationchannel` in Postgres holds `IN_APP`/`PUSH`/…, because this
> `SAEnum` was declared **without** `values_callable` (unlike `pushpriority`
> and friends, which do use it and therefore store `.value`). The migration
> adds `'TELEGRAM'`, not `'telegram'`. Verify with:
> `SELECT enumlabel FROM pg_enum e JOIN pg_type t ON t.oid=e.enumtypid WHERE t.typname='notificationchannel';`

> [!note] Migration chained off `f1a2b3c4d5e6`
> A naive grep reports 8 heads because merge revisions declare multi-parent
> tuples (sometimes multi-line). `alembic heads` is the authority and reported
> exactly one — see [[Alembic single-head rule]].

> [!warning] `require_permission` cannot be reused directly off-request
> `auth.deps.require_permission` is a FastAPI dependency *factory*; there is no
> request in a bot worker. `voice_tasks.can_create_tasks` calls the underlying
> `perm_service.has_permission(user, perm, db=, redis=)` instead — the same
> DB-backed rule the dependency wraps, so the answer is identical.
> (Note there are **two** `require_permission` symbols: the async DB-backed one
> in `auth/deps.py` used by routes, and a static role-map decorator in
> `shared/core/rbac.py`. The VO routes use the former.)

> [!note] Fan-out never raises into the emitting transaction
> `consumer._handle` wraps everything in try/except and `sender.send_to_user`
> swallows delivery errors, so a Bot API outage cannot fail the request that
> produced the notification.

> [!note] The 20 MB cap is Telegram's, not ours
> `MAX_TELEGRAM_FILE_BYTES` — the Bot API refuses to *serve* downloads above
> 20 MB, so a larger file can never be fetched however it was sent. Oversize is
> rejected from the advertised `file_size` **before** downloading.

## Verification

- Backend: **83 tests pass** across the six telegram files
  (`test_telegram_{bot,link,identity_sender,task_actions,voice_tasks,fanout}.py`).
- Migration `a3b4c5d6e7f8` applied to the live DB; `alembic heads` reports a
  single head and `TELEGRAM` is present in the `notificationchannel` enum.
- `app.main` imports clean with **2** publisher handlers registered
  (notifications, then telegram) — no import cycle.
- The running `hokimiyat_telegram_bot` container imports all phase-2 modules.
- Full suite unchanged vs baseline: **193 failed / 264 passed** before,
  **193 failed / 314 passed** after (+50 = the new tests). The 193 are the
  pre-existing isolation failures documented in
  [[Telegram Account Linking — Phase 1 Status]], not regressions — verified by
  stashing this branch and re-running.
- import-linter: **2 broken contracts before and after** (pre-existing debt);
  no new `telegram` violation. The one telegram edge,
  `app.shared.db.registry -> app.domains.telegram.models`, is phase-1 code.

## Test-isolation notes

> [!warning] `test_taskflow_review_flow.py` calls `publisher.reset_handlers()`
> It clears the global handler registry for the rest of the session, so a test
> asserting "my handler is registered" is order-dependent. `test_telegram_fanout`
> instead saves the registry, resets, asserts `install()` is idempotent, and
> restores — see [[Backend — Test Isolation Rules]].

> [!note] Patch `analyze_response_task.delay` with `raising=False`
> Another module swaps the Celery task for a plain function with no `.delay`,
> which makes a strict `monkeypatch.setattr` explode at *setup*. The submit path
> wraps that enqueue in try/except anyway, so a miss cannot hide a real failure.

## Not done (follow-ups)

- Review-wizard interactive delivery (range-pick via inline buttons) — epic
  **hpj**, explicitly out of scope here.
- No frontend/mobile UI was added; the TELEGRAM toggle is API-only for now.
- Response submission accepts **one** attachment per message (Telegram sends
  album items as separate updates; grouping them would need `media_group_id`
  buffering).

## Related

- [[Telegram Account Linking — Phase 1 Status]]
- [[Alembic single-head rule]]
- [[Backend — Test Isolation Rules]]
