# DDD migration shim — canonical home is app.domains.saved_views.api.
from app.domains.saved_views.api import router  # noqa: F401

__all__ = ["router"]
