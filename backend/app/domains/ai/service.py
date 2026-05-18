"""AI agent rules — lightweight heuristic analysis.

Implements TASK_FLOW.md §14 rules without ML:
  - High-risk tasks: deadline < 24h AND status not IN_REVIEW/COMPLETED
  - Hidden blockers: active task with no comment/status change in N hours
  - Reassignment suggestions: user overloaded OR has repeated delays
  - Prioritized task list: deadline proximity → escalation level → priority

Thresholds are configurable at module level.  All functions return plain
dicts / dataclasses so the API layer can serialize via Pydantic models.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.blockers.models import Blocker, BlockerStatus
from app.domains.tasks.models import (
    Task,
    TaskAssignee,
    TaskFlag,
    TaskFlagType,
    TaskPriority,
    TaskStatus,
)
from app.domains.users.models import User

# ---------------------------------------------------------------------------
# Configurable thresholds
# ---------------------------------------------------------------------------
HIGH_RISK_DEADLINE_HOURS: int = 24
"""Task is high-risk when deadline is within this many hours."""

HIDDEN_BLOCKER_INACTIVITY_HOURS: int = 48
"""Task with no comment/status change in this window and still active is a
potential hidden blocker."""

REASSIGNMENT_MAX_ACTIVE_TASKS: int = 5
"""Flag an executor for reassignment suggestion when they have ≥ this many
active (non-terminal) tasks at once."""

REASSIGNMENT_DELAY_COUNT: int = 2
"""Flag an executor when they have ≥ this many currently-active DELAYED
flags across their tasks."""

# Terminal statuses — excluded from active counts.
_TERMINAL = {TaskStatus.COMPLETED, TaskStatus.CANCELLED, TaskStatus.ARCHIVED}

# Statuses where a task is "actively being worked" (non-terminal, non-locked).
_ACTIVE = {
    TaskStatus.ASSIGNED,
    TaskStatus.IN_PROGRESS,
    TaskStatus.IN_REVIEW,
    TaskStatus.BLOCKED,
}

# Priority sort key (lower = higher priority in the prioritized list)
_PRIORITY_ORDER: dict[TaskPriority, int] = {
    TaskPriority.HIGH: 0,
    TaskPriority.MEDIUM: 1,
    TaskPriority.LOW: 2,
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# High-risk tasks
# ---------------------------------------------------------------------------

async def get_high_risk_tasks(
    db: AsyncSession,
    *,
    department_id: Optional[UUID] = None,
    user_id: Optional[UUID] = None,
) -> list[Task]:
    """Return tasks whose deadline is within HIGH_RISK_DEADLINE_HOURS and
    whose status is not IN_REVIEW or any terminal status.

    Optionally scoped to a department or a specific assignee.
    """
    cutoff = _utcnow() + timedelta(hours=HIGH_RISK_DEADLINE_HOURS)
    now = _utcnow()

    excluded_statuses = [TaskStatus.IN_REVIEW, *_TERMINAL]

    stmt = (
        select(Task)
        .options(
            selectinload(Task.assignees).selectinload(TaskAssignee.user),
            selectinload(Task.flags),
        )
        .where(
            Task.deadline.isnot(None),
            Task.deadline > now,
            Task.deadline <= cutoff,
            Task.status.notin_(excluded_statuses),
        )
        .order_by(Task.deadline.asc())
    )

    if department_id is not None:
        stmt = stmt.where(Task.department_id == department_id)

    if user_id is not None:
        stmt = stmt.join(TaskAssignee, TaskAssignee.task_id == Task.id).where(
            TaskAssignee.user_id == user_id
        )

    result = await db.execute(stmt)
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# Hidden blockers
# ---------------------------------------------------------------------------

async def get_hidden_blockers(
    db: AsyncSession,
    *,
    department_id: Optional[UUID] = None,
    user_id: Optional[UUID] = None,
) -> list[Task]:
    """Return active tasks that may be silently stuck.

    A task is a candidate hidden blocker when:
      - Status is in _ACTIVE (not created/locked/terminal)
      - No open explicit Blocker record exists (those are already visible)
      - updated_at is older than HIDDEN_BLOCKER_INACTIVITY_HOURS

    The updated_at field reflects the last ORM-level change to the Task row
    (status changes, deadline changes, etc.).  If that hasn't moved in 48h
    the task is effectively invisible.
    """
    inactivity_cutoff = _utcnow() - timedelta(hours=HIDDEN_BLOCKER_INACTIVITY_HOURS)

    # Sub-query: task ids that already have an open blocker (already visible)
    open_blocker_task_ids = (
        select(Blocker.task_id).where(Blocker.status == BlockerStatus.OPEN)
    ).scalar_subquery()

    stmt = (
        select(Task)
        .options(
            selectinload(Task.assignees).selectinload(TaskAssignee.user),
            selectinload(Task.flags),
        )
        .where(
            Task.status.in_(list(_ACTIVE)),
            Task.updated_at < inactivity_cutoff,
            Task.id.notin_(open_blocker_task_ids),
        )
        .order_by(Task.updated_at.asc())
    )

    if department_id is not None:
        stmt = stmt.where(Task.department_id == department_id)

    if user_id is not None:
        stmt = stmt.join(TaskAssignee, TaskAssignee.task_id == Task.id).where(
            TaskAssignee.user_id == user_id
        )

    result = await db.execute(stmt)
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# Reassignment suggestions
# ---------------------------------------------------------------------------

async def get_reassignment_suggestions(
    db: AsyncSession,
    *,
    department_id: Optional[UUID] = None,
) -> list[dict]:
    """Return users who are candidates for workload reassignment.

    A user qualifies when:
      (a) They have ≥ REASSIGNMENT_MAX_ACTIVE_TASKS active (non-terminal) tasks, OR
      (b) They have ≥ REASSIGNMENT_DELAY_COUNT active DELAYED flags on their tasks.

    Returns a list of dicts with user info + reason + relevant task ids.
    """
    # Count active tasks per user
    active_count_q = (
        select(
            TaskAssignee.user_id,
            func.count(TaskAssignee.task_id).label("active_count"),
        )
        .join(Task, Task.id == TaskAssignee.task_id)
        .where(Task.status.in_(list(_ACTIVE)))
        .group_by(TaskAssignee.user_id)
    )
    if department_id is not None:
        active_count_q = active_count_q.join(
            User, User.id == TaskAssignee.user_id
        ).where(User.department_id == department_id)

    active_rows = (await db.execute(active_count_q)).all()
    active_by_user: dict[UUID, int] = {r.user_id: r.active_count for r in active_rows}

    # Count active DELAYED flags per user
    delay_count_q = (
        select(
            TaskAssignee.user_id,
            func.count(func.distinct(TaskFlag.task_id)).label("delay_count"),
        )
        .join(Task, Task.id == TaskAssignee.task_id)
        .join(TaskFlag, TaskFlag.task_id == Task.id)
        .where(
            Task.status.in_(list(_ACTIVE)),
            TaskFlag.flag_type == TaskFlagType.DELAYED,
            TaskFlag.resolved_at.is_(None),
        )
        .group_by(TaskAssignee.user_id)
    )
    if department_id is not None:
        delay_count_q = delay_count_q.join(
            User, User.id == TaskAssignee.user_id
        ).where(User.department_id == department_id)

    delay_rows = (await db.execute(delay_count_q)).all()
    delays_by_user: dict[UUID, int] = {r.user_id: r.delay_count for r in delay_rows}

    # Collect candidate user ids
    candidate_ids: set[UUID] = set()
    for uid, count in active_by_user.items():
        if count >= REASSIGNMENT_MAX_ACTIVE_TASKS:
            candidate_ids.add(uid)
    for uid, count in delays_by_user.items():
        if count >= REASSIGNMENT_DELAY_COUNT:
            candidate_ids.add(uid)

    if not candidate_ids:
        return []

    # Fetch user records for candidates
    user_stmt = select(User).where(User.id.in_(candidate_ids))
    users_result = await db.execute(user_stmt)
    users = {u.id: u for u in users_result.scalars().all()}

    # Fetch their active tasks for context
    tasks_stmt = (
        select(Task, TaskAssignee.user_id)
        .join(TaskAssignee, TaskAssignee.task_id == Task.id)
        .where(
            TaskAssignee.user_id.in_(candidate_ids),
            Task.status.in_(list(_ACTIVE)),
        )
        .options(selectinload(Task.flags))
    )
    tasks_result = await db.execute(tasks_stmt)
    tasks_by_user: dict[UUID, list[Task]] = {}
    for task, uid in tasks_result.all():
        tasks_by_user.setdefault(uid, []).append(task)

    suggestions = []
    for uid in candidate_ids:
        user = users.get(uid)
        if not user:
            continue

        reasons = []
        active_count = active_by_user.get(uid, 0)
        delay_count = delays_by_user.get(uid, 0)

        if active_count >= REASSIGNMENT_MAX_ACTIVE_TASKS:
            reasons.append(
                f"overloaded: {active_count} active tasks "
                f"(threshold {REASSIGNMENT_MAX_ACTIVE_TASKS})"
            )
        if delay_count >= REASSIGNMENT_DELAY_COUNT:
            reasons.append(
                f"repeated delays: {delay_count} delayed tasks "
                f"(threshold {REASSIGNMENT_DELAY_COUNT})"
            )

        user_tasks = tasks_by_user.get(uid, [])
        suggestions.append(
            {
                "user_id": uid,
                "username": user.username,
                "full_name": user.full_name,
                "department_id": user.department_id,
                "active_task_count": active_count,
                "delayed_task_count": delay_count,
                "reasons": reasons,
                "task_ids": [t.id for t in user_tasks],
            }
        )

    return sorted(suggestions, key=lambda s: s["delayed_task_count"] + s["active_task_count"], reverse=True)


# ---------------------------------------------------------------------------
# Prioritized task list
# ---------------------------------------------------------------------------

async def get_prioritized_tasks(
    db: AsyncSession,
    *,
    user_id: Optional[UUID] = None,
    department_id: Optional[UUID] = None,
) -> list[Task]:
    """Return active tasks sorted by:
      1. Deadline proximity (soonest first; tasks without deadline last)
      2. Escalation level (ESCALATED flag active → higher)
      3. Priority (HIGH > MEDIUM > LOW)

    Scoped to a specific user's assigned tasks or an entire department.
    """
    stmt = (
        select(Task)
        .options(
            selectinload(Task.assignees).selectinload(TaskAssignee.user),
            selectinload(Task.flags),
        )
        .where(Task.status.in_(list(_ACTIVE)))
    )

    if user_id is not None:
        stmt = stmt.join(TaskAssignee, TaskAssignee.task_id == Task.id).where(
            TaskAssignee.user_id == user_id
        )

    if department_id is not None:
        stmt = stmt.where(Task.department_id == department_id)

    result = await db.execute(stmt)
    tasks = list(result.scalars().all())

    def _sort_key(t: Task):
        # Escalated flag active?
        has_escalation = any(
            f.flag_type == TaskFlagType.ESCALATED and f.resolved_at is None
            for f in (t.flags or [])
        )
        # Deadline sort: no deadline → far future
        if t.deadline:
            deadline_sort = t.deadline.replace(tzinfo=timezone.utc) if t.deadline.tzinfo is None else t.deadline
        else:
            deadline_sort = datetime.max.replace(tzinfo=timezone.utc)

        return (
            deadline_sort,
            0 if has_escalation else 1,
            _PRIORITY_ORDER.get(t.priority, 99),
        )

    tasks.sort(key=_sort_key)
    return tasks
