# DDD migration shim — canonical home is app.domains.calendar.models.
from app.domains.calendar.models import (  # noqa: F401
    DepartmentHolidayOverride,
    DepartmentWorkConfig,
    DeptHolidayOverrideKind,
)

__all__ = [
    "DepartmentHolidayOverride",
    "DepartmentWorkConfig",
    "DeptHolidayOverrideKind",
]
