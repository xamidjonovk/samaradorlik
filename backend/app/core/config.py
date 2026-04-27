# DDD migration shim — canonical home is app.shared.core.config.
from app.shared.core.config import *  # noqa: F401,F403
from app.shared.core.config import Settings, settings  # noqa: F401

__all__ = ["Settings", "settings"]
