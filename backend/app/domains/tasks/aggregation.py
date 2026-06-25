"""Multi-executor global-state recompute per TASK_FLOW.md §5.

Per-executor states (TaskAssignee.status) drive a non-blocking BLOCKED
sub-state flag on the parent Task. IN_REVIEW transition gate
(all_executors_done) is enforced in api.update_status, not here.

This service intentionally does NOT auto-mutate Task.status — global
status transitions come from explicit creator / executor actions through
the task status endpoint. The flag is the only side-effect.
"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tasks import flags as flag_svc
from app.domains.tasks.models import TaskAssignee, TaskFlagType, TaskStatus


async def all_executors_done(db: AsyncSession, task_id: uuid.UUID) -> bool:
    rows = await db.execute(
        select(TaskAssignee.status).where(TaskAssignee.task_id == task_id)
    )
    statuses = [s for (s,) in rows.all()]
    if not statuses:
        return False
    return all(s == TaskStatus.COMPLETED for s in statuses)


async def any_executor_blocked(db: AsyncSession, task_id: uuid.UUID) -> bool:
    r = await db.execute(
        select(TaskAssignee.id)
        .where(
            TaskAssignee.task_id == task_id,
            TaskAssignee.status == TaskStatus.BLOCKED,
        )
        .limit(1)
    )
    return r.scalar_one_or_none() is not None


async def recompute_global_state(
    db: AsyncSession,
    task_id: uuid.UUID,
    *,
    actor_id: uuid.UUID | None = None,
) -> None:
    """Sync BLOCKED sub-state flag with current per-executor state."""
    if await any_executor_blocked(db, task_id):
        await flag_svc.set_flag(
            db, task_id=task_id, flag_type=TaskFlagType.BLOCKED, set_by=actor_id
        )
    else:
        await flag_svc.clear_flag(
            db, task_id=task_id, flag_type=TaskFlagType.BLOCKED, resolved_by=actor_id
        )
