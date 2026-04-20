from datetime import date as date_type
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.api.v1.auth import get_current_user
from app.core.rbac import Permission, has_permission
from app.models.department import Department
from app.models.department_calendar import (
    DepartmentHolidayOverride,
    DepartmentWorkConfig,
    DeptHolidayOverrideKind,
)
from app.models.user import User
from app.models.system_config import SystemConfig, Holiday, SYSTEM_CONFIG_SINGLETON_ID
from app.schemas.department_calendar import (
    DepartmentHolidayOverrideCreate,
    DepartmentHolidayOverrideOut,
    DepartmentWorkConfigOut,
    DepartmentWorkConfigUpdate,
)
from app.schemas.system_config import (
    SystemConfigOut,
    SystemConfigUpdate,
    HolidayCreate,
    HolidayOut,
)

router = APIRouter(prefix="/admin", tags=["admin"])


def _require_settings(user: User):
    if not has_permission(user.role, Permission.ADMIN_SETTINGS):
        raise HTTPException(status_code=403, detail="Permission denied")


async def _get_or_create_config(db: AsyncSession) -> SystemConfig:
    result = await db.execute(select(SystemConfig).where(SystemConfig.id == SYSTEM_CONFIG_SINGLETON_ID))
    cfg = result.scalar_one_or_none()
    if cfg is None:
        cfg = SystemConfig(id=SYSTEM_CONFIG_SINGLETON_ID)
        db.add(cfg)
        await db.flush()
    return cfg


@router.get("/system-config", response_model=SystemConfigOut)
async def get_system_config(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_settings(current_user)
    cfg = await _get_or_create_config(db)
    await db.commit()
    return SystemConfigOut.model_validate(cfg)


@router.put("/system-config", response_model=SystemConfigOut)
async def update_system_config(
    body: SystemConfigUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_settings(current_user)
    if body.work_end_hour <= body.work_start_hour:
        raise HTTPException(status_code=400, detail="work_end_hour must be > work_start_hour")

    cfg = await _get_or_create_config(db)
    cfg.work_start_hour = body.work_start_hour
    cfg.work_end_hour = body.work_end_hour
    cfg.work_days = body.work_days
    cfg.timezone = body.timezone
    await db.commit()
    await db.refresh(cfg)
    return SystemConfigOut.model_validate(cfg)


@router.get("/holidays", response_model=List[HolidayOut])
async def list_holidays(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_settings(current_user)
    result = await db.execute(select(Holiday).order_by(Holiday.holiday_date))
    return [HolidayOut.model_validate(h) for h in result.scalars().all()]


@router.post("/holidays", response_model=HolidayOut, status_code=status.HTTP_201_CREATED)
async def create_holiday(
    body: HolidayCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_settings(current_user)
    existing = await db.execute(select(Holiday).where(Holiday.holiday_date == body.holiday_date))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Holiday for this date already exists")
    h = Holiday(holiday_date=body.holiday_date, name=body.name, is_recurring=body.is_recurring)
    db.add(h)
    await db.commit()
    await db.refresh(h)
    return HolidayOut.model_validate(h)


@router.delete("/holidays/{holiday_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_holiday(
    holiday_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_settings(current_user)
    result = await db.execute(select(Holiday).where(Holiday.id == holiday_id))
    h = result.scalar_one_or_none()
    if not h:
        raise HTTPException(status_code=404)
    await db.delete(h)
    await db.commit()


# ---------------- Per-department calendar overrides ----------------


async def _require_dept(db: AsyncSession, department_id: UUID) -> Department:
    res = await db.execute(select(Department).where(Department.id == department_id))
    dept = res.scalar_one_or_none()
    if dept is None:
        raise HTTPException(status_code=404, detail="Department not found")
    return dept


@router.get(
    "/departments/{department_id}/work-config",
    response_model=DepartmentWorkConfigOut,
)
async def get_department_work_config(
    department_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_settings(current_user)
    await _require_dept(db, department_id)
    res = await db.execute(
        select(DepartmentWorkConfig).where(
            DepartmentWorkConfig.department_id == department_id
        )
    )
    ov = res.scalar_one_or_none()
    if ov is None:
        return DepartmentWorkConfigOut(
            department_id=department_id,
            work_start_hour=None,
            work_end_hour=None,
            work_days=None,
            timezone=None,
            updated_at=None,
        )
    return DepartmentWorkConfigOut.model_validate(ov)


@router.put(
    "/departments/{department_id}/work-config",
    response_model=DepartmentWorkConfigOut,
)
async def upsert_department_work_config(
    department_id: UUID,
    body: DepartmentWorkConfigUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_settings(current_user)
    await _require_dept(db, department_id)

    if (
        body.work_start_hour is not None
        and body.work_end_hour is not None
        and body.work_end_hour <= body.work_start_hour
    ):
        raise HTTPException(
            status_code=400, detail="work_end_hour must be > work_start_hour"
        )

    res = await db.execute(
        select(DepartmentWorkConfig).where(
            DepartmentWorkConfig.department_id == department_id
        )
    )
    ov = res.scalar_one_or_none()
    if ov is None:
        ov = DepartmentWorkConfig(department_id=department_id)
        db.add(ov)

    ov.work_start_hour = body.work_start_hour
    ov.work_end_hour = body.work_end_hour
    ov.work_days = body.work_days
    ov.timezone = body.timezone

    await db.commit()
    await db.refresh(ov)
    return DepartmentWorkConfigOut.model_validate(ov)


@router.delete(
    "/departments/{department_id}/work-config",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def clear_department_work_config(
    department_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_settings(current_user)
    await _require_dept(db, department_id)
    res = await db.execute(
        select(DepartmentWorkConfig).where(
            DepartmentWorkConfig.department_id == department_id
        )
    )
    ov = res.scalar_one_or_none()
    if ov is not None:
        await db.delete(ov)
        await db.commit()


@router.get(
    "/departments/{department_id}/holidays",
    response_model=List[DepartmentHolidayOverrideOut],
)
async def list_department_holiday_overrides(
    department_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_settings(current_user)
    await _require_dept(db, department_id)
    res = await db.execute(
        select(DepartmentHolidayOverride)
        .where(DepartmentHolidayOverride.department_id == department_id)
        .order_by(DepartmentHolidayOverride.holiday_date)
    )
    return [DepartmentHolidayOverrideOut.model_validate(o) for o in res.scalars().all()]


@router.post(
    "/departments/{department_id}/holidays",
    response_model=DepartmentHolidayOverrideOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_department_holiday_override(
    department_id: UUID,
    body: DepartmentHolidayOverrideCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_settings(current_user)
    await _require_dept(db, department_id)

    dup = await db.execute(
        select(DepartmentHolidayOverride).where(
            and_(
                DepartmentHolidayOverride.department_id == department_id,
                DepartmentHolidayOverride.holiday_date == body.holiday_date,
                DepartmentHolidayOverride.kind == body.kind,
            )
        )
    )
    if dup.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=409,
            detail="Override already exists for this (department, date, kind)",
        )

    ov = DepartmentHolidayOverride(
        department_id=department_id,
        holiday_date=body.holiday_date,
        kind=body.kind,
        name=body.name,
    )
    db.add(ov)
    await db.commit()
    await db.refresh(ov)
    return DepartmentHolidayOverrideOut.model_validate(ov)


@router.delete(
    "/departments/{department_id}/holidays/{holiday_date}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_department_holiday_override(
    department_id: UUID,
    holiday_date: date_type,
    kind: DeptHolidayOverrideKind = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_settings(current_user)
    await _require_dept(db, department_id)
    res = await db.execute(
        select(DepartmentHolidayOverride).where(
            and_(
                DepartmentHolidayOverride.department_id == department_id,
                DepartmentHolidayOverride.holiday_date == holiday_date,
                DepartmentHolidayOverride.kind == kind,
            )
        )
    )
    ov = res.scalar_one_or_none()
    if ov is None:
        raise HTTPException(status_code=404, detail="Override not found")
    await db.delete(ov)
    await db.commit()
