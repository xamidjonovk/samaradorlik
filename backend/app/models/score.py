# DDD migration shim — canonical home is app.domains.users.models.
from app.domains.users.models import ScoreHistory  # noqa: F401

__all__ = ["ScoreHistory"]
