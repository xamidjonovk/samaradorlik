from app.domains.task_sources.models import TaskSource
from app.domains.task_sources.schemas import (
    TaskSourceCreate,
    TaskSourceOut,
    TaskSourceUpdate,
)
from app.domains.task_sources.service import (
    SourceConflict,
    create_source,
    delete_source,
    get_source,
    list_sources,
    name_taken,
    rename_source,
    task_count,
    task_counts,
)

# Note: do NOT import .api here — it would create a circular import
# (api → auth.deps → users.models → tasks.models → this __init__).

__all__ = [
    "TaskSource",
    "TaskSourceCreate",
    "TaskSourceOut",
    "TaskSourceUpdate",
    "SourceConflict",
    "create_source",
    "delete_source",
    "get_source",
    "list_sources",
    "name_taken",
    "rename_source",
    "task_count",
    "task_counts",
]
