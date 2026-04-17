from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from datetime import datetime, timezone
from typing import Optional

from app.db.session import get_db
from app.models.user import User
from app.models.task import Task, TaskStatus
from app.models.blocker import Blocker, BlockerType, BlockerStatus
from app.models.audit import AuditLog
from app.core.rbac import Role
from app.api.v1.auth import get_current_user
from app.kafka.producer import publish_blocker_created, publish_blocker_resolved

router = APIRouter(prefix="/blockers", tags=["blockers"])


class BlockerCreate(BaseModel):
    task_id: UUID
    type: BlockerType
    description: str
    pause_deadline: bool = True


class BlockerOut(BaseModel):
    id: UUID
    task_id: UUID
    type: BlockerType
    description: str
    status: BlockerStatus
    reporter_id: UUID
    resolver_id: Optional[UUID] = None
    paused_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    paused_minutes: int
    created_at: datetime

    model_config = {"from_attributes": True}


@router.post("", response_model=BlockerOut, status_code=201)
async def create_blocker(
    body: BlockerCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Task).where(Task.id == body.task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    now = datetime.now(timezone.utc)
    blocker = Blocker(
        task_id=body.task_id,
        reporter_id=current_user.id,
        type=body.type,
        description=body.description,
        status=BlockerStatus.OPEN,
        paused_at=now if body.pause_deadline else None,
    )
    db.add(blocker)

    task.status = TaskStatus.BLOCKER
    if body.pause_deadline:
        task.deadline_paused_at = now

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

    return BlockerOut.model_validate(blocker)


@router.post("/{blocker_id}/resolve", response_model=BlockerOut)
async def resolve_blocker(
    blocker_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Only Rahbar / Bolim boshlighi can resolve
    if current_user.role not in (Role.RAHBAR, Role.BOLIM_BOSHLIGHI, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403)

    result = await db.execute(select(Blocker).where(Blocker.id == blocker_id))
    blocker = result.scalar_one_or_none()
    if not blocker or blocker.status == BlockerStatus.RESOLVED:
        raise HTTPException(status_code=404)

    now = datetime.now(timezone.utc)
    blocker.status = BlockerStatus.RESOLVED
    blocker.resolver_id = current_user.id
    blocker.resolved_at = now

    # Calculate paused minutes and add to task total
    if blocker.paused_at:
        paused_mins = int((now - blocker.paused_at).total_seconds() / 60)
        blocker.paused_minutes = paused_mins

        task_result = await db.execute(select(Task).where(Task.id == blocker.task_id))
        task = task_result.scalar_one_or_none()
        if task:
            task.total_paused_minutes += paused_mins
            task.deadline_paused_at = None  # unpause
            task.status = TaskStatus.IN_PROGRESS

    await db.commit()
    await db.refresh(blocker)

    await publish_blocker_resolved(
        blocker_id=str(blocker.id),
        task_id=str(blocker.task_id),
        resolver_id=str(current_user.id),
    )

    return BlockerOut.model_validate(blocker)
