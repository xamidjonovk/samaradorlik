# DDD migration shim — canonical home is app.domains.saved_views.models.
from app.domains.saved_views.models import SavedView  # noqa: F401

__all__ = ["SavedView"]
