# DDD migration shim — canonical home is app.domains.recurrences.models.
from app.domains.recurrences.models import TaskRecurrence  # noqa: F401

__all__ = ["TaskRecurrence"]
