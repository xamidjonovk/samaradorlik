"""Approval-chain service per TASK_FLOW.md §9.

When a task transitions IN_PROGRESS → IN_REVIEW we snapshot a chain of
approvers: walk the task's department up via parent_id, collecting each
department's head_id. The chain is appended with any active Rahbar so the
final decision always lands at top management. The snapshot lives in
task_approvals as PENDING rows numbered by `level` (0 = closest to executor,
N = Rahbar). Repeat rejection→resubmit cycles increment `round` rather than
overwriting history.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.models import AuditLog
from app.domains.departments.models import Department
from app.domains.tasks.models import (
    Task,
    TaskApproval,
    TaskApprovalDecision,
)
from app.domains.users.models import User
from app.shared.core.rbac import Role


async def build_approval_chain(db: AsyncSession, task: Task) -> list[uuid.UUID]:
    """Compute approver user_ids in approval order (low → high).

    Department heads walked via parent_id, deduped, then any active Rahbar
    appended if not already present.
    """
    chain: list[uuid.UUID] = []
    seen: set[uuid.UUID] = set()

    if task.department_id is not None:
        dept_id: uuid.UUID | None = task.department_id
        # Cap walk at 32 to avoid pathological cycles
        for _ in range(32):
            if dept_id is None:
                break
            r = await db.execute(select(Department).where(Department.id == dept_id))
            dept = r.scalar_one_or_none()
            if dept is None:
                break
            if dept.head_id and dept.head_id not in seen:
                # Skip if the head is the task creator (creator can't approve own task)
                if dept.head_id != task.creator_id:
                    chain.append(dept.head_id)
                    seen.add(dept.head_id)
            dept_id = dept.parent_id

    rahbars = await db.execute(
        select(User.id).where(User.role == Role.RAHBAR, User.is_active.is_(True))
    )
    for (uid,) in rahbars.all():
        if uid not in seen and uid != task.creator_id:
            chain.append(uid)
            seen.add(uid)
            break  # first active rahbar is enough — final decision

    return chain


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
    db.add(AuditLog(
        entity_type="task",
        entity_id=str(task.id),
        action="approval_round_started",
        new_data={
            "round": next_round,
            "chain": [str(uid) for uid in chain],
        },
        user_id=None,
    ))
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
