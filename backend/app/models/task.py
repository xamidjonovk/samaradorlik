# DDD migration shim — canonical home is app.domains.tasks.models.
from app.domains.tasks.models import (  # noqa: F401
    STATUS_TRANSITIONS,
    Task,
    TaskAssignee,
    TaskComment,
    TaskDependency,
    TaskFile,
    TaskPriority,
    TaskStatus,
    TaskTemplate,
    TaskType,
)

__all__ = [
    "STATUS_TRANSITIONS",
    "Task",
    "TaskAssignee",
    "TaskComment",
    "TaskDependency",
    "TaskFile",
    "TaskPriority",
    "TaskStatus",
    "TaskTemplate",
    "TaskType",
]
