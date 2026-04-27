# DDD migration shim — canonical home is app.domains.notifications.models.
from app.domains.notifications.models import (  # noqa: F401
    DevicePlatform,
    DeviceToken,
)

__all__ = ["DevicePlatform", "DeviceToken"]
