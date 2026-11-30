"""Approval-chain service.

projects-rl1p: per the new hierarchical task model, approval is single-level
and creator-only. The task's own creator is the sole approver; their decision
is final for that task. Approval delegation up the org tree happens implicitly
by the parent task being a separate entity with its own creator.

Rounds still increment on rejection→resubmit so historical decisions are
preserved. The active round always has exactly one row (level=0,
approver_id = task.creator_id).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tasks.models import (
    Task,
    TaskApproval,
    TaskApprovalDecision,
)
from app.shared.audit import AuditEvent, publisher as audit_publisher


async def build_approval_chain(db: AsyncSession, task: Task) -> list[uuid.UUID]:
    """Return the approver chain for `task`. New rl1p model: always [creator]."""
    return [task.creator_id]


async def start_approval_round(
    db: AsyncSession, task: Task
) -> list[TaskApproval]:
    """Create PENDING rows for a fresh approval round.

    Round number = max(round) + 1, or 1 on first call. Returns the new rows.
    No-op (returns []) if chain is empty — caller should treat that as
    'no approval required'.
    """
    chain = await build_approval_chain(db, task)
    if not chain:
        return []

    r = await db.execute(
        select(func.max(TaskApproval.round)).where(TaskApproval.task_id == task.id)
    )
    next_round = (r.scalar_one() or 0) + 1

    rows: list[TaskApproval] = []
    for level, approver_id in enumerate(chain):
        row = TaskApproval(
            task_id=task.id,
            approver_id=approver_id,
            level=level,
            round=next_round,
            decision=TaskApprovalDecision.PENDING,
        )
        db.add(row)
        rows.append(row)
    await db.flush()

    # TASK_FLOW.md §9 + §15: every approval-chain action is auditable.
    await audit_publisher.publish(
        db,
        AuditEvent(
            entity_type="task",
            entity_id=str(task.id),
            action="approval_round_started",
            new_data={
                "round": next_round,
                "chain": [str(uid) for uid in chain],
            },
        ),
    )
    return rows


async def get_active_round(
    db: AsyncSession, task_id: uuid.UUID
) -> list[TaskApproval]:
    """All TaskApproval rows for the latest round, ordered by level."""
    r = await db.execute(
        select(func.max(TaskApproval.round)).where(TaskApproval.task_id == task_id)
    )
    cur = r.scalar_one()
    if cur is None:
        return []
    rows = await db.execute(
        select(TaskApproval)
        .where(TaskApproval.task_id == task_id, TaskApproval.round == cur)
        .order_by(TaskApproval.level.asc())
    )
    return list(rows.scalars().all())


async def record_decision(
    db: AsyncSession,
    *,
    task_id: uuid.UUID,
    approver_id: uuid.UUID,
    decision: TaskApprovalDecision,
    reason: str | None = None,
) -> TaskApproval:
    """Record an approve / reject by `approver_id` at their PENDING row.

    Validates: row exists in active round, status PENDING, all lower levels
    are APPROVED (no skipping), decision is APPROVED or REJECTED.
    """
    if decision not in (TaskApprovalDecision.APPROVED, TaskApprovalDecision.REJECTED):
        raise ValueError("decision must be APPROVED or REJECTED")

    rows = await get_active_round(db, task_id)
    if not rows:
        raise LookupError("no active approval round")

    target: TaskApproval | None = None
    for row in rows:
        if row.approver_id == approver_id and row.decision == TaskApprovalDecision.PENDING:
            target = row
            break
    if target is None:
        raise PermissionError("user is not the next pending approver")

    # No skipping — every lower-level row must already be APPROVED
    for row in rows:
        if row.level >= target.level:
            break
        if row.decision != TaskApprovalDecision.APPROVED:
            raise PermissionError("lower-level approvals still pending")

    target.decision = decision
    target.decided_at = datetime.now(timezone.utc)
    target.reason = reason

    if decision == TaskApprovalDecision.REJECTED:
        # Mark all remaining PENDING rows in this round as STALE
        for row in rows:
            if row.id != target.id and row.decision == TaskApprovalDecision.PENDING:
                row.decision = TaskApprovalDecision.STALE
                row.decided_at = datetime.now(timezone.utc)

    await db.flush()
    return target


async def is_chain_fully_approved(
    db: AsyncSession, task_id: uuid.UUID
) -> bool:
    """True iff every row of the latest round is APPROVED. Used by ck0 to
    gate IN_REVIEW → COMPLETED."""
    rows = await get_active_round(db, task_id)
    if not rows:
        return False
    return all(r.decision == TaskApprovalDecision.APPROVED for r in rows)


async def get_next_approver(
    db: AsyncSession, task_id: uuid.UUID
) -> uuid.UUID | None:
    """Return user_id of the next pending approver in the active round, or
    None if no round exists or chain is complete/rejected."""
    rows = await get_active_round(db, task_id)
    for row in rows:
        if row.decision == TaskApprovalDecision.PENDING:
            return row.approver_id
        if row.decision in (TaskApprovalDecision.REJECTED, TaskApprovalDecision.STALE):
            return None
    return None


async def get_next_pending(
    db: AsyncSession, task_id: uuid.UUID
) -> dict | None:
    """Return {level, round, approver_id} for the next pending approver, or None.

    Used by TaskOut decoration so the UI can render the approve CTA without
    a separate /approvals fetch.
    """
    rows = await get_active_round(db, task_id)
    for row in rows:
        if row.decision == TaskApprovalDecision.PENDING:
            return {
                "level": row.level,
                "round": row.round,
                "approver_id": row.approver_id,
            }
        if row.decision in (TaskApprovalDecision.REJECTED, TaskApprovalDecision.STALE):
            return None
    return None
