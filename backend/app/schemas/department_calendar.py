# DDD migration shim — canonical home is app.domains.calendar.schemas.
from app.domains.calendar.schemas import (  # noqa: F401
    DepartmentHolidayOverrideCreate,
    DepartmentHolidayOverrideOut,
    DepartmentWorkConfigOut,
    DepartmentWorkConfigUpdate,
)

__all__ = [
    "DepartmentHolidayOverrideCreate",
    "DepartmentHolidayOverrideOut",
    "DepartmentWorkConfigOut",
    "DepartmentWorkConfigUpdate",
]
