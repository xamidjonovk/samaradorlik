# DDD migration shim — canonical home is app.domains.deadline_requests.models.
from app.domains.deadline_requests.models import (  # noqa: F401
    DeadlineChangeRequest,
    DeadlineRequestStatus,
)

__all__ = ["DeadlineChangeRequest", "DeadlineRequestStatus"]
