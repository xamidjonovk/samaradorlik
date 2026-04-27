# DDD migration shim — canonical home is app.domains.tasks.schemas.
from app.domains.tasks.schemas import (  # noqa: F401
    TaskHistoryCanViewOut,
    TaskHistoryEntryOut,
    TaskHistoryGrantCreate,
    TaskHistoryGrantOut,
)

__all__ = [
    "TaskHistoryCanViewOut",
    "TaskHistoryEntryOut",
    "TaskHistoryGrantCreate",
    "TaskHistoryGrantOut",
]
