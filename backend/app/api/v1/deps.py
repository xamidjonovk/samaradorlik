# DDD migration shim — canonical home is app.domains.auth.deps.
from app.domains.auth.deps import (  # noqa: F401
    get_bootstrap_user,
    get_current_user,
    get_redis_client,
    get_setup_user,
    require_permission,
    require_roles,
)

__all__ = [
    "get_bootstrap_user",
    "get_current_user",
    "get_redis_client",
    "get_setup_user",
    "require_permission",
    "require_roles",
]
