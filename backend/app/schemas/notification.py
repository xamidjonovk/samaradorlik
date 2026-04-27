# DDD migration shim — canonical home is app.domains.notifications.schemas.
from app.domains.notifications.schemas import (  # noqa: F401
    AdminNotificationListOut,
    AdminNotificationOut,
    NotificationListOut,
    NotificationOut,
    PreferenceOut,
    PreferenceUpdate,
)

__all__ = [
    "AdminNotificationListOut",
    "AdminNotificationOut",
    "NotificationListOut",
    "NotificationOut",
    "PreferenceOut",
    "PreferenceUpdate",
]
