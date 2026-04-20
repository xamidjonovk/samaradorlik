"""
Business calendar helpers — work hours + holidays aware deadline math.

Used by Task creation default deadline and any 'X business days from now' calc.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, date, time, timedelta
from typing import Iterable
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.department import Department
from app.models.department_calendar import (
    DepartmentHolidayOverride,
    DepartmentWorkConfig,
    DeptHolidayOverrideKind,
)
from app.models.system_config import SystemConfig, Holiday, SYSTEM_CONFIG_SINGLETON_ID


DEFAULT_TIMEZONE = "Asia/Tashkent"
DEFAULT_WORK_DAYS: list[int] = [0, 1, 2, 3, 4]  # Mon..Fri
DEFAULT_WORK_START_HOUR = 9
DEFAULT_WORK_END_HOUR = 18


@dataclass(frozen=True)
class WorkCalendar:
    work_start_hour: int = DEFAULT_WORK_START_HOUR
    work_end_hour: int = DEFAULT_WORK_END_HOUR
    work_days: frozenset[int] = field(default_factory=lambda: frozenset(DEFAULT_WORK_DAYS))
    timezone: str = DEFAULT_TIMEZONE
    fixed_holidays: frozenset[date] = field(default_factory=frozenset)
    recurring_holidays: frozenset[tuple[int, int]] = field(default_factory=frozenset)  # (month, day)

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    def is_work_day(self, d: date) -> bool:
        if d.weekday() not in self.work_days:
            return False
        if d in self.fixed_holidays:
            return False
        if (d.month, d.day) in self.recurring_holidays:
            return False
        return True


def add_business_days(start: datetime, business_days: int, cal: WorkCalendar) -> datetime:
    """
    Add business_days to start. Returns datetime at work_end_hour on the resulting day,
    expressed in UTC. Skips weekends/non-work-days and holidays.

    business_days==0 means 'end of today's work day' (or next work day if today not a work day).
    """
    if business_days < 0:
        raise ValueError("business_days must be >= 0")

    local = start.astimezone(cal.tz) if start.tzinfo else start.replace(tzinfo=cal.tz)
    cur = local.date()

    # Walk to first work day (today if it qualifies)
    while not cal.is_work_day(cur):
        cur += timedelta(days=1)

    remaining = business_days
    while remaining > 0:
        cur += timedelta(days=1)
        if cal.is_work_day(cur):
            remaining -= 1

    end_local = datetime.combine(cur, time(hour=cal.work_end_hour), tzinfo=cal.tz)
    return end_local.astimezone(ZoneInfo("UTC"))


async def _load_dept_chain(db: AsyncSession, department_id: uuid.UUID) -> list[Department]:
    """Return [self, parent, grandparent, ...] up to root. Missing id -> []."""
    chain: list[Department] = []
    seen: set[uuid.UUID] = set()
    cur_id: uuid.UUID | None = department_id
    while cur_id is not None and cur_id not in seen:
        seen.add(cur_id)
        res = await db.execute(select(Department).where(Department.id == cur_id))
        dept = res.scalar_one_or_none()
        if dept is None:
            break
        chain.append(dept)
        cur_id = dept.parent_id
    return chain


async def resolve_work_config(
    db: AsyncSession, department_id: uuid.UUID
) -> tuple[int, int, list[int], str]:
    """
    Walk dept chain self->root, take first non-null field; fall back to global
    system_config, then hard defaults. Returns (start_hour, end_hour, work_days, tz).
    """
    chain = await _load_dept_chain(db, department_id)

    start_hour: int | None = None
    end_hour: int | None = None
    work_days: list[int] | None = None
    tz: str | None = None

    if chain:
        ids = [d.id for d in chain]
        res = await db.execute(
            select(DepartmentWorkConfig).where(DepartmentWorkConfig.department_id.in_(ids))
        )
        overrides = {o.department_id: o for o in res.scalars().all()}
        for dept in chain:
            ov = overrides.get(dept.id)
            if ov is None:
                continue
            if start_hour is None and ov.work_start_hour is not None:
                start_hour = ov.work_start_hour
            if end_hour is None and ov.work_end_hour is not None:
                end_hour = ov.work_end_hour
            if work_days is None and ov.work_days is not None:
                work_days = list(ov.work_days)
            if tz is None and ov.timezone is not None:
                tz = ov.timezone
            if all(v is not None for v in (start_hour, end_hour, work_days, tz)):
                break

    cfg_res = await db.execute(
        select(SystemConfig).where(SystemConfig.id == SYSTEM_CONFIG_SINGLETON_ID)
    )
    cfg = cfg_res.scalar_one_or_none()
    if cfg is not None:
        if start_hour is None:
            start_hour = cfg.work_start_hour
        if end_hour is None:
            end_hour = cfg.work_end_hour
        if work_days is None:
            work_days = list(cfg.work_days or DEFAULT_WORK_DAYS)
        if tz is None:
            tz = cfg.timezone or DEFAULT_TIMEZONE

    return (
        start_hour if start_hour is not None else DEFAULT_WORK_START_HOUR,
        end_hour if end_hour is not None else DEFAULT_WORK_END_HOUR,
        work_days if work_days is not None else list(DEFAULT_WORK_DAYS),
        tz if tz is not None else DEFAULT_TIMEZONE,
    )


async def resolve_holidays(
    db: AsyncSession, department_id: uuid.UUID
) -> tuple[set[date], set[tuple[int, int]]]:
    """
    Effective holidays for a dept: global ∪ (adds across chain) − (skips across chain).
    Skips apply to fixed dates only (recurring global holidays stay recurring unless a
    concrete dated skip matches one of that year's instances — by design we treat
    recurring set and fixed set separately and only subtract fixed skips from fixed).
    Returns (fixed_dates, recurring_month_day_pairs).
    """
    hol_res = await db.execute(select(Holiday))
    holidays: Iterable[Holiday] = hol_res.scalars().all()
    fixed: set[date] = set()
    recurring: set[tuple[int, int]] = set()
    for h in holidays:
        if h.is_recurring:
            recurring.add((h.holiday_date.month, h.holiday_date.day))
        else:
            fixed.add(h.holiday_date)

    chain = await _load_dept_chain(db, department_id)
    if chain:
        ids = [d.id for d in chain]
        res = await db.execute(
            select(DepartmentHolidayOverride).where(
                DepartmentHolidayOverride.department_id.in_(ids)
            )
        )
        overrides = res.scalars().all()
        adds: set[date] = set()
        skips: set[date] = set()
        for ov in overrides:
            if ov.kind == DeptHolidayOverrideKind.ADD:
                adds.add(ov.holiday_date)
            else:
                skips.add(ov.holiday_date)
        fixed = (fixed | adds) - skips

    return fixed, recurring


async def load_calendar(
    db: AsyncSession, department_id: uuid.UUID | None = None
) -> WorkCalendar:
    """
    Load effective calendar. If department_id is None, returns global config
    (SystemConfig + global Holidays). Otherwise merges per-dept overrides via
    parent chain.
    """
    if department_id is None:
        cfg_result = await db.execute(
            select(SystemConfig).where(SystemConfig.id == SYSTEM_CONFIG_SINGLETON_ID)
        )
        cfg = cfg_result.scalar_one_or_none()

        hol_result = await db.execute(select(Holiday))
        holidays: Iterable[Holiday] = hol_result.scalars().all()

        fixed: set[date] = set()
        recurring: set[tuple[int, int]] = set()
        for h in holidays:
            if h.is_recurring:
                recurring.add((h.holiday_date.month, h.holiday_date.day))
            else:
                fixed.add(h.holiday_date)

        if cfg is None:
            return WorkCalendar(
                fixed_holidays=frozenset(fixed),
                recurring_holidays=frozenset(recurring),
            )
        return WorkCalendar(
            work_start_hour=cfg.work_start_hour,
            work_end_hour=cfg.work_end_hour,
            work_days=frozenset(int(d) for d in (cfg.work_days or DEFAULT_WORK_DAYS)),
            timezone=cfg.timezone or DEFAULT_TIMEZONE,
            fixed_holidays=frozenset(fixed),
            recurring_holidays=frozenset(recurring),
        )

    start_hour, end_hour, work_days, tz = await resolve_work_config(db, department_id)
    fixed_set, recurring_set = await resolve_holidays(db, department_id)
    return WorkCalendar(
        work_start_hour=start_hour,
        work_end_hour=end_hour,
        work_days=frozenset(int(d) for d in work_days),
        timezone=tz,
        fixed_holidays=frozenset(fixed_set),
        recurring_holidays=frozenset(recurring_set),
    )


async def business_deadline_default(
    db: AsyncSession,
    start: datetime,
    business_days: int,
    department_id: uuid.UUID | None = None,
) -> datetime:
    cal = await load_calendar(db, department_id)
    return add_business_days(start, business_days, cal)
