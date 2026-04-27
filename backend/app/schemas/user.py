# DDD migration shim — canonical home is app.domains.users.schemas.
from app.domains.users.schemas import (  # noqa: F401
    UserActiveUpdate,
    UserCreate,
    UserFcmTokenUpdate,
    UserManualFcmPermissionUpdate,
    UserOut,
    UserProfileOut,
    UserRoleUpdate,
    UserUpdate,
)

__all__ = [
    "UserActiveUpdate",
    "UserCreate",
    "UserFcmTokenUpdate",
    "UserManualFcmPermissionUpdate",
    "UserOut",
    "UserProfileOut",
    "UserRoleUpdate",
    "UserUpdate",
]
