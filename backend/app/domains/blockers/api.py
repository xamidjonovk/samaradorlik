from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user
from app.shared.core.rbac import Role
from app.domains.blockers.models import Blocker, BlockerStatus
from app.domains.blockers.schemas import BlockerCreate, BlockerOut
from app.domains.blockers.service import finish_resolve, start_pause, utcnow
from app.shared.kafka.producer import publish_blocker_created, publish_blocker_resolved
from app.domains.audit.models import AuditLog
from app.domains.tasks.models import Task
from app.domains.users.models import User
from app.shared.db.session import get_db

router = APIRouter(prefix="/blockers", tags=["blockers"])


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
    if current_user.role not in (Role.RAHBAR, Role.BOLIM_BOSHLIGHI, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403)

    result = await db.execute(select(Blocker).where(Blocker.id == blocker_id))
    blocker = result.scalar_one_or_none()
    if not blocker or blocker.status == BlockerStatus.RESOLVED:
        raise HTTPException(status_code=404)

    blocker.status = BlockerStatus.RESOLVED
    task = (
        await db.execute(select(Task).where(Task.id == blocker.task_id))
    ).scalar_one_or_none()
    finish_resolve(blocker, task, current_user.id, now=utcnow())

    await db.commit()
    await db.refresh(blocker)

    await publish_blocker_resolved(
        blocker_id=str(blocker.id),
        task_id=str(blocker.task_id),
        resolver_id=str(current_user.id),
    )

    return BlockerOut.model_validate(blocker)
