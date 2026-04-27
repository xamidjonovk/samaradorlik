# DDD migration shim — canonical home is app.domains.deadline_requests.api.
from app.domains.deadline_requests.api import router, task_router  # noqa: F401

__all__ = ["router", "task_router"]
