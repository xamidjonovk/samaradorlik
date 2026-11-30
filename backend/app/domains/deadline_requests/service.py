"""Deadline-change-request domain service — approver lookup, notifications, decision flow."""
from datetime import datetime, timezone
from typing import List
import uuid
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.shared.core.rbac import Permission, Role
from app.domains.deadline_requests.models import (
    DeadlineChangeRequest,
    DeadlineRequestStatus,
)
from app.domains.deadline_requests.schemas import DeadlineRequestDecision
from app.shared.kafka.producer import publish_notification
from app.domains.audit.models import AuditLog
from app.domains.notifications.models import (
    Notification,
    NotificationChannel,
    NotificationType,
)
from app.domains.tasks.models import Task, TaskAssignee
from app.domains.users.models import User
from app.domains.notifications.service import enqueue_push


def load_request_query():
    return select(DeadlineChangeRequest).options(
        selectinload(DeadlineChangeRequest.task)
    )


async def approver_users(db: AsyncSession, task: Task) -> List[User]:
    """Resolve users that can decide on a request: dept head of task.department_id + all rahbar/super_admin."""
    approver_roles = (Role.RAHBAR, Role.SUPER_ADMIN, Role.BOLIM_BOSHLIGHI)
    result = await db.execute(
        select(User).where(User.role.in_(approver_roles), User.is_active.is_(True))
    )
    candidates = result.scalars().all()
    if task.department_id is None:
        return [u for u in candidates if u.role in (Role.RAHBAR, Role.SUPER_ADMIN)]
    return [
        u
        for u in candidates
        if u.role in (Role.RAHBAR, Role.SUPER_ADMIN) or u.department_id == task.department_id
    ]


async def notification_recipients(db: AsyncSession, task: Task) -> List[User]:
    """Deadline so'rovi haqida XABAR kimga ketishi.

    `approver_users` dan ATAYLAB alohida: u kim qaror qabul QILA OLISHINI
    belgilaydi (ruxsat), bu esa kimga xabar borishini belgilaydi. Ruxsat
    doirasi o'zgartirilmadi — ilgari qaror qila oladigan har bir rahbar
    xabar ham olardi, ya'ni o'zi ko'rmagan bo'lim topshiriqlari haqida ham.

    Xabar aloqadorlarga ketadi: topshiriqni bergan odam va topshiriq
    bo'limining boshlig'i. Ikkalasi ham chiqmasa (bo'limi yo'q, yaratuvchisi
    o'chirilgan) — eski keng ro'yxatga qaytiladi, aks holda so'rov hech kimga
    yetmay muzlab qolardi.
    """
    wanted: set[uuid.UUID] = set()
    if task.creator_id is not None:
        wanted.add(task.creator_id)

    if task.department_id is not None:
        heads = await db.execute(
            select(User).where(
                User.role == Role.BOLIM_BOSHLIGHI,
                User.department_id == task.department_id,
                User.is_active.is_(True),
            )
        )
        for head in heads.scalars().all():
            wanted.add(head.id)

    if not wanted:
        return await approver_users(db, task)

    rows = await db.execute(
        select(User).where(User.id.in_(wanted), User.is_active.is_(True))
    )
    found = list(rows.scalars().all())
    return found or await approver_users(db, task)


async def notify_approvers(
    db: AsyncSession, task: Task, req: DeadlineChangeRequest, proposer: User
) -> None:
    approvers = await notification_recipients(db, task)
    title = "Yangi deadline so'rovi"
    body = f"{proposer.full_name} '{task.title}' uchun yangi deadline taklif qildi."
    data = {
        "task_id": str(task.id),
        "request_id": str(req.id),
        "new_deadline": req.new_deadline.isoformat(),
    }
    for user in approvers:
        notif_id = uuid.uuid4()
        db.add(
            Notification(
                id=notif_id,
                user_id=user.id,
                type=NotificationType.DEADLINE_REQUEST_CREATED,
                title=title,
                body=body,
                data=data,
                channel=NotificationChannel.IN_APP,
            )
        )
        await publish_notification(
            user_id=str(user.id),
            notif_type=NotificationType.DEADLINE_REQUEST_CREATED.value,
            title=title,
            body=body,
            data=data,
            channels=["push", "email"],
        )
        enqueue_push(
            user_id=user.id,
            event_type="deadline_request.submitted",
            title=title,
            body=body,
            data={**data, "id": str(notif_id)},
        )


async def notify_proposer(
    db: AsyncSession,
    req: DeadlineChangeRequest,
    task: Task,
    notif_type: NotificationType,
    title: str,
    body: str,
) -> None:
    data = {
        "task_id": str(task.id),
        "request_id": str(req.id),
        "new_deadline": req.new_deadline.isoformat(),
        "status": req.status.value,
    }
    notif_id = uuid.uuid4()
    db.add(
        Notification(
            id=notif_id,
            user_id=req.proposer_id,
            type=notif_type,
            title=title,
            body=body,
            data=data,
            channel=NotificationChannel.IN_APP,
        )
    )
    await publish_notification(
        user_id=str(req.proposer_id),
        notif_type=notif_type.value,
        title=title,
        body=body,
        data=data,
        channels=["push", "email"],
    )
    enqueue_push(
        user_id=req.proposer_id,
        event_type="deadline_request.decided",
        title=title,
        body=body,
        data={**data, "id": str(notif_id)},
    )


async def ensure_proposer_access(db: AsyncSession, task: Task, user: User) -> None:
    if user.role in (Role.RAHBAR, Role.SUPER_ADMIN):
        return
    if user.role == Role.BOLIM_BOSHLIGHI and task.department_id == user.department_id:
        return
    result = await db.execute(
        select(TaskAssignee).where(
            TaskAssignee.task_id == task.id, TaskAssignee.user_id == user.id
        )
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=403, detail="Only assignees can propose a new deadline")


async def decide(
    db: AsyncSession,
    request_id: UUID,
    current_user: User,
    body: DeadlineRequestDecision,
    *,
    approve: bool,
) -> DeadlineChangeRequest:
    # Permission check moved to API layer (projects-eoyu).
    result = await db.execute(load_request_query().where(DeadlineChangeRequest.id == request_id))
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if req.status != DeadlineRequestStatus.PENDING:
        raise HTTPException(status_code=400, detail=f"Request already {req.status.value}")

    task = req.task
    if current_user.role == Role.BOLIM_BOSHLIGHI and task.department_id != current_user.department_id:
        raise HTTPException(status_code=403, detail="Cannot decide outside your department")

    req.approver_id = current_user.id
    req.decision_reason = body.decision_reason
    req.decided_at = datetime.now(timezone.utc)
    req.status = DeadlineRequestStatus.APPROVED if approve else DeadlineRequestStatus.REJECTED

    if approve:
        task.deadline = req.new_deadline
        task.deadline_approved = True
        task.proposed_deadline = None
        # TASK_FLOW.md §6: parent's deadline extended → dependents that were
        # auto-blocked because of the prior slip should auto-resolve.
        if req.new_deadline > datetime.now(timezone.utc):
            from app.shared import task_flow
            await task_flow.resolve_dependency_blockers_for(
                db, task.id, resolver_id=current_user.id
            )
    else:
        task.deadline_approved = False
        task.proposed_deadline = None

    db.add(
        AuditLog(
            entity_type="deadline_request",
            entity_id=str(req.id),
            action="approved" if approve else "rejected",
            old_data={"status": DeadlineRequestStatus.PENDING.value},
            new_data={
                "status": req.status.value,
                "decision_reason": body.decision_reason,
                "new_deadline": req.new_deadline.isoformat(),
            },
            user_id=current_user.id,
            user_email=current_user.email,
        )
    )

    if approve:
        title = "Deadline so'rovi tasdiqlandi"
        body_text = f"'{task.title}' uchun yangi deadline tasdiqlandi."
        notif_type = NotificationType.DEADLINE_REQUEST_APPROVED
    else:
        title = "Deadline so'rovi rad etildi"
        body_text = f"'{task.title}' uchun taklif qilingan deadline rad etildi."
        notif_type = NotificationType.DEADLINE_REQUEST_REJECTED

    await db.flush()
    await notify_proposer(db, req, task, notif_type, title, body_text)
    await db.commit()
    await db.refresh(req)
    return req
