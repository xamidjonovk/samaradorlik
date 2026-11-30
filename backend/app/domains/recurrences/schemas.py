"""Recurrence domain Pydantic schemas (samaradorlik-5ti.3)."""
from datetime import datetime, time
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domains.recurrences.models import RecurrenceType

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


def _validate_structured_fields(
    recurrence_type: Optional[RecurrenceType],
    time_of_day: Optional[time],
    day_of_week: Optional[int],
    day_of_month: Optional[int],
    quarter_start_month: Optional[List[int]],
) -> Optional[List[int]]:
    """Validate that the right fields are present for the given recurrence_type.

    Returns the (possibly defaulted) quarter_start_month value so callers can
    assign it back to self.
    """
    if recurrence_type is None:
        return quarter_start_month

    if time_of_day is None:
        raise ValueError("time_of_day is required for structured recurrence")

    if recurrence_type == RecurrenceType.WEEKLY and day_of_week is None:
        raise ValueError("day_of_week is required for WEEKLY recurrence")

    if recurrence_type in (RecurrenceType.MONTHLY, RecurrenceType.QUARTERLY):
        if day_of_month is None:
            raise ValueError(
                "day_of_month is required for MONTHLY and QUARTERLY recurrence"
            )

    if recurrence_type == RecurrenceType.QUARTERLY:
        if quarter_start_month is None:
            quarter_start_month = [1, 4, 7, 10]
        for m in quarter_start_month:
            if not 1 <= m <= 12:
                raise ValueError(
                    f"quarter_start_month values must be between 1 and 12, got {m}"
                )

    return quarter_start_month


class TaskRecurrenceCreate(BaseModel):
    """Create a TaskRecurrence via the standalone POST /recurrences endpoint.

    Two mutually exclusive modes:
    - Legacy:     provide cron_expr + deadline_offset_hours (recurrence_type=None)
    - Structured: provide recurrence_type + time_of_day (+ day_of_week /
                  day_of_month / quarter_start_month as required per type)
    """

    name: str = Field(..., max_length=255)
    description: Optional[str] = None
    timezone: str = Field("Asia/Tashkent", max_length=64)
    template_task_id: UUID
    active: bool = True

    # Legacy path fields
    cron_expr: Optional[str] = Field(None, max_length=120)
    deadline_offset_hours: int = Field(24, ge=1, le=24 * 365)

    # Structured path fields
    recurrence_type: Optional[RecurrenceType] = None
    time_of_day: Optional[time] = None
    day_of_week: Optional[int] = Field(None, ge=0, le=6)
    day_of_month: Optional[int] = Field(None, ge=1, le=31)
    quarter_start_month: Optional[List[int]] = None

    @model_validator(mode="after")
    def _validate_mode(self) -> "TaskRecurrenceCreate":
        if self.recurrence_type is None:
            # Legacy: cron_expr is mandatory.
            if self.cron_expr is None:
                raise ValueError(
                    "cron_expr is required when recurrence_type is not provided"
                )
            _validate_cron(self.cron_expr)
        else:
            # Structured: validate field combinations per type.
            self.quarter_start_month = _validate_structured_fields(
                self.recurrence_type,
                self.time_of_day,
                self.day_of_week,
                self.day_of_month,
                self.quarter_start_month,
            )
        return self


class TaskRecurrenceInline(BaseModel):
    """Recurrence config embedded in TaskCreate for atomic task+recurrence creation.

    Same two modes as TaskRecurrenceCreate but without template_task_id
    (that comes from the task being created in the same request).
    """

    name: str = Field(..., max_length=255)
    description: Optional[str] = None
    timezone: str = Field("Asia/Tashkent", max_length=64)
    active: bool = True

    # Legacy path fields
    cron_expr: Optional[str] = Field(None, max_length=120)
    deadline_offset_hours: int = Field(24, ge=1, le=24 * 365)

    # Structured path fields
    recurrence_type: Optional[RecurrenceType] = None
    time_of_day: Optional[time] = None
    day_of_week: Optional[int] = Field(None, ge=0, le=6)
    day_of_month: Optional[int] = Field(None, ge=1, le=31)
    quarter_start_month: Optional[List[int]] = None

    @model_validator(mode="after")
    def _validate_mode(self) -> "TaskRecurrenceInline":
        if self.recurrence_type is None:
            if self.cron_expr is None:
                raise ValueError(
                    "cron_expr is required when recurrence_type is not provided"
                )
            _validate_cron(self.cron_expr)
        else:
            self.quarter_start_month = _validate_structured_fields(
                self.recurrence_type,
                self.time_of_day,
                self.day_of_week,
                self.day_of_month,
                self.quarter_start_month,
            )
        return self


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
    # Structured fields (None on legacy rows)
    recurrence_type: Optional[RecurrenceType] = None
    time_of_day: Optional[time] = None
    day_of_week: Optional[int] = None
    day_of_month: Optional[int] = None
    quarter_start_month: Optional[List[int]] = None

    model_config = {"from_attributes": True}
