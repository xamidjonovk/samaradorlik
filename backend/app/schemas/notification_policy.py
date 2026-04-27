# DDD migration shim — canonical home is app.domains.notifications.schemas.
from app.domains.notifications.schemas import (  # noqa: F401
    NotificationPolicyOut,
    NotificationPolicyUpdate,
)

__all__ = ["NotificationPolicyOut", "NotificationPolicyUpdate"]
