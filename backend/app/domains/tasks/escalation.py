"""Escalation service — TASK_FLOW.md §10.

Two responsibilities, kept here so the celery beat task stays a thin shell:

1. `count_active_escalations` — distinct active ESCALATED flags across the
   tasks a user is currently assigned to. Drives the repeat-offender check.
2. `lock_user_assignments` — flips `User.assignment_locked` and stamps
   metadata. Idempotent on already-locked users so the scanner can re-run
   without double-notifying.

Notification fan-out + flag-setting live on the celery task itself; this
module is pure data + state mutation so it's straightforward to unit test
without standing up Kafka / FCM stubs.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tasks.models import (
    TaskAssignee,
    TaskFlag,
    TaskFlagType,
    TaskStatus,
)
from app.domains.users.models import User


_NON_TERMINAL = (
    TaskStatus.CREATED,
    TaskStatus.LOCKED,
    TaskStatus.ASSIGNED,
    TaskStatus.IN_PROGRESS,
    TaskStatus.IN_REVIEW,
)


async def count_active_escalations(db: AsyncSession, user_id: UUID) -> int:
    """Distinct currently-active ESCALATED flags on tasks the user is assigned to.

    Counted distinct on task_id because a task with multiple assignees that
    all share the offense should still count as one strike per task.
    """
    q = (
        select(func.count(func.distinct(TaskFlag.task_id)))
        .select_from(TaskFlag)
        .join(TaskAssignee, TaskAssignee.task_id == TaskFlag.task_id)
        .where(
            TaskAssignee.user_id == user_id,
            TaskFlag.flag_type == TaskFlagType.ESCALATED,
            TaskFlag.resolved_at.is_(None),
        )
    )
    return int(await db.scalar(q) or 0)


async def lock_user_assignments(
    db: AsyncSession,
    user: User,
    *,
    reason: str,
    now: datetime | None = None,
) -> bool:
    """Set assignment_locked=true. Returns True if state changed.

    Idempotent: re-locking an already-locked user is a no-op so a recurring
    scan does not spam the notification fan-out on every tick.
    """
    if user.assignment_locked:
        return False
    user.assignment_locked = True
    user.locked_at = now or datetime.now(timezone.utc)
    user.locked_reason = reason
    await db.flush()
    return True


def unlock_user_assignments(user: User) -> None:
    """Clear assignment_locked. Caller commits + audits."""
    user.assignment_locked = False
    user.locked_at = None
    user.locked_reason = None
