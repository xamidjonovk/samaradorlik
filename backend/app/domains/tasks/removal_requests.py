"""Executor removal request service per TASK_FLOW.md §8.

An executor cannot reject a task directly. Instead they file a removal
request with a reason; the creator approves or rejects. On approve the
TaskAssignee row is dropped, the BLOCKED sub-state flag is recomputed,
and notifications fan out to creator + remaining assignees. Reject keeps
the assignment intact. At most one PENDING request per (task, executor)
at a time.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.tasks import aggregation as aggregation_svc
from app.domains.tasks.models import (
    ExecutorRemovalRequest,
    ExecutorRemovalRequestStatus,
    Task,
    TaskAssignee,
    TaskStatus,
)


# Terminal task states where new requests are not meaningful.
_TERMINAL_STATES = (TaskStatus.COMPLETED, TaskStatus.CANCELLED, TaskStatus.ARCHIVED)


async def get_active_request(
    db: AsyncSession, task_id: uuid.UUID, executor_id: uuid.UUID
) -> ExecutorRemovalRequest | None:
    r = await db.execute(
        select(ExecutorRemovalRequest)
        .where(
            ExecutorRemovalRequest.task_id == task_id,
            ExecutorRemovalRequest.executor_id == executor_id,
            ExecutorRemovalRequest.status == ExecutorRemovalRequestStatus.PENDING,
        )
        .limit(1)
    )
    return r.scalar_one_or_none()


async def create_request(
    db: AsyncSession,
    *,
    task: Task,
    executor_id: uuid.UUID,
    reason: str,
) -> ExecutorRemovalRequest:
    """Executor opens a removal request. Validates active assignment + no duplicate PENDING."""
    if task.status in _TERMINAL_STATES:
        raise ValueError(f"Task is {task.status.value} — cannot request removal")

    assignee = next((a for a in task.assignees if a.user_id == executor_id), None)
    if assignee is None:
        raise PermissionError("Caller is not an assignee on this task")

    if await get_active_request(db, task.id, executor_id) is not None:
        raise ValueError("A pending removal request already exists")

    row = ExecutorRemovalRequest(
        task_id=task.id,
        executor_id=executor_id,
        reason=reason,
        status=ExecutorRemovalRequestStatus.PENDING,
    )
    db.add(row)
    await db.flush()
    return row


async def _decide(
    db: AsyncSession,
    *,
    request: ExecutorRemovalRequest,
    decider_id: uuid.UUID,
    decision: ExecutorRemovalRequestStatus,
    decision_reason: str | None,
) -> None:
    request.status = decision
    request.decided_by = decider_id
    request.decided_at = datetime.now(timezone.utc)
    request.decision_reason = decision_reason
    await db.flush()


async def approve(
    db: AsyncSession,
    *,
    request: ExecutorRemovalRequest,
    decider_id: uuid.UUID,
    decision_reason: str | None,
) -> TaskAssignee | None:
    """Approve the request: delete TaskAssignee row, recompute global state.

    Returns the deleted assignee row (detached) so the caller can build
    audit / notification payloads. None if assignee was already gone.
    Promotes the first remaining assignee to responsible if the removed
    executor held that flag.
    """
    if request.status != ExecutorRemovalRequestStatus.PENDING:
        raise ValueError(f"Request is {request.status.value} — cannot approve")

    r = await db.execute(
        select(TaskAssignee).where(
            TaskAssignee.task_id == request.task_id,
            TaskAssignee.user_id == request.executor_id,
        )
    )
    assignee = r.scalar_one_or_none()

    was_responsible = bool(assignee and assignee.is_responsible)
    if assignee is not None:
        await db.delete(assignee)
        await db.flush()

    if was_responsible:
        # Promote the earliest remaining assignee so the task always has
        # a single responsible — matches /assignees endpoint invariants.
        rows = await db.execute(
            select(TaskAssignee)
            .where(TaskAssignee.task_id == request.task_id)
            .order_by(TaskAssignee.assigned_at.asc())
        )
        remaining = list(rows.scalars().all())
        if remaining:
            remaining[0].is_responsible = True
            await db.flush()

    await _decide(
        db,
        request=request,
        decider_id=decider_id,
        decision=ExecutorRemovalRequestStatus.APPROVED,
        decision_reason=decision_reason,
    )

    await aggregation_svc.recompute_global_state(
        db, request.task_id, actor_id=decider_id
    )
    return assignee


async def reject(
    db: AsyncSession,
    *,
    request: ExecutorRemovalRequest,
    decider_id: uuid.UUID,
    decision_reason: str,
) -> None:
    if request.status != ExecutorRemovalRequestStatus.PENDING:
        raise ValueError(f"Request is {request.status.value} — cannot reject")
    await _decide(
        db,
        request=request,
        decider_id=decider_id,
        decision=ExecutorRemovalRequestStatus.REJECTED,
        decision_reason=decision_reason,
    )


async def cancel(
    db: AsyncSession,
    *,
    request: ExecutorRemovalRequest,
    actor_id: uuid.UUID,
) -> None:
    """Executor withdraws their own pending request."""
    if request.executor_id != actor_id:
        raise PermissionError("Only the requesting executor can cancel")
    if request.status != ExecutorRemovalRequestStatus.PENDING:
        raise ValueError(f"Request is {request.status.value} — cannot cancel")
    await _decide(
        db,
        request=request,
        decider_id=actor_id,
        decision=ExecutorRemovalRequestStatus.CANCELLED,
        decision_reason=None,
    )
