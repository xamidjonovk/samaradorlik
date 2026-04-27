# DDD migration shim — canonical home is app.domains.departments.api.
from app.domains.departments.api import router  # noqa: F401

__all__ = ["router"]
