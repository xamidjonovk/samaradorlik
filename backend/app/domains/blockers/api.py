import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.auth.deps import get_current_user
from app.shared.core.rbac import Role
from app.domains.blockers.models import Blocker, BlockerStatus
from app.domains.blockers.schemas import BlockerCreate, BlockerOut
from app.domains.blockers.service import finish_resolve, start_pause, utcnow
from app.shared.kafka.producer import (
    publish_blocker_created,
    publish_blocker_resolved,
    publish_notification,
)
from app.domains.audit.models import AuditLog
from app.domains.notifications.models import (
    Notification,
    NotificationChannel,
    NotificationSendSource,
    NotificationType,
)
from app.domains.notifications.service import enqueue_push
from app.domains.tasks import flags as flag_svc
from app.domains.tasks.models import Task, TaskFlagType
from app.domains.users.models import User
from app.shared.db.session import get_db

router = APIRouter(prefix="/blockers", tags=["blockers"])


async def _fan_out_blocker_event(
    db: AsyncSession,
    *,
    task: Task,
    notif_type: NotificationType,
    event_type: str,
    title: str,
    body_text: str,
    payload: dict,
    sender_id: UUID,
    extra_recipient_ids: list[UUID] | None = None,
) -> None:
    """TASK_FLOW.md §6: notify creator + chain (assignees) on blocker events."""
    assignees = [a.user_id for a in (task.assignees or [])]
    recipients = {task.creator_id, *assignees}
    if extra_recipient_ids:
        recipients.update(extra_recipient_ids)
    recipients.discard(sender_id)
    for uid in recipients:
        notif_id = uuid.uuid4()
        db.add(
            Notification(
                id=notif_id,
                user_id=uid,
                type=notif_type,
                title=title,
                body=body_text,
                data=payload,
                channel=NotificationChannel.IN_APP,
            )
        )
        await publish_notification(
            user_id=str(uid),
            notif_type=notif_type.value,
            title=title,
            body=body_text,
            data=payload,
            channels=["push", "in_app"],
        )
        enqueue_push(
            user_id=uid,
            event_type=event_type,
            title=title,
            body=body_text,
            data={**payload, "id": str(notif_id)},
            source=NotificationSendSource.SYSTEM,
            sender_id=sender_id,
        )


def _load_task_with_assignees():
    return select(Task).options(selectinload(Task.assignees))


@router.post("", response_model=BlockerOut, status_code=201)
async def create_blocker(
    body: BlockerCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(_load_task_with_assignees().where(Task.id == body.task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    blocker = Blocker(
        task_id=body.task_id,
        reporter_id=current_user.id,
        type=body.type,
        description=body.description,
        status=BlockerStatus.OPEN,
    )
    db.add(blocker)

    if body.pause_deadline:
        start_pause(blocker, task, now=utcnow())
        # TASK_FLOW.md §2.2 + §6: task-level "blocked" rides on the BLOCKED
        # flag, not Task.status. set_flag is idempotent — multiple concurrent
        # blockers all map to the single active flag row.
        await flag_svc.set_flag(
            db,
            task_id=task.id,
            flag_type=TaskFlagType.BLOCKED,
            set_by=current_user.id,
            reason=body.description,
        )

    db.add(AuditLog(
        entity_type="blocker", entity_id=str(blocker.id) if blocker.id else "pending",
        action="created",
        new_data={"type": body.type.value, "task_id": str(body.task_id)},
        user_id=current_user.id, user_email=current_user.email,
    ))

    await db.commit()
    await db.refresh(blocker)

    await publish_blocker_created(
        blocker_id=str(blocker.id),
        task_id=str(body.task_id),
        reporter_id=str(current_user.id),
        dept_id=str(task.department_id) if task.department_id else None,
    )

    # TASK_FLOW.md §6: notify creator + chain on blocker creation.
    await _fan_out_blocker_event(
        db,
        task=task,
        notif_type=NotificationType.BLOCKER_CREATED,
        event_type="blocker.created",
        title=f"Blocker: {task.title}",
        body_text=(body.description or "")[:240],
        payload={
            "task_id": str(task.id),
            "blocker_id": str(blocker.id),
            "type": body.type.value,
        },
        sender_id=current_user.id,
    )
    await db.commit()

    return BlockerOut.model_validate(blocker)


@router.post("/{blocker_id}/resolve", response_model=BlockerOut)
async def resolve_blocker(
    blocker_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in (Role.RAHBAR, Role.BOLIM_BOSHLIGHI, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403)

    result = await db.execute(select(Blocker).where(Blocker.id == blocker_id))
    blocker = result.scalar_one_or_none()
    if not blocker or blocker.status == BlockerStatus.RESOLVED:
        raise HTTPException(status_code=404)

    blocker.status = BlockerStatus.RESOLVED
    task = (
        await db.execute(_load_task_with_assignees().where(Task.id == blocker.task_id))
    ).scalar_one_or_none()
    paused_minutes = finish_resolve(blocker, task, current_user.id, now=utcnow())

    # Clear BLOCKED flag only if no other open blocker still pausing the task.
    if task is not None:
        other_pausing = await db.execute(
            select(Blocker.id)
            .where(
                Blocker.task_id == task.id,
                Blocker.id != blocker.id,
                Blocker.status == BlockerStatus.OPEN,
                Blocker.paused_at.is_not(None),
                Blocker.resolved_at.is_(None),
            )
            .limit(1)
        )
        if other_pausing.scalar_one_or_none() is None:
            await flag_svc.clear_flag(
                db,
                task_id=task.id,
                flag_type=TaskFlagType.BLOCKED,
                resolved_by=current_user.id,
            )

    db.add(AuditLog(
        entity_type="blocker", entity_id=str(blocker.id),
        action="resolved",
        new_data={
            "task_id": str(blocker.task_id),
            "paused_minutes": paused_minutes,
        },
        user_id=current_user.id, user_email=current_user.email,
    ))

    await db.commit()
    await db.refresh(blocker)

    await publish_blocker_resolved(
        blocker_id=str(blocker.id),
        task_id=str(blocker.task_id),
        resolver_id=str(current_user.id),
    )

    if task is not None:
        # TASK_FLOW.md §6: notify executor + chain on blocker resolved.
        await _fan_out_blocker_event(
            db,
            task=task,
            notif_type=NotificationType.BLOCKER_RESOLVED,
            event_type="blocker.resolved",
            title=f"Blocker hal qilindi: {task.title}",
            body_text=(blocker.description or "")[:240],
            payload={
                "task_id": str(task.id),
                "blocker_id": str(blocker.id),
                "paused_minutes": paused_minutes,
            },
            sender_id=current_user.id,
        )
        await db.commit()

    return BlockerOut.model_validate(blocker)
