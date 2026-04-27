# DDD migration shim — canonical home is app.domains.departments.schemas.
from app.domains.departments.schemas import (  # noqa: F401
    DepartmentCreate,
    DepartmentOut,
    DepartmentTree,
    DepartmentUpdate,
)

__all__ = ["DepartmentCreate", "DepartmentOut", "DepartmentTree", "DepartmentUpdate"]
