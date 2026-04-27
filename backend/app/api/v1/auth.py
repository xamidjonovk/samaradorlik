# DDD migration shim — canonical home is app.domains.auth.api.
from app.domains.auth.api import router  # noqa: F401
# Re-export deps for callers that historically imported them via auth.
from app.domains.auth.deps import (  # noqa: F401
    get_bootstrap_user,
    get_current_user,
    get_setup_user,
)

__all__ = [
    "router",
    "get_bootstrap_user",
    "get_current_user",
    "get_setup_user",
]
