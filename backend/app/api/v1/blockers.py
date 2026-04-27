# DDD migration shim — canonical home is app.domains.blockers.api.
from app.domains.blockers.api import router  # noqa: F401

__all__ = ["router"]
