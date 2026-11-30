"""Task-flag set/clear via raw SQL.

Mirror of app.domains.tasks.flags but callable from non-tasks domains
without crossing the bounded-context boundary. Storage convention: the
task_flags.flag_type column stores the lowercase enum *value*
(see TaskFlagType — `values_callable` was set on the SAEnum column).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# String constants matching app.domains.tasks.models.TaskFlagType *values*.
# Kept as module-level constants instead of a parallel enum to avoid the
# usual two-source-of-truth drift.
DELAYED: Final = "delayed"
BLOCKED: Final = "blocked"
ESCALATED: Final = "escalated"


async def set_task_flag(
    db: AsyncSession,
    *,
    task_id: UUID,
    flag_type: str,
    set_by: UUID | None = None,
    reason: str | None = None,
) -> None:
    """Idempotent: if an active row of this flag_type already exists for
    task_id we leave it alone (preserves original set_at + set_by). Mirrors
    domains.tasks.flags.set_flag minus the metadata-merge case, which has
    no cross-domain caller today.
    """
    row = await db.execute(
        text(
            "SELECT 1 FROM task_flags "
            "WHERE task_id = :task_id "
            "  AND flag_type = :flag_type "
            "  AND resolved_at IS NULL "
            "LIMIT 1"
        ),
        {"task_id": task_id, "flag_type": flag_type},
    )
    if row.scalar_one_or_none() is not None:
        return

    await db.execute(
        text(
            "INSERT INTO task_flags "
            "(id, task_id, flag_type, set_at, set_by, reason) "
            "VALUES (:id, :task_id, :flag_type, :set_at, :set_by, :reason)"
        ),
        {
            "id": uuid.uuid4(),
            "task_id": task_id,
            "flag_type": flag_type,
            "set_at": datetime.now(timezone.utc),
            "set_by": set_by,
            "reason": reason,
        },
    )


async def clear_task_flag(
    db: AsyncSession,
    *,
    task_id: UUID,
    flag_type: str,
    resolved_by: UUID | None = None,
) -> bool:
    """Returns True if a row was cleared (i.e. an active flag existed)."""
    res = await db.execute(
        text(
            "UPDATE task_flags "
            "SET resolved_at = :now, resolved_by = :resolved_by "
            "WHERE task_id = :task_id "
            "  AND flag_type = :flag_type "
            "  AND resolved_at IS NULL"
        ),
        {
            "task_id": task_id,
            "flag_type": flag_type,
            "now": datetime.now(timezone.utc),
            "resolved_by": resolved_by,
        },
    )
    return (res.rowcount or 0) > 0
