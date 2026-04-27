# DDD migration shim — canonical home is app.domains.notifications.models.
from app.domains.notifications.models import (  # noqa: F401
    Notification,
    NotificationChannel,
    NotificationPreference,
    NotificationType,
)

__all__ = [
    "Notification",
    "NotificationChannel",
    "NotificationPreference",
    "NotificationType",
]
