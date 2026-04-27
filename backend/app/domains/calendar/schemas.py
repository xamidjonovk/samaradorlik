from datetime import date, datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.domains.calendar.models import DeptHolidayOverrideKind


class SystemConfigOut(BaseModel):
    work_start_hour: int
    work_end_hour: int
    work_days: List[int]
    timezone: str
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class SystemConfigUpdate(BaseModel):
    work_start_hour: int = Field(ge=0, le=23)
    work_end_hour: int = Field(ge=1, le=24)
    work_days: List[int]
    timezone: str

    @field_validator("work_days")
    @classmethod
    def _valid_days(cls, v):
        if not v:
            raise ValueError("work_days cannot be empty")
        if any(d < 0 or d > 6 for d in v):
            raise ValueError("work_days entries must be 0..6 (Mon..Sun)")
        return sorted(set(v))

    @field_validator("timezone")
    @classmethod
    def _valid_tz(cls, v):
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:
            ZoneInfo(v)
        except ZoneInfoNotFoundError:
            raise ValueError(f"unknown timezone: {v}")
        return v


class HolidayCreate(BaseModel):
    holiday_date: date
    name: str
    is_recurring: bool = False


class HolidayOut(BaseModel):
    id: UUID
    holiday_date: date
    name: str
    is_recurring: bool

    model_config = {"from_attributes": True}


class DepartmentWorkConfigUpdate(BaseModel):
    """All fields optional. null/missing field = clear override (inherit)."""
    work_start_hour: Optional[int] = Field(default=None, ge=0, le=23)
    work_end_hour: Optional[int] = Field(default=None, ge=1, le=24)
    work_days: Optional[List[int]] = None
    timezone: Optional[str] = None

    @field_validator("work_days")
    @classmethod
    def _valid_days(cls, v):
        if v is None:
            return v
        if not v:
            raise ValueError("work_days cannot be empty list (omit field to clear)")
        if any(d < 0 or d > 6 for d in v):
            raise ValueError("work_days entries must be 0..6 (Mon..Sun)")
        return sorted(set(v))

    @field_validator("timezone")
    @classmethod
    def _valid_tz(cls, v):
        if v is None:
            return v
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:
            ZoneInfo(v)
        except ZoneInfoNotFoundError:
            raise ValueError(f"unknown timezone: {v}")
        return v


class DepartmentWorkConfigOut(BaseModel):
    department_id: UUID
    work_start_hour: Optional[int]
    work_end_hour: Optional[int]
    work_days: Optional[List[int]]
    timezone: Optional[str]
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class DepartmentHolidayOverrideCreate(BaseModel):
    holiday_date: date
    kind: DeptHolidayOverrideKind
    name: Optional[str] = None


class DepartmentHolidayOverrideOut(BaseModel):
    id: UUID
    department_id: UUID
    holiday_date: date
    kind: DeptHolidayOverrideKind
    name: Optional[str]

    model_config = {"from_attributes": True}
