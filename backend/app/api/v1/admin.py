from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.api.v1.auth import get_current_user
from app.core.rbac import Permission, has_permission
from app.models.user import User
from app.models.system_config import SystemConfig, Holiday, SYSTEM_CONFIG_SINGLETON_ID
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
