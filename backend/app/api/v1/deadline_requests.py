"""Deadline change request workflow (TZ §5).

Ijrochi proposes new deadline → rahbar approves/rejects. Only after approval
does the Task.deadline change."""

from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.deps import get_current_user
from app.core.rbac import Permission, Role, has_permission
from app.db.session import get_db
from app.kafka.producer import publish_notification
from app.models.audit import AuditLog
from app.models.deadline_request import DeadlineChangeRequest, DeadlineRequestStatus
from app.models.notification import Notification, NotificationChannel, NotificationType
from app.models.task import Task, TaskAssignee
from app.models.user import User
from app.services.push import enqueue_push
from app.schemas.deadline_request import (
    DeadlineRequestCreate,
    DeadlineRequestDecision,
    DeadlineRequestOut,
)

task_router = APIRouter(prefix="/tasks", tags=["deadline-requests"])
router = APIRouter(prefix="/deadline-requests", tags=["deadline-requests"])


async def _approver_users(db: AsyncSession, task: Task) -> List[User]:
    """Resolve which users can approve: dept head of task.department_id + all rahbar/super_admin."""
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


async def _notify_approvers(
    db: AsyncSession, task: Task, req: DeadlineChangeRequest, proposer: User
) -> None:
    approvers = await _approver_users(db, task)
    title = "Yangi deadline so'rovi"
    body = f"{proposer.full_name} '{task.title}' uchun yangi deadline taklif qildi."
    data = {
        "task_id": str(task.id),
        "request_id": str(req.id),
        "new_deadline": req.new_deadline.isoformat(),
    }
    for user in approvers:
        db.add(
            Notification(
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
            data=data,
        )


async def _notify_proposer(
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
    db.add(
        Notification(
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
        data=data,
    )


async def _ensure_proposer_access(db: AsyncSession, task: Task, user: User) -> None:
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


@task_router.post(
    "/{task_id}/deadline-request",
    response_model=DeadlineRequestOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_deadline_request(
    task_id: UUID,
    body: DeadlineRequestCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    await _ensure_proposer_access(db, task, current_user)

    # Only one pending request per task at a time
    pending_q = await db.execute(
        select(DeadlineChangeRequest).where(
            DeadlineChangeRequest.task_id == task_id,
            DeadlineChangeRequest.status == DeadlineRequestStatus.PENDING,
        )
    )
    if pending_q.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="A pending deadline request already exists")

    req = DeadlineChangeRequest(
        task_id=task.id,
        proposer_id=current_user.id,
        old_deadline=task.deadline,
        new_deadline=body.new_deadline,
        reason=body.reason,
        status=DeadlineRequestStatus.PENDING,
    )
    db.add(req)

    # Keep legacy fields in sync so the existing drawer UI still surfaces the proposal
    task.proposed_deadline = body.new_deadline
    task.deadline_approved = False

    db.add(
        AuditLog(
            entity_type="deadline_request",
            entity_id=str(req.id),
            action="created",
            new_data={
                "task_id": str(task.id),
                "new_deadline": body.new_deadline.isoformat(),
                "reason": body.reason,
            },
            user_id=current_user.id,
            user_email=current_user.email,
        )
    )

    await db.flush()
    await _notify_approvers(db, task, req, current_user)
    await db.commit()
    await db.refresh(req)
    return DeadlineRequestOut.model_validate(req)


def _load_request():
    return select(DeadlineChangeRequest).options(
        selectinload(DeadlineChangeRequest.task)
    )


@router.get("", response_model=List[DeadlineRequestOut])
async def list_deadline_requests(
    status_filter: Optional[DeadlineRequestStatus] = Query(None, alias="status"),
    task_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = _load_request()
    filters = []
    if status_filter is not None:
        filters.append(DeadlineChangeRequest.status == status_filter)
    if task_id is not None:
        filters.append(DeadlineChangeRequest.task_id == task_id)

    # Xodim sees only their own; dept head sees dept tasks; rahbar/super sees all
    if current_user.role == Role.XODIM:
        filters.append(DeadlineChangeRequest.proposer_id == current_user.id)
    elif current_user.role == Role.BOLIM_BOSHLIGHI:
        dept_tasks = select(Task.id).where(Task.department_id == current_user.department_id)
        filters.append(DeadlineChangeRequest.task_id.in_(dept_tasks))

    if filters:
        q = q.where(*filters)
    q = q.order_by(DeadlineChangeRequest.created_at.desc())
    result = await db.execute(q)
    return [DeadlineRequestOut.model_validate(r) for r in result.scalars().all()]


@router.get("/{request_id}", response_model=DeadlineRequestOut)
async def get_deadline_request(
    request_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(_load_request().where(DeadlineChangeRequest.id == request_id))
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404)
    return DeadlineRequestOut.model_validate(req)


async def _decide(
    db: AsyncSession,
    request_id: UUID,
    current_user: User,
    body: DeadlineRequestDecision,
    *,
    approve: bool,
) -> DeadlineChangeRequest:
    if not has_permission(current_user.role, Permission.TASK_APPROVE_DEADLINE):
        raise HTTPException(status_code=403, detail="Permission denied")

    result = await db.execute(_load_request().where(DeadlineChangeRequest.id == request_id))
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if req.status != DeadlineRequestStatus.PENDING:
        raise HTTPException(status_code=400, detail=f"Request already {req.status.value}")

    task = req.task
    # Dept head can only approve tasks in their department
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
    await _notify_proposer(db, req, task, notif_type, title, body_text)
    await db.commit()
    await db.refresh(req)
    return req


@router.post("/{request_id}/approve", response_model=DeadlineRequestOut)
async def approve_deadline_request(
    request_id: UUID,
    body: Optional[DeadlineRequestDecision] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    req = await _decide(db, request_id, current_user, body or DeadlineRequestDecision(), approve=True)
    return DeadlineRequestOut.model_validate(req)


@router.post("/{request_id}/reject", response_model=DeadlineRequestOut)
async def reject_deadline_request(
    request_id: UUID,
    body: Optional[DeadlineRequestDecision] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    req = await _decide(db, request_id, current_user, body or DeadlineRequestDecision(), approve=False)
    return DeadlineRequestOut.model_validate(req)
