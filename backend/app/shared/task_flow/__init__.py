"""Cross-aggregate task-flow coordination seam.

TASK_FLOW.md couples three aggregates that live in independent domains:

- tasks (status, deadline, flags)
- blockers (pause/resolve clock)
- deadline_requests (extension proposals)

The orchestration that crosses these aggregates lives here so domain code
does not import its peers. Implementation uses raw SQL via SQLAlchemy
`text()` because app.shared cannot import app.domains.* (import-linter
contract 1).
"""
from app.shared.task_flow.coordinator import resolve_dependency_blockers_for
from app.shared.task_flow.flags import (
    BLOCKED,
    DELAYED,
    ESCALATED,
    clear_task_flag,
    set_task_flag,
)
from app.shared.task_flow.queries import (
    has_pending_or_approved_deadline_request,
    task_has_valid_paused_blocker,
)

__all__ = [
    "BLOCKED",
    "DELAYED",
    "ESCALATED",
    "clear_task_flag",
    "has_pending_or_approved_deadline_request",
    "resolve_dependency_blockers_for",
    "set_task_flag",
    "task_has_valid_paused_blocker",
]
