"""Read-only cross-aggregate predicates used at request-handler choke points."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def has_pending_or_approved_deadline_request(
    db: AsyncSession, task_id: UUID
) -> bool:
    """True iff at least one DeadlineChangeRequest in PENDING/APPROVED for this
    task. Used by tasks.api to gate forward transitions while a DELAYED flag
    is active (TASK_FLOW.md §7 + §15).
    """
    res = await db.execute(
        text(
            "SELECT 1 FROM deadline_change_requests "
            "WHERE task_id = :task_id "
            "  AND status IN ('PENDING', 'APPROVED') "
            "LIMIT 1"
        ),
        {"task_id": task_id},
    )
    return res.scalar_one_or_none() is not None


async def task_has_valid_paused_blocker(db: AsyncSession, task_id: UUID) -> bool:
    """True iff at least one ACKNOWLEDGED/RESOLVED blocker on this task carries
    paused_minutes > 0. Used by the overdue-penalty handler to skip penalising
    delay that was covered by a legitimate blocker (TASK_FLOW.md §13).
    """
    res = await db.execute(
        text(
            "SELECT 1 FROM blockers "
            "WHERE task_id = :task_id "
            "  AND status IN ('ACKNOWLEDGED', 'RESOLVED') "
            "  AND paused_minutes > 0 "
            "LIMIT 1"
        ),
        {"task_id": task_id},
    )
    return res.scalar_one_or_none() is not None
