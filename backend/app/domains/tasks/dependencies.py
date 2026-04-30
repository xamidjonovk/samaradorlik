"""Dependency enforcement per TASK_FLOW.md §11.

Rules:
* Child task with any non-COMPLETED parent stays in LOCKED.
* When the last parent reaches COMPLETED, child auto-flips LOCKED → ASSIGNED.
* When a parent is CANCELLED, the entire descendant chain is auto-cancelled
  with reason "parent cancelled" and assignees + creators get notified.
* No automatic deadline shifting (spec §11).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.models import AuditLog
from app.domains.notifications.models import (
    Notification,
    NotificationChannel,
    NotificationSendSource,
    NotificationType,
)
from app.domains.notifications.service import enqueue_push
from app.domains.tasks.events import publish_task_cancelled, publish_task_status_changed
from app.domains.tasks.models import Task, TaskAssignee, TaskDependency, TaskStatus
from app.shared.kafka.producer import publish_notification


async def parents_all_completed(db: AsyncSession, task_id: uuid.UUID) -> bool:
    """True iff every depends_on parent is in COMPLETED. True when no deps."""
    rows = await db.execute(
        select(Task.status)
        .join(TaskDependency, TaskDependency.depends_on_id == Task.id)
        .where(TaskDependency.task_id == task_id)
    )
    statuses = [s for (s,) in rows.all()]
    return all(s == TaskStatus.COMPLETED for s in statuses)


async def initial_status_for_new_task(
    db: AsyncSession, depends_on_ids: list[uuid.UUID]
) -> TaskStatus:
    """Return ASSIGNED if all parents COMPLETED (or no deps), else LOCKED."""
    if not depends_on_ids:
        return TaskStatus.ASSIGNED
    rows = await db.execute(
        select(Task.status).where(Task.id.in_(depends_on_ids))
    )
    statuses = [s for (s,) in rows.all()]
    if not statuses:
        return TaskStatus.ASSIGNED
    return (
        TaskStatus.ASSIGNED
        if all(s == TaskStatus.COMPLETED for s in statuses)
        else TaskStatus.LOCKED
    )


async def _notify_unlocked(
    db: AsyncSession,
    task: Task,
    actor_id: uuid.UUID | None,
) -> None:
    recipients: set[uuid.UUID] = {a.user_id for a in task.assignees}
    if actor_id is not None:
        recipients.discard(actor_id)
    if not recipients:
        return
    title = f"Topshiriq ochildi: {task.title}"
    body = "Bog'liq topshiriqlar bajarildi. Endi ish boshlash mumkin."
    payload = {"task_id": str(task.id), "status": TaskStatus.ASSIGNED.value}
    for uid in recipients:
        notif_id = uuid.uuid4()
        db.add(
            Notification(
                id=notif_id,
                user_id=uid,
                type=NotificationType.TASK_STATUS_CHANGED,
                title=title,
                body=body,
                data=payload,
                channel=NotificationChannel.IN_APP,
            )
        )
        await publish_notification(
            user_id=str(uid),
            notif_type=NotificationType.TASK_STATUS_CHANGED.value,
            title=title,
            body=body,
            data=payload,
            channels=["push", "in_app"],
        )
        enqueue_push(
            user_id=uid,
            event_type="task.unlocked",
            title=title,
            body=body,
            data={**payload, "id": str(notif_id)},
            source=NotificationSendSource.SYSTEM,
            sender_id=actor_id,
        )


async def unlock_dependents(
    db: AsyncSession,
    completed_task_id: uuid.UUID,
    *,
    actor_id: uuid.UUID | None = None,
) -> list[uuid.UUID]:
    """Flip LOCKED → ASSIGNED for direct children whose parents are now all COMPLETED.

    Called after a task transitions to COMPLETED. Walks only one hop —
    grand-children are unlocked when their own parents complete.
    """
    # Session is configured autoflush=False — pending parent.status mutation
    # must hit the DB before parents_all_completed re-queries it.
    await db.flush()
    rows = await db.execute(
        select(TaskDependency.task_id).where(
            TaskDependency.depends_on_id == completed_task_id
        )
    )
    child_ids = [tid for (tid,) in rows.all()]
    if not child_ids:
        return []

    unlocked: list[uuid.UUID] = []
    for child_id in child_ids:
        child_row = await db.execute(
            select(Task).where(Task.id == child_id, Task.status == TaskStatus.LOCKED)
        )
        child = child_row.scalar_one_or_none()
        if child is None:
            continue
        if not await parents_all_completed(db, child_id):
            continue

        child.status = TaskStatus.ASSIGNED
        db.add(
            AuditLog(
                entity_type="task",
                entity_id=str(child.id),
                action="dependency_unlocked",
                old_data={"status": TaskStatus.LOCKED.value},
                new_data={
                    "status": TaskStatus.ASSIGNED.value,
                    "trigger": "parent_completed",
                    "parent_id": str(completed_task_id),
                },
                user_id=actor_id,
            )
        )
        # Reload with assignees for notification fan-out.
        from sqlalchemy.orm import selectinload

        loaded = await db.execute(
            select(Task)
            .options(selectinload(Task.assignees))
            .where(Task.id == child.id)
        )
        loaded_child = loaded.scalar_one()
        await _notify_unlocked(db, loaded_child, actor_id)
        await publish_task_status_changed(
            task_id=str(loaded_child.id),
            old_status=TaskStatus.LOCKED.value,
            new_status=TaskStatus.ASSIGNED.value,
            changed_by=str(actor_id) if actor_id else "system",
            dept_id=str(loaded_child.department_id) if loaded_child.department_id else None,
        )
        unlocked.append(loaded_child.id)
    return unlocked


_NON_TERMINAL = {
    TaskStatus.CREATED,
    TaskStatus.LOCKED,
    TaskStatus.ASSIGNED,
    TaskStatus.IN_PROGRESS,
    TaskStatus.IN_REVIEW,
}


async def _notify_cascade_cancel(
    db: AsyncSession,
    task: Task,
    actor_id: uuid.UUID,
    parent_reason: str,
) -> None:
    recipients: set[uuid.UUID] = {a.user_id for a in task.assignees}
    recipients.add(task.creator_id)
    recipients.discard(actor_id)
    if not recipients:
        return
    title = f"Topshiriq bekor qilindi: {task.title}"
    body = f"Asosiy topshiriq bekor qilindi: {parent_reason}"[:240]
    payload = {
        "task_id": str(task.id),
        "reason": "parent cancelled",
        "parent_reason": parent_reason[:240],
    }
    for uid in recipients:
        notif_id = uuid.uuid4()
        db.add(
            Notification(
                id=notif_id,
                user_id=uid,
                type=NotificationType.DEPENDENT_CANCELLED,
                title=title,
                body=body,
                data=payload,
                channel=NotificationChannel.IN_APP,
            )
        )
        await publish_notification(
            user_id=str(uid),
            notif_type=NotificationType.DEPENDENT_CANCELLED.value,
            title=title,
            body=body,
            data=payload,
            channels=["push", "in_app"],
        )
        enqueue_push(
            user_id=uid,
            event_type="task.dependent_cancelled",
            title=title,
            body=body,
            data={**payload, "id": str(notif_id)},
            source=NotificationSendSource.SYSTEM,
            sender_id=actor_id,
        )


async def preview_cascade_cancel(
    db: AsyncSession,
    root_task_id: uuid.UUID,
) -> list[Task]:
    """Return non-terminal descendants that would auto-cancel — TASK_FLOW.md §11.

    Mirrors `cascade_cancel_descendants` traversal but read-only: BFS the
    dependency tree, skip terminal tasks, but still walk past them in case a
    grandchild is live. Used by the cascade-cancel confirmation modal.
    """
    visited: set[uuid.UUID] = {root_task_id}
    frontier: list[uuid.UUID] = [root_task_id]
    affected: list[Task] = []

    while frontier:
        next_frontier: list[uuid.UUID] = []
        rows = await db.execute(
            select(TaskDependency.task_id).where(
                TaskDependency.depends_on_id.in_(frontier)
            )
        )
        child_ids = [cid for (cid,) in rows.all() if cid not in visited]
        if not child_ids:
            frontier = []
            continue
        loaded = await db.execute(
            select(Task).where(Task.id.in_(child_ids))
        )
        children = list(loaded.scalars().all())
        for child in children:
            visited.add(child.id)
            next_frontier.append(child.id)
            if child.status in _NON_TERMINAL:
                affected.append(child)
        frontier = next_frontier
    return affected


async def cascade_cancel_descendants(
    db: AsyncSession,
    root_task_id: uuid.UUID,
    *,
    actor_id: uuid.UUID,
    parent_reason: str,
) -> list[uuid.UUID]:
    """BFS the dependency tree from root and cancel every non-terminal descendant.

    Used when a parent is CANCELLED (TASK_FLOW.md §11). Each cancelled
    descendant gets reason='parent cancelled', an audit row, and a fan-out
    notification to its assignees + creator. Already-terminal descendants
    (COMPLETED / CANCELLED / ARCHIVED) are skipped.
    """
    from sqlalchemy.orm import selectinload

    # Same autoflush=False reason as unlock_dependents: ensure the root
    # task's CANCELLED state is visible before we walk descendants.
    await db.flush()
    cancelled: list[uuid.UUID] = []
    visited: set[uuid.UUID] = {root_task_id}
    frontier: list[uuid.UUID] = [root_task_id]
    now = datetime.now(timezone.utc)

    while frontier:
        next_frontier: list[uuid.UUID] = []
        rows = await db.execute(
            select(TaskDependency.task_id, TaskDependency.depends_on_id).where(
                TaskDependency.depends_on_id.in_(frontier)
            )
        )
        child_ids = [child_id for (child_id, _) in rows.all() if child_id not in visited]
        for child_id in child_ids:
            visited.add(child_id)
            loaded = await db.execute(
                select(Task)
                .options(selectinload(Task.assignees))
                .where(Task.id == child_id)
            )
            child = loaded.scalar_one_or_none()
            if child is None or child.status not in _NON_TERMINAL:
                # Walk past terminal children too — their own descendants may
                # still be live (rare, but possible if a child completed
                # before the parent was cancelled, then someone added a
                # grandchild dep). Cheap to traverse, costs nothing if empty.
                next_frontier.append(child_id)
                continue

            old_status = child.status
            child.status = TaskStatus.CANCELLED
            child.cancelled_at = now
            child.cancelled_by = actor_id
            child.cancellation_reason = "parent cancelled"

            db.add(
                AuditLog(
                    entity_type="task",
                    entity_id=str(child.id),
                    action="cancelled",
                    old_data={"status": old_status.value},
                    new_data={
                        "status": TaskStatus.CANCELLED.value,
                        "reason": "parent cancelled",
                        "parent_id": str(root_task_id),
                        "parent_reason": parent_reason,
                    },
                    user_id=actor_id,
                )
            )
            await _notify_cascade_cancel(db, child, actor_id, parent_reason)
            await publish_task_cancelled(
                task_id=str(child.id),
                cancelled_by=str(actor_id),
                reason="parent cancelled",
                dept_id=str(child.department_id) if child.department_id else None,
                creator_id=str(child.creator_id),
                assignee_ids=[str(a.user_id) for a in child.assignees],
            )
            cancelled.append(child.id)
            next_frontier.append(child_id)
        frontier = next_frontier

    return cancelled
