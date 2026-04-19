from uuid import UUID
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.user import User
from app.models.task import Task, TaskAssignee, TaskStatus, TaskPriority
from app.models.system_config import SystemConfig, Holiday, SYSTEM_CONFIG_SINGLETON_ID
from app.schemas.system_config import SystemConfigOut, HolidayOut
from app.api.v1.deps import get_current_user

router = APIRouter(prefix="/calendar", tags=["calendar"])


_ACTIVE_STATUSES = (
    TaskStatus.ASSIGNED,
    TaskStatus.IN_PROGRESS,
    TaskStatus.BLOCKER,
    TaskStatus.REVIEW,
)


class CalendarConflict(BaseModel):
    task_id: UUID
    title: str
    deadline: datetime
    priority: TaskPriority
    status: TaskStatus
    is_responsible: bool


class CalendarOverlapOut(BaseModel):
    user_id: UUID
    from_: datetime = Field(serialization_alias="from")
    to: datetime
    conflicts: List[CalendarConflict]


@router.get("/overlap", response_model=CalendarOverlapOut, response_model_by_alias=True)
async def calendar_overlap(
    user_id: UUID = Query(...),
    from_: datetime = Query(..., alias="from"),
    to: datetime = Query(...),
    exclude_task_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    _current: User = Depends(get_current_user),
) -> CalendarOverlapOut:
    if to <= from_:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="`to` must be after `from`")

    conditions = [
        TaskAssignee.user_id == user_id,
        Task.status.in_(_ACTIVE_STATUSES),
        Task.deadline.is_not(None),
        Task.deadline >= from_,
        Task.deadline <= to,
    ]
    if exclude_task_id is not None:
        conditions.append(Task.id != exclude_task_id)

    rows = await db.execute(
        select(Task, TaskAssignee.is_responsible)
        .join(TaskAssignee, TaskAssignee.task_id == Task.id)
        .where(and_(*conditions))
        .order_by(Task.deadline.asc())
    )

    conflicts = [
        CalendarConflict(
            task_id=t.id,
            title=t.title,
            deadline=t.deadline,
            priority=t.priority,
            status=t.status,
            is_responsible=bool(is_resp),
        )
        for t, is_resp in rows.all()
    ]

    return CalendarOverlapOut(user_id=user_id, from_=from_, to=to, conflicts=conflicts)


@router.get("/work-config", response_model=SystemConfigOut)
async def get_work_config(
    db: AsyncSession = Depends(get_db),
    _current: User = Depends(get_current_user),
) -> SystemConfigOut:
    result = await db.execute(select(SystemConfig).where(SystemConfig.id == SYSTEM_CONFIG_SINGLETON_ID))
    cfg = result.scalar_one_or_none()
    if cfg is None:
        return SystemConfigOut(
            work_start_hour=9,
            work_end_hour=18,
            work_days=[0, 1, 2, 3, 4],
            timezone="Asia/Tashkent",
            updated_at=None,
        )
    return SystemConfigOut.model_validate(cfg)


@router.get("/holidays", response_model=List[HolidayOut])
async def list_calendar_holidays(
    db: AsyncSession = Depends(get_db),
    _current: User = Depends(get_current_user),
) -> List[HolidayOut]:
    result = await db.execute(select(Holiday).order_by(Holiday.holiday_date))
    return [HolidayOut.model_validate(h) for h in result.scalars().all()]
