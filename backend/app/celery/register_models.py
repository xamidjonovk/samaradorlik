"""Force-load every domain's `models` module so SQLAlchemy mappers register.

String-based relationships (e.g. relationship("User") in audit/notifications)
need every mapped class imported before the first query compiles. The FastAPI
process gets this for free via app.main's domain-router imports, but Celery
workers only import the task modules listed in `celery_app.include`. Without
this side-effect import they crash on the first DB call:

    InvalidRequestError: When initializing mapper Mapper[AuditLog(audit_logs)],
    expression 'User' failed to locate a name ('User').

Lives in `app.celery` (not `app.shared`) because the import-linter
`shared-not-domains` contract forbids any path from app.shared into
app.domains. The Celery entrypoint (`app.celery.app`) imports this once at
worker startup, before exposing `celery_app`.
"""
from __future__ import annotations

# Order matters only for readability — SQLAlchemy resolves names at configure
# time, not import time.
from app.domains.audio import models as _audio  # noqa: F401
from app.domains.ai_command_center import models as _ai_command_center  # noqa: F401
from app.domains.audit import models as _audit  # noqa: F401
from app.domains.blockers import models as _blockers  # noqa: F401
from app.domains.calendar import models as _calendar  # noqa: F401
from app.domains.dashboard_files import models as _dashboard_files  # noqa: F401
from app.domains.data_reports import models as _data_reports  # noqa: F401
from app.domains.deadline_requests import models as _deadline_requests  # noqa: F401
from app.domains.departments import models as _departments  # noqa: F401
from app.domains.majlis import models as _majlis  # noqa: F401
from app.domains.notifications import models as _notifications  # noqa: F401
from app.domains.problem_cases import models as _problem_cases  # noqa: F401
from app.domains.recurrences import models as _recurrences  # noqa: F401
from app.domains.saved_views import models as _saved_views  # noqa: F401
from app.domains.task_sources import models as _task_sources  # noqa: F401
from app.domains.tasks import models as _tasks  # noqa: F401
from app.domains.users import models as _users  # noqa: F401
