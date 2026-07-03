"""seed default push notification policy (first-time deployment)

Reconciles NotificationPolicy.android_channel_id with the Android client's
registered channel IDs and forces every TASK-RELATED event to HIGH priority so
task pushes always heads-up.

Two bugs this migration fixes (see docs/FCM Push — Notification Policy.md):

  1. Channel-ID version mismatch. The original seed (a9e4d2c7f8b1) wrote bare
     channel IDs ("tasks", "deadlines", ...) but the client registers versioned
     IDs ("tasks_v1", "deadline_v1", ...). On Android O+ posting to an
     unregistered channel is silently dropped, so NotificationDisplay rejected
     the server channel and fell back to default_v5. We realign to the client's
     `_vN` singular IDs.

  2. Task priority. Task/deadline/blocker/review/response events are the core
     of a hokimiyat task tracker — every one must FCM push at HIGH so it earns a
     heads-up + task.mp3. Digests (kpi.weekly, report.ready) stay low/normal.

Idempotent UPSERT (ON CONFLICT) so it is safe on a fresh deploy (rows absent)
AND on an existing DB already seeded by a9e4d2c7f8b1 (rows present → updated).

Revision ID: f7c3d4e5a9b1
Revises: u3a000grp02
Create Date: 2026-07-03 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "f7c3d4e5a9b1"
down_revision: Union[str, None] = "u3a000grp02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# (event_type, enabled, priority, ttl_seconds, android_channel_id, ios_level)
#
# android_channel_id values MUST match the client channels registered in
# NotificationChannelManager.applyDefault():
#   default_v5, tasks_v1, deadline_v1, blocker_v1, approval_v1, digest_v1
#
# TASK-RELATED (task.*, deadline.*, blocker.*, task.response_created) → HIGH.
_DEFAULT_EVENTS = [
    # --- task lifecycle → tasks_v1, HIGH -----------------------------------
    ("task.assigned",             True, "high", 86400, "tasks_v1",    "time_sensitive"),
    ("task.status_changed",       True, "high", 86400, "tasks_v1",    "time_sensitive"),
    ("task.review",               True, "high", 86400, "tasks_v1",    "time_sensitive"),
    ("task.needs_review",         True, "high", 86400, "tasks_v1",    "time_sensitive"),
    ("task.response_created",     True, "high", 86400, "tasks_v1",    "time_sensitive"),
    ("task.escalated",            True, "high", 86400, "tasks_v1",    "time_sensitive"),
    ("task.reassignment_locked",  True, "high", 86400, "tasks_v1",    "time_sensitive"),
    ("task.unlocked",             True, "high", 86400, "tasks_v1",    "time_sensitive"),
    ("task.dependent_cancelled",  True, "high", 86400, "tasks_v1",    "time_sensitive"),
    ("task.auto_blocker",         True, "high", 86400, "tasks_v1",    "time_sensitive"),
    # --- deadlines → deadline_v1, HIGH -------------------------------------
    ("task.overdue",              True, "high", 86400, "deadline_v1", "time_sensitive"),
    ("task.deadline_48h",         True, "high", 86400, "deadline_v1", "time_sensitive"),
    ("task.deadline_24h",         True, "high", 86400, "deadline_v1", "time_sensitive"),
    ("task.deadline_missed",      True, "high", 86400, "deadline_v1", "time_sensitive"),
    # --- blockers → blocker_v1, HIGH ---------------------------------------
    ("blocker.created",           True, "high", 86400, "blocker_v1",  "time_sensitive"),
    ("blocker.resolved",          True, "high", 86400, "blocker_v1",  "time_sensitive"),
    # --- approvals → approval_v1 (task-adjacent, HIGH) ---------------------
    ("deadline_request.submitted", True, "high", 86400, "approval_v1", "time_sensitive"),
    ("deadline_request.decided",   True, "high", 86400, "approval_v1", "active"),
    # --- digests → digest_v1 (NOT task-related, stay low/normal) -----------
    ("kpi.weekly",                True, "low",    604800, "digest_v1", "passive"),
    ("report.ready",              True, "normal", 86400,  "digest_v1", "active"),
]


def upgrade() -> None:
    # UPSERT: insert on fresh deploy, realign android_channel_id + priority on
    # a DB already carrying the a9e4d2c7f8b1 seed. enabled/ttl/ios also synced.
    for ev, en, pr, ttl, ch, ios in _DEFAULT_EVENTS:
        op.execute(
            sa.text(
                "INSERT INTO notification_policy "
                "(event_type, enabled, priority, ttl_seconds, android_channel_id, "
                " ios_interruption_level, require_biometric_unlock, quiet_hours_respect) "
                "VALUES (:ev, :en, CAST(:pr AS pushpriority), :ttl, :ch, "
                "CAST(:ios AS iosinterruptionlevel), false, true) "
                "ON CONFLICT (event_type) DO UPDATE SET "
                "enabled = EXCLUDED.enabled, "
                "priority = EXCLUDED.priority, "
                "ttl_seconds = EXCLUDED.ttl_seconds, "
                "android_channel_id = EXCLUDED.android_channel_id, "
                "ios_interruption_level = EXCLUDED.ios_interruption_level, "
                "updated_at = now()"
            ).bindparams(ev=ev, en=en, pr=pr, ttl=ttl, ch=ch, ios=ios)
        )


def downgrade() -> None:
    # Restore the a9e4d2c7f8b1 channel IDs / priorities. Rows added by this
    # migration that didn't exist before (task.needs_review, task.escalated,
    # ...) are left in place — harmless, and dropping them risks losing an
    # admin's later edits.
    _PREV = [
        ("task.assigned", "high", "tasks"),
        ("task.status_changed", "normal", "tasks"),
        ("task.review", "high", "tasks"),
        ("task.overdue", "high", "deadlines"),
        ("task.deadline_48h", "normal", "deadlines"),
        ("task.deadline_24h", "high", "deadlines"),
        ("blocker.created", "high", "blockers"),
        ("blocker.resolved", "normal", "blockers"),
        ("deadline_request.submitted", "high", "approvals"),
        ("deadline_request.decided", "normal", "approvals"),
        ("kpi.weekly", "low", "digests"),
        ("report.ready", "normal", "digests"),
    ]
    for ev, pr, ch in _PREV:
        op.execute(
            sa.text(
                "UPDATE notification_policy SET "
                "priority = CAST(:pr AS pushpriority), "
                "android_channel_id = :ch, updated_at = now() "
                "WHERE event_type = :ev"
            ).bindparams(ev=ev, pr=pr, ch=ch)
        )
