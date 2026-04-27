# DDD migration shim — canonical home is app.domains.tasks.models.
from app.domains.tasks.models import GranteeType, TaskHistoryGrant  # noqa: F401

__all__ = ["GranteeType", "TaskHistoryGrant"]
