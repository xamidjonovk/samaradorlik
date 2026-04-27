# DDD migration shim — canonical home is app.domains.calendar.api.
from app.domains.calendar.api import router  # noqa: F401

__all__ = ["router"]
