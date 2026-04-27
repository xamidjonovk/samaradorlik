# DDD migration shim — canonical home is app.domains.audit.models.
from app.domains.audit.models import AuditLog  # noqa: F401

__all__ = ["AuditLog"]
