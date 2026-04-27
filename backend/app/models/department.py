# DDD migration shim — canonical home is app.domains.departments.models.
from app.domains.departments.models import Department  # noqa: F401

__all__ = ["Department"]
