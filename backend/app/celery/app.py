# DDD migration shim — canonical home is app.shared.celery.app.
#
# Side-effect import first: register every domain's mapped models so
# SQLAlchemy resolves string-based relationships before any task runs.
# Lives here (not in app.shared) so the import-linter shared-not-domains
# contract stays clean.
from app.celery import register_models  # noqa: F401
from app.shared.celery.app import celery_app  # noqa: F401

__all__ = ["celery_app"]
