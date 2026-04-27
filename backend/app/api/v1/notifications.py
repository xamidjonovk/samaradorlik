# DDD migration shim — canonical home is app.domains.notifications.api.
from app.domains.notifications.api import router  # noqa: F401

__all__ = ["router"]
