# DDD migration shim — canonical home is app.domains.users.api.
from app.domains.users.api import router  # noqa: F401

__all__ = ["router"]
