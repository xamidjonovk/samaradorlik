# DDD migration shim — canonical home is app.domains.notifications.schemas.
from app.domains.notifications.schemas import (  # noqa: F401
    DeviceTokenHeartbeat,
    DeviceTokenOut,
    DeviceTokenRegister,
)

__all__ = ["DeviceTokenHeartbeat", "DeviceTokenOut", "DeviceTokenRegister"]
