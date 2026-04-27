# DDD migration shim — canonical home is app.domains.recurrences.api.
from app.domains.recurrences.api import router  # noqa: F401

__all__ = ["router"]
