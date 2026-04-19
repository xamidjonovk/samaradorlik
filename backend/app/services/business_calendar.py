"""
Business calendar helpers — work hours + holidays aware deadline math.

Used by Task creation default deadline and any 'X business days from now' calc.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, date, time, timedelta
from typing import Iterable
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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


async def load_calendar(db: AsyncSession) -> WorkCalendar:
    """Load SystemConfig + Holidays from DB. Returns defaults if missing."""
    cfg_result = await db.execute(select(SystemConfig).where(SystemConfig.id == SYSTEM_CONFIG_SINGLETON_ID))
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


async def business_deadline_default(db: AsyncSession, start: datetime, business_days: int) -> datetime:
    cal = await load_calendar(db)
    return add_business_days(start, business_days, cal)
