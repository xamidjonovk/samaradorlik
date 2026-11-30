"""Deadline change request workflow (TZ §5).

Ijrochi proposes new deadline → rahbar approves/rejects. Only after approval
does the Task.deadline change."""

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user, require_permission
from app.shared.core.rbac import Permission, Role
from app.domains.deadline_requests.models import (
    DeadlineChangeRequest,
    DeadlineRequestStatus,
)
from app.domains.deadline_requests.schemas import (
    DeadlineRequestCreate,
    DeadlineRequestDecision,
    DeadlineRequestOut,
)
from app.domains.deadline_requests.service import (
    decide,
    ensure_proposer_access,
    load_request_query,
    notify_approvers,
)
from app.domains.audit.models import AuditLog
from app.domains.tasks.models import Task
from app.domains.users.models import User
from app.shared.db.session import get_db

task_router = APIRouter(prefix="/tasks", tags=["deadline-requests"])
router = APIRouter(prefix="/deadline-requests", tags=["deadline-requests"])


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

    await ensure_proposer_access(db, task, current_user)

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
    await notify_approvers(db, task, req, current_user)
    await db.commit()
    await db.refresh(req)
    return DeadlineRequestOut.model_validate(req)


@router.get("", response_model=List[DeadlineRequestOut])
async def list_deadline_requests(
    status_filter: Optional[DeadlineRequestStatus] = Query(None, alias="status"),
    task_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = load_request_query()
    filters = []
    if status_filter is not None:
        filters.append(DeadlineChangeRequest.status == status_filter)
    if task_id is not None:
        filters.append(DeadlineChangeRequest.task_id == task_id)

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
    result = await db.execute(load_request_query().where(DeadlineChangeRequest.id == request_id))
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404)
    return DeadlineRequestOut.model_validate(req)


@router.post("/{request_id}/approve", response_model=DeadlineRequestOut)
async def approve_deadline_request(
    request_id: UUID,
    body: Optional[DeadlineRequestDecision] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_APPROVE_DEADLINE)),
):
    req = await decide(db, request_id, current_user, body or DeadlineRequestDecision(), approve=True)
    return DeadlineRequestOut.model_validate(req)


@router.post("/{request_id}/reject", response_model=DeadlineRequestOut)
async def reject_deadline_request(
    request_id: UUID,
    body: Optional[DeadlineRequestDecision] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_APPROVE_DEADLINE)),
):
    req = await decide(db, request_id, current_user, body or DeadlineRequestDecision(), approve=False)
    return DeadlineRequestOut.model_validate(req)
