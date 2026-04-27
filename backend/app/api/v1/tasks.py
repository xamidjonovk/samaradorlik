# DDD migration shim — canonical home is app.domains.tasks.api.
from app.domains.tasks.api import router  # noqa: F401

__all__ = ["router"]
