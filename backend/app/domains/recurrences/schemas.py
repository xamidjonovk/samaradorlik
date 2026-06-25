from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

try:
    from croniter import croniter
except ImportError:  # pragma: no cover
    croniter = None  # type: ignore


def _validate_cron(value: str) -> str:
    if croniter is None:
        raise RuntimeError("croniter not installed")
    if not croniter.is_valid(value):
        raise ValueError("Invalid cron expression")
    return value


class TaskRecurrenceCreate(BaseModel):
    name: str = Field(..., max_length=255)
    description: Optional[str] = None
    cron_expr: str = Field(..., max_length=120)
    timezone: str = Field("Asia/Tashkent", max_length=64)
    template_task_id: UUID
    deadline_offset_hours: int = Field(24, ge=1, le=24 * 365)
    active: bool = True

    @field_validator("cron_expr")
    @classmethod
    def _check_cron(cls, v: str) -> str:
        return _validate_cron(v)


class TaskRecurrenceUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    cron_expr: Optional[str] = Field(None, max_length=120)
    timezone: Optional[str] = Field(None, max_length=64)
    deadline_offset_hours: Optional[int] = Field(None, ge=1, le=24 * 365)
    active: Optional[bool] = None

    @field_validator("cron_expr")
    @classmethod
    def _check_cron(cls, v: Optional[str]) -> Optional[str]:
        return _validate_cron(v) if v is not None else v


class TaskRecurrenceOut(BaseModel):
    id: UUID
    name: str
    description: Optional[str] = None
    cron_expr: str
    timezone: str
    template_task_id: UUID
    created_by: UUID
    deadline_offset_hours: int
    active: bool
    last_run_at: Optional[datetime] = None
    next_run_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
