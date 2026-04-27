# DDD migration shim — canonical home is app.domains.users.models.
from app.domains.users.models import User, UserDevice  # noqa: F401

__all__ = ["User", "UserDevice"]
