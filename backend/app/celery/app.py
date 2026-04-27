# DDD migration shim — canonical home is app.shared.celery.app.
from app.shared.celery.app import celery_app  # noqa: F401

__all__ = ["celery_app"]
