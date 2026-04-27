# DDD migration shim — canonical home is app.domains.tasks.events.
from app.domains.tasks.events import run_score_consumer  # noqa: F401

__all__ = ["run_score_consumer"]
