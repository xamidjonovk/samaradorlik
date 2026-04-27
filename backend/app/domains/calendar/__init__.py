from app.domains.calendar.models import (
    SYSTEM_CONFIG_SINGLETON_ID,
    DepartmentHolidayOverride,
    DepartmentWorkConfig,
    DeptHolidayOverrideKind,
    Holiday,
    SystemConfig,
)
from app.domains.calendar.schemas import (
    DepartmentHolidayOverrideCreate,
    DepartmentHolidayOverrideOut,
    DepartmentWorkConfigOut,
    DepartmentWorkConfigUpdate,
    HolidayCreate,
    HolidayOut,
    SystemConfigOut,
    SystemConfigUpdate,
)
from app.domains.calendar.service import (
    DEFAULT_TIMEZONE,
    DEFAULT_WORK_DAYS,
    DEFAULT_WORK_END_HOUR,
    DEFAULT_WORK_START_HOUR,
    WorkCalendar,
    add_business_days,
    business_deadline_default,
    load_calendar,
    resolve_holidays,
    resolve_work_config,
)

# Note: do NOT import .api here — it would create a circular import
# (api → app.api.v1.deps → app.models → shim → this __init__).

__all__ = [
    "SYSTEM_CONFIG_SINGLETON_ID",
    "DepartmentHolidayOverride",
    "DepartmentWorkConfig",
    "DeptHolidayOverrideKind",
    "Holiday",
    "SystemConfig",
    "DepartmentHolidayOverrideCreate",
    "DepartmentHolidayOverrideOut",
    "DepartmentWorkConfigOut",
    "DepartmentWorkConfigUpdate",
    "HolidayCreate",
    "HolidayOut",
    "SystemConfigOut",
    "SystemConfigUpdate",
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
