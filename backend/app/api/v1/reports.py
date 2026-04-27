# DDD migration shim — canonical home is app.domains.reports.api.
from app.domains.reports.api import router  # noqa: F401

__all__ = ["router"]
