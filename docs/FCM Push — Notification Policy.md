---
title: FCM Push — Notification Policy
tags: [fcm, push, notifications, mobile, backend, deployment]
date: 2026-07-03
status: active
---

# FCM Push — Notification Policy

End-to-end Firebase Cloud Messaging push flow for the hokimiyat task tracker:
how a push is decided, built, sent, and rendered; the channel routing contract
between backend and the Android client; and the first-time deployment seed.

Related: [[Task Flow — Assignment Rules]], [[Session Auth — Plan]]

---

## 1. How the flow works

Data-only FCM. The server never sets an FCM `notification` block for Android —
it sends `data` only so the client's `onMessageReceived` always fires (even when
swipe-killed), writes the notification to Room, and posts the tray entry itself.
This keeps a single source of truth (no double-display, bell badge stays live).

```mermaid
flowchart TD
    A[Domain event<br/>task assigned / blocker created] --> B[enqueue_push<br/>service.py]
    B --> C[send_push_task<br/>celery/tasks/push.py]
    C --> D[send_to_user<br/>service.py]
    D --> E{load_policy<br/>policy.py}
    E -->|row found| F[NotificationPolicy]
    E -->|unknown event| G[default_policy<br/>deliver-by-default]
    F --> H{enabled? muted?<br/>quiet hours?}
    G --> H
    H -->|skip| X[NotificationSendLog<br/>SKIPPED]
    H -->|deliver| I[_build_message<br/>MulticastMessage]
    I --> J[send_each_for_multicast<br/>firebase-admin]
    J --> K[NotificationSendLog<br/>SENT / PARTIAL / FAILED]
    J --> L[[FCM]]
    L --> M[HokimiyatMessagingService<br/>onMessageReceived]
    M --> N[NotificationDisplay.show<br/>resolveChannelId]
    N --> O[Room cache write + tray post]
```

### Backend (Python / FastAPI)

| Step | File · function | What it does |
|---|---|---|
| Trigger | `backend/app/domains/notifications/service.py` · `enqueue_push()` (L424) | Fire-and-forget hook from notification-creating paths; lazy-imports Celery |
| Async wrap | `backend/app/celery/tasks/push.py` · `send_push_task()` | Runs `send_to_user` in an event loop; autoretries transient 5xx |
| Orchestrate | `service.py` · `send_to_user()` (L231) | Loads policy, applies enabled/mute/quiet-hours, multicasts, writes audit log |
| Decide | `backend/app/domains/notifications/policy.py` · `load_policy()` / `default_policy()` / `collect_quiet_delays()` | Pure decision layer — no FCM calls |
| Build | `service.py` · `_build_message()` (L105) | Builds `MulticastMessage`; sets the `data` keys the client reads |
| Send | `service.py` · `send_each_for_multicast()` (L362) | firebase-admin multicast; revokes dead tokens |
| Audit | `service.py` · `_write_send_log()` (L184) | One `NotificationSendLog` row per call |

### FCM `data` payload keys (`_build_message`, L146-157)

| Key | Source | Always set? |
|---|---|---|
| `event_type` | `policy.event_type` (e.g. `task.assigned`) | ✅ yes (L148) |
| `title` / `body` | call args | ✅ default |
| `android_channel_id` | `policy.android_channel_id` | ⚠️ only if policy has it (L155) |
| `android_sound` | `PUSH_SOUND_FILENAME` stem | ✅ default |
| *custom* | caller `data` dict (task_id, blocker_id…) | passthrough, stringified |

### Client (Android / Kotlin, `platform/`)

| Step | File · function | What it does |
|---|---|---|
| Receive | `platform/core/push/.../service/HokimiyatMessagingService.kt` · `onMessageReceived()` (L36) | Reads `data`, caches to Room, calls display |
| Channels | `platform/core/push/.../channel/NotificationChannelManager.kt` · `applyDefault()` (L34) | Registers 6 channels; deletes legacy ones |
| Route | `platform/core/push/.../notify/NotificationDisplay.kt` · `resolveChannelId()` (L96) | Picks channel from `android_channel_id` → `event_type` → fallback |
| Post | `NotificationDisplay.kt` · `show()` (L36) | Builds `NotificationCompat` tray entry |

---

## 2. Channel routing contract

Six client channels (all in `NotificationChannelManager.applyDefault`):

| Channel ID | Name | Importance | Sound |
|---|---|---|---|
| `default_v5` | General | HIGH | single.mp3 |
| `tasks_v1` | Tasks | HIGH | task.mp3 |
| `deadline_v1` | Deadlines | HIGH | task.mp3 |
| `blocker_v1` | Blockers | HIGH | task.mp3 |
| `approval_v1` | Approvals | HIGH | single.mp3 |
| `digest_v1` | Digests | NORMAL | single.mp3 |

Client resolution precedence (`resolveChannelId`):

1. Server `android_channel_id` — **only if that channel is registered**. On
   Android O+ posting to an unregistered channel is silently dropped, so the
   client verifies existence first.
2. `event_type` → `tasks_v1` (if `task.` / `deadline.` / `blocker.` prefix or
   `new_comment`) else `default_v5`.
3. `default_v5` fallback.

> [!warning] Channel-ID naming is a hard contract
> `policy.android_channel_id` **must exactly equal** a client-registered channel
> ID. The original seed (`a9e4d2c7f8b1`) shipped bare IDs (`tasks`, `deadlines`,
> …) while the client registers versioned singular IDs (`tasks_v1`,
> `deadline_v1`, …). Result: every server channel was rejected and all pushes
> fell back to `default_v5` / single.mp3. Fixed by seed `c3d4e5f6a7b8`.

> [!warning] event_type key mismatch (client-side, still open)
> `_build_message` writes the key **`event_type`**, but `NotificationDisplay`
> reads **`data["type"]`** (L43). Until the client reads `event_type` (fallback
> `type`), the event-based fallback route also mis-fires. Fix belongs in
> `NotificationDisplay.show` on the mobile side.

---

## 3. What to do — first-time deployment

> [!note] Seed migration
> `backend/alembic/versions/f7c3d4e5a9b1_seed_default_push_policy.py`
> Idempotent `ON CONFLICT` UPSERT — safe on a fresh DB and on one already
> carrying the `a9e4d2c7f8b1` seed.

Chain: `u3a000grp02 → f7c3d4e5a9b1` (single head). The seed chains directly off
the true tip — no merge needed (the versions tree already converges via existing
mergepoints).

> [!warning] Seed raw INSERT must list every NOT-NULL column
> `require_biometric_unlock` and `quiet_hours_respect` are NOT NULL with a
> Python-side `default=` only — that default fires on ORM flush, NOT on a raw
> `op.execute(INSERT ...)`, and the columns carry no `server_default`. On a
> fresh DB the INSERT must set them explicitly (`false`, `true`) or it dies with
> a NotNullViolationError. See [[Alembic single-head rule]] for the sibling trap.

```bash
# 1. Apply migrations (creates + seeds notification_policy)
cd backend && alembic upgrade head

# 2. Provide FCM credentials (else sends are no-op, logged as fcm_not_configured)
export FIREBASE_CREDENTIALS_JSON="$(cat serviceAccount.json)"   # JSON or a file path

# 3. Verify seed
psql "$DATABASE_URL" -c \
  "SELECT event_type, priority, android_channel_id FROM notification_policy ORDER BY 1;"
```

> [!warning] `backend/secrets/firebase-adminsdk.json` — keep OUT of git
> The Firebase service-account key lives at `backend/secrets/firebase-adminsdk.json`. `backend/secrets/` is gitignored (`.gitignore:244`), but the file was once force-committed for a deploy (commit `4bad193`) and later untracked with `git rm --cached` (kept on disk). It is **no longer tracked** — future commits will not re-add it. Provide it on each host out-of-band (copy the file, or set `FIREBASE_CREDENTIALS_JSON`); never `git add -f` it back in.
>
> **History note:** the key still exists in git history at `4bad193`. Untracking does not scrub past commits. If the repo is or becomes shared, rotate the Firebase service-account key and scrub history (`git filter-repo` / BFG) — that is out of scope of this note and untracked-only cleanup.

### Default seed — task events all HIGH

Requirement: **every task-related event must FCM push at HIGH priority**. The
seed forces `task.*`, `deadline.*` (task deadlines), `blocker.*`, and approvals
to HIGH; only digests stay low/normal.

| event_type | priority | android_channel_id |
|---|---|---|
| `task.assigned` · `task.status_changed` · `task.review` · `task.needs_review` · `task.response_created` · `task.escalated` · `task.reassignment_locked` · `task.unlocked` · `task.dependent_cancelled` · `task.auto_blocker` | **high** | `tasks_v1` |
| `task.overdue` · `task.deadline_48h` · `task.deadline_24h` · `task.deadline_missed` | **high** | `deadline_v1` |
| `blocker.created` · `blocker.resolved` | **high** | `blocker_v1` |
| `deadline_request.submitted` · `deadline_request.decided` | **high** | `approval_v1` |
| `kpi.weekly` | low | `digest_v1` |
| `report.ready` | normal | `digest_v1` |

---

## 4. How to do — add / tune a policy

There is **no admin CRUD API** for `notification_policy` (see §5). To add or
change a policy you write a migration:

```python
# backend/alembic/versions/<rev>_<slug>.py  — chain off current head
op.execute(sa.text(
    "INSERT INTO notification_policy "
    "(event_type, priority, android_channel_id, ios_interruption_level) "
    "VALUES (:ev, CAST(:pr AS pushpriority), :ch, CAST(:ios AS iosinterruptionlevel)) "
    "ON CONFLICT (event_type) DO UPDATE SET "
    "priority = EXCLUDED.priority, android_channel_id = EXCLUDED.android_channel_id, "
    "updated_at = now()"
).bindparams(ev="task.foo", pr="high", ch="tasks_v1", ios="time_sensitive"))
```

> [!warning] Alembic single-head rule
> Backend requires ONE alembic head. Chain a new migration off the true tip
> (`alembic heads`) or fresh-deploy breaks. See [[Alembic single-head rule]].

Rules of thumb:
- `android_channel_id` MUST be a client-registered ID (§2 table).
- To change a channel's sound/importance the client BUMPS its `_vN` suffix — the
  seed's `android_channel_id` must then be bumped to match (Android caches
  channel config at first create).
- Unknown `event_type` still delivers via `default_policy()` (NORMAL, no channel)
  rather than dropping — but sound/priority won't be tuned.

---

## 5. Why admin cannot create FCM policy (only defaults)

**By design, `NotificationPolicy` has no create/update/delete endpoint.** The
admin router (`backend/app/domains/notifications/api.py`) exposes only:
`GET /admin/log`, `POST /manual-send`, device register/heartbeat/delete, and
per-user preferences — **no `POST/PUT/DELETE /admin/policy`.** Policy rows are
mutated exclusively through alembic migrations.

Reasons:

1. **Channel IDs are a client-compile-time contract, not data.** A valid
   `android_channel_id` must equal a channel the shipped app registered
   (`tasks_v1`, …). An admin typing a free-form channel ID would produce a value
   the client silently drops (unregistered channel → no push). The safe set of
   IDs only changes when a new app version ships — that's a deploy, not an admin
   action.

2. **Sound/importance are frozen client-side.** Android caches a channel's sound
   and importance at first `createNotificationChannel`; changing them needs a
   `_vN` bump in the app. Letting an admin flip priority server-side would
   silently diverge from what the device actually renders.

3. **Correctness > runtime flexibility.** `event_type` values are emitted from
   backend code (`task.assigned`, `blocker.created`, …). A policy for an event
   the code never emits is dead; a typo'd event_type is a silent no-op. Seeding
   in migrations keeps policy in lockstep with the code that emits the events and
   the app that renders them — reviewed, versioned, rolled back as a unit.

4. **What admins CAN tune is delegated to the right layer.** Enable/disable and
   quiet-hours per event are policy fields, but per-**user** control (mute an
   event, set quiet hours) lives in `UserNotificationPrefs` via
   `PATCH /preferences` — the knobs that are genuinely per-user, and safe,
   are exposed; the structural contract is not.

> [!success] Net
> Admins broadcast (`/manual-send`) and monitor (`/admin/log`); users self-tune
> (mute / quiet hours). The event→channel→priority **structure** is code, shipped
> and migrated with the app it must match — never hand-edited at runtime.
