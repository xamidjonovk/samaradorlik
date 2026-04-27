from uuid import UUID
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.db.session import get_db
from app.domains.users.models import User
from app.domains.tasks.models import Task, TaskAssignee, TaskStatus, TaskPriority
from app.domains.calendar.models import (
    DepartmentHolidayOverride,
    DeptHolidayOverrideKind,
    Holiday,
    SYSTEM_CONFIG_SINGLETON_ID,
    SystemConfig,
)
from app.domains.calendar.schemas import HolidayOut, SystemConfigOut
from app.domains.auth.deps import get_current_user
from app.domains.calendar.service import (
    DEFAULT_TIMEZONE,
    DEFAULT_WORK_DAYS,
    DEFAULT_WORK_END_HOUR,
    DEFAULT_WORK_START_HOUR,
    _load_dept_chain,
    resolve_work_config,
)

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


def _effective_dept_id(
    requested: Optional[UUID], current_user: User
) -> Optional[UUID]:
    """Explicit query wins; else fall back to caller's dept; else None (global)."""
    if requested is not None:
        return requested
    return current_user.department_id


@router.get("/work-config", response_model=SystemConfigOut)
async def get_work_config(
    department_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SystemConfigOut:
    dept_id = _effective_dept_id(department_id, current_user)
    if dept_id is not None:
        start, end, days, tz = await resolve_work_config(db, dept_id)
        return SystemConfigOut(
            work_start_hour=start,
            work_end_hour=end,
            work_days=list(days),
            timezone=tz,
            updated_at=None,
        )

    result = await db.execute(select(SystemConfig).where(SystemConfig.id == SYSTEM_CONFIG_SINGLETON_ID))
    cfg = result.scalar_one_or_none()
    if cfg is None:
        return SystemConfigOut(
            work_start_hour=DEFAULT_WORK_START_HOUR,
            work_end_hour=DEFAULT_WORK_END_HOUR,
            work_days=list(DEFAULT_WORK_DAYS),
            timezone=DEFAULT_TIMEZONE,
            updated_at=None,
        )
    return SystemConfigOut.model_validate(cfg)


@router.get("/holidays", response_model=List[HolidayOut])
async def list_calendar_holidays(
    department_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[HolidayOut]:
    dept_id = _effective_dept_id(department_id, current_user)

    global_rows = (await db.execute(select(Holiday))).scalars().all()

    if dept_id is None:
        return [
            HolidayOut.model_validate(h)
            for h in sorted(global_rows, key=lambda h: h.holiday_date)
        ]

    chain = await _load_dept_chain(db, dept_id)
    skip_dates: set = set()
    add_overrides: list[DepartmentHolidayOverride] = []
    if chain:
        ids = [d.id for d in chain]
        ov_rows = (await db.execute(
            select(DepartmentHolidayOverride).where(
                DepartmentHolidayOverride.department_id.in_(ids)
            )
        )).scalars().all()
        for ov in ov_rows:
            if ov.kind == DeptHolidayOverrideKind.SKIP:
                skip_dates.add(ov.holiday_date)
            else:
                add_overrides.append(ov)

    effective: list[HolidayOut] = []
    for h in global_rows:
        if not h.is_recurring and h.holiday_date in skip_dates:
            continue
        effective.append(HolidayOut.model_validate(h))
    for ov in add_overrides:
        effective.append(HolidayOut(
            id=ov.id,
            holiday_date=ov.holiday_date,
            name=ov.name or "Custom",
            is_recurring=False,
        ))

    effective.sort(key=lambda h: h.holiday_date)
    return effective
