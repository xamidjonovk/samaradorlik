# -*- coding: utf-8 -*-
"""Single source of truth for "is this task late?".

The DELAYED flag row is written by the periodic Celery job
(`check_overdue_tasks`, every 15 min) because it also fires notifications and
audit entries. But a task is *late* the second its deadline passes, not when
the job next wakes up — and every consumer that asked `has_flag()` inherited
that lag:

  • the list/detail API reported no `delayed` chip, so the task stayed out of
    the "Kechikkan topshiriqlar" filter for up to 15 minutes
  • the forward-transition gate (TASK_FLOW.md §7) let a late task through
    without an overdue reason inside that window
  • auto-review on last-executor completion did the same

So the flag row is the *record*, and this module is the *rule*: a task counts
as delayed when the row exists OR its deadline has already passed. Both give
the same answer once the job catches up, so nothing flip-flops.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tasks import flags as flag_svc
from app.domains.tasks.models import Task, TaskFlagType, TaskStatus

def deadline_passed(task: Task, now: datetime | None = None) -> bool:
    """True when the task missed its deadline — while open OR once finished.

    "Late" has to survive completion: the tasks list groups delayed work into
    Bajarilmagan / Bajarilgan, so a task finished after its deadline must keep
    the chip instead of losing it the moment it is approved. Finishing early
    never counts, and a cancelled or dependency-locked task is not the
    executor's debt.
    """
    if task.deadline is None or task.deadline_paused_at is not None:
        return False
    if task.status in (TaskStatus.CANCELLED, TaskStatus.LOCKED):
        return False

    deadline = (
        task.deadline
        if task.deadline.tzinfo
        else task.deadline.replace(tzinfo=timezone.utc)
    )

    if task.status in (TaskStatus.COMPLETED, TaskStatus.ARCHIVED):
        finished = task.completed_at
        if finished is None:
            return False
        if finished.tzinfo is None:
            finished = finished.replace(tzinfo=timezone.utc)
        return finished > deadline

    return deadline < (now or datetime.now(timezone.utc))


async def is_delayed(db: AsyncSession, task: Task) -> bool:
    """Flag row already written, or the deadline has just passed."""
    if deadline_passed(task):
        return True
    return await flag_svc.has_flag(db, task.id, TaskFlagType.DELAYED)


def with_derived_flag(
    flags: list[TaskFlagType], task: Task
) -> list[TaskFlagType]:
    """Add the DELAYED chip for a task the job has not caught up with yet."""
    if TaskFlagType.DELAYED in flags or not deadline_passed(task):
        return flags
    return [*flags, TaskFlagType.DELAYED]


def flags_for(
    flags_by_task: dict[uuid.UUID, list[TaskFlagType]], task: Task
) -> list[TaskFlagType]:
    """List-endpoint helper: same rule, bulk-loaded flags."""
    return with_derived_flag(list(flags_by_task.get(task.id, [])), task)
