# DDD migration shim — canonical home is app.shared.core.rbac.
from app.shared.core.rbac import *  # noqa: F401,F403
from app.shared.core.rbac import (  # noqa: F401
    Permission,
    ROLE_HIERARCHY,
    ROLE_PERMISSIONS,
    Role,
    has_permission,
    require_permission,
    require_roles,
)

__all__ = [
    "Permission",
    "ROLE_HIERARCHY",
    "ROLE_PERMISSIONS",
    "Role",
    "has_permission",
    "require_permission",
    "require_roles",
]
