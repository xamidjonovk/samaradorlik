# DDD migration shim — canonical home is app.domains.notifications.models.
from app.domains.notifications.models import UserNotificationPrefs  # noqa: F401

__all__ = ["UserNotificationPrefs"]
