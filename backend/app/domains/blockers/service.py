"""Blocker domain service — pause/resolve mechanics.

Per TASK_FLOW.md §2.2 + §6 the task-level "blocked" condition rides on the
BLOCKED TaskFlag (set by the API caller alongside `start_pause`), NOT on
Task.status — the canonical state machine never enters/exits BLOCKED. This
helper only manages the deadline-pause clock.

Auto blockers (TASK_FLOW.md §6 "Automatic — subtask deadline expired") are
created by the deadline scanner via `auto_block_dependents_for_overdue_parent`
when a parent (depends_on) task passes its deadline before completing.
They reference the source parent via `Blocker.source_task_id`, get
`status=ACKNOWLEDGED` (system-blessed, not pending acknowledgement), and
are auto-resolved by `resolve_dependency_blockers_for` when the parent
completes or its deadline is extended past now.
"""
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.models import AuditLog
from app.domains.blockers.models import Blocker, BlockerStatus, BlockerType
from app.domains.tasks.models import Task, TaskDependency, TaskFlagType, TaskStatus


def start_pause(blocker: Blocker, task: Task, *, now: datetime) -> None:
    """Pause the task's deadline clock at `now`."""
    blocker.paused_at = now
    task.deadline_paused_at = now


def finish_resolve(blocker: Blocker, task: Task | None, resolver_id, *, now: datetime) -> int:
    """Close the blocker, fold paused span into the task, return paused minutes."""
    blocker.resolver_id = resolver_id
    blocker.resolved_at = now
    paused = 0
    if blocker.paused_at:
        paused = int((now - blocker.paused_at).total_seconds() / 60)
        blocker.paused_minutes = paused
        if task is not None:
            task.total_paused_minutes += paused
            task.deadline_paused_at = None
    return paused


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


_NON_TERMINAL_DEPENDENT_STATUSES = (
    TaskStatus.CREATED,
    TaskStatus.LOCKED,
    TaskStatus.ASSIGNED,
    TaskStatus.IN_PROGRESS,
    TaskStatus.IN_REVIEW,
)


async def auto_block_dependents_for_overdue_parent(
    db: AsyncSession,
    parent_task: Task,
    *,
    now: datetime | None = None,
) -> list[Blocker]:
    """Raise DEPENDENCY_OVERDUE blockers on tasks that depend on this parent.

    Idempotent — skips dependents that already carry an open auto-blocker
    sourced from this same parent. Pauses each dependent's deadline (if not
    already paused) and sets the BLOCKED sub-state flag. Per spec §6 the
    blocker is `ACKNOWLEDGED` (system-raised, no human acknowledgement step).
    Returns the newly created Blocker rows so callers can fan out
    notifications / publish events.
    """
    from app.domains.tasks import flags as flag_svc  # local import — avoids circular

    if now is None:
        now = utcnow()

    rows = await db.execute(
        select(TaskDependency.task_id).where(
            TaskDependency.depends_on_id == parent_task.id
        )
    )
    dependent_ids = [tid for (tid,) in rows.all()]
    if not dependent_ids:
        return []

    description = f"Bog'liq topshiriq deadline o'tdi: {parent_task.title}"
    created: list[Blocker] = []

    for dep_id in dependent_ids:
        dep = await db.get(Task, dep_id)
        if dep is None or dep.status not in _NON_TERMINAL_DEPENDENT_STATUSES:
            continue

        existing = await db.execute(
            select(Blocker.id).where(
                Blocker.task_id == dep_id,
                Blocker.source_task_id == parent_task.id,
                Blocker.type == BlockerType.DEPENDENCY_OVERDUE,
                Blocker.resolved_at.is_(None),
            ).limit(1)
        )
        if existing.scalar_one_or_none() is not None:
            continue

        blocker = Blocker(
            task_id=dep_id,
            reporter_id=None,
            type=BlockerType.DEPENDENCY_OVERDUE,
            description=description,
            status=BlockerStatus.ACKNOWLEDGED,
            source_task_id=parent_task.id,
        )
        db.add(blocker)

        # Only pause if not already paused — manual blocker may already hold the lock.
        if dep.deadline_paused_at is None:
            blocker.paused_at = now
            dep.deadline_paused_at = now
        else:
            blocker.paused_at = now  # track when this auto-blocker engaged

        await flag_svc.set_flag(
            db,
            task_id=dep.id,
            flag_type=TaskFlagType.BLOCKED,
            reason=description,
        )
        await db.flush()
        db.add(
            AuditLog(
                entity_type="blocker",
                entity_id=str(blocker.id),
                action="auto_created",
                new_data={
                    "task_id": str(dep_id),
                    "type": BlockerType.DEPENDENCY_OVERDUE.value,
                    "source_task_id": str(parent_task.id),
                    "trigger": "parent_deadline_expired",
                },
                user_id=None,
            )
        )
        created.append(blocker)

    return created


async def resolve_dependency_blockers_for(
    db: AsyncSession,
    parent_task_id: UUID,
    *,
    resolver_id: UUID | None = None,
    now: datetime | None = None,
) -> list[Blocker]:
    """Auto-resolve open DEPENDENCY_OVERDUE blockers sourced from this parent.

    Called when the parent COMPLETED or its deadline was extended. Resumes
    each dependent's deadline (if no other open pausing blocker remains) and
    clears the BLOCKED flag in the same case.
    """
    from app.domains.tasks import flags as flag_svc

    if now is None:
        now = utcnow()

    rows = await db.execute(
        select(Blocker).where(
            Blocker.source_task_id == parent_task_id,
            Blocker.type == BlockerType.DEPENDENCY_OVERDUE,
            Blocker.resolved_at.is_(None),
        )
    )
    blockers = rows.scalars().all()
    if not blockers:
        return []

    resolved: list[Blocker] = []
    for blocker in blockers:
        task = await db.get(Task, blocker.task_id)
        finish_resolve(blocker, task, resolver_id, now=now)
        blocker.status = BlockerStatus.RESOLVED

        if task is not None:
            other_pausing = await db.execute(
                select(Blocker.id).where(
                    Blocker.task_id == task.id,
                    Blocker.id != blocker.id,
                    Blocker.status != BlockerStatus.RESOLVED,
                    Blocker.paused_at.is_not(None),
                    Blocker.resolved_at.is_(None),
                ).limit(1)
            )
            if other_pausing.scalar_one_or_none() is None:
                await flag_svc.clear_flag(
                    db,
                    task_id=task.id,
                    flag_type=TaskFlagType.BLOCKED,
                    resolved_by=resolver_id,
                )
        db.add(
            AuditLog(
                entity_type="blocker",
                entity_id=str(blocker.id),
                action="auto_resolved",
                new_data={
                    "task_id": str(blocker.task_id),
                    "source_task_id": str(parent_task_id),
                    "trigger": "parent_completed_or_extended",
                },
                user_id=resolver_id,
            )
        )
        resolved.append(blocker)

    return resolved
