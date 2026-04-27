# DDD migration shim — canonical home is app.domains.calendar.service.
from app.domains.calendar.service import (  # noqa: F401
    DEFAULT_TIMEZONE,
    DEFAULT_WORK_DAYS,
    DEFAULT_WORK_END_HOUR,
    DEFAULT_WORK_START_HOUR,
    WorkCalendar,
    _load_dept_chain,
    add_business_days,
    business_deadline_default,
    load_calendar,
    resolve_holidays,
    resolve_work_config,
)

__all__ = [
    "DEFAULT_TIMEZONE",
    "DEFAULT_WORK_DAYS",
    "DEFAULT_WORK_END_HOUR",
    "DEFAULT_WORK_START_HOUR",
    "WorkCalendar",
    "add_business_days",
    "business_deadline_default",
    "load_calendar",
    "resolve_holidays",
    "resolve_work_config",
]
