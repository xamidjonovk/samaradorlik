"""Sub-state flag service per TASK_FLOW.md §2.2.

Flags (DELAYED, BLOCKED, ESCALATED) are non-blocking and combine with the
canonical TaskStatus. They are NOT states. A task can hold multiple active
flags simultaneously (e.g. IN_PROGRESS + BLOCKED + ESCALATED).

A flag is "active" when resolved_at IS NULL. Setting an already-active flag
is idempotent — returns the existing row, optionally refreshing reason.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tasks.models import TaskFlag, TaskFlagType


async def set_flag(
    db: AsyncSession,
    *,
    task_id: uuid.UUID,
    flag_type: TaskFlagType,
    set_by: uuid.UUID | None = None,
    reason: str | None = None,
    metadata: dict | None = None,
) -> TaskFlag:
    existing = await _active(db, task_id, flag_type)
    if existing is not None:
        if reason and not existing.reason:
            existing.reason = reason
        if metadata:
            existing.flag_metadata = {**(existing.flag_metadata or {}), **metadata}
        return existing
    flag = TaskFlag(
        task_id=task_id,
        flag_type=flag_type,
        set_by=set_by,
        reason=reason,
        flag_metadata=metadata,
    )
    db.add(flag)
    await db.flush()
    return flag


async def clear_flag(
    db: AsyncSession,
    *,
    task_id: uuid.UUID,
    flag_type: TaskFlagType,
    resolved_by: uuid.UUID | None = None,
) -> bool:
    existing = await _active(db, task_id, flag_type)
    if existing is None:
        return False
    existing.resolved_at = datetime.now(timezone.utc)
    existing.resolved_by = resolved_by
    await db.flush()
    return True


async def has_flag(
    db: AsyncSession, task_id: uuid.UUID, flag_type: TaskFlagType
) -> bool:
    return (await _active(db, task_id, flag_type)) is not None


async def get_active_flags(
    db: AsyncSession, task_id: uuid.UUID
) -> list[TaskFlagType]:
    rows = await db.execute(
        select(TaskFlag.flag_type).where(
            TaskFlag.task_id == task_id, TaskFlag.resolved_at.is_(None)
        )
    )
    return [r for (r,) in rows.all()]


async def _active(
    db: AsyncSession, task_id: uuid.UUID, flag_type: TaskFlagType
) -> TaskFlag | None:
    r = await db.execute(
        select(TaskFlag).where(
            TaskFlag.task_id == task_id,
            TaskFlag.flag_type == flag_type,
            TaskFlag.resolved_at.is_(None),
        )
    )
    return r.scalar_one_or_none()
