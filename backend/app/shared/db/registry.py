"""Eager import of every ORM module so SQLAlchemy mappers can configure.

The API process registers all models transitively via `app.main`, but a
standalone worker that imports only its own domain does not. SQLAlchemy
resolves `relationship("Department")` by name at first-query time, so a
partially-populated registry raises:

    InvalidRequestError: expression 'Department' failed to locate a name

Import this module from any entrypoint that touches the DB without importing
`app.main` (e.g. scripts/run_telegram_bot.py). Mirrors alembic/env.py, which
does the same for autogenerate.
"""

import app.domains.audio.models  # noqa: F401
import app.domains.ai_command_center.models  # noqa: F401
import app.domains.audit.models  # noqa: F401
import app.domains.auth.models  # noqa: F401
import app.domains.blockers.models  # noqa: F401
import app.domains.calendar.models  # noqa: F401
import app.domains.dashboard_files.models  # noqa: F401
import app.domains.data_reports.models  # noqa: F401
import app.domains.deadline_requests.models  # noqa: F401
import app.domains.departments.models  # noqa: F401
import app.domains.districts.models  # noqa: F401
import app.domains.initiative.models  # noqa: F401
import app.domains.notifications.models  # noqa: F401
import app.domains.permissions.models  # noqa: F401
import app.domains.problem_cases.models  # noqa: F401
import app.domains.recurrences.models  # noqa: F401
import app.domains.region_analytics.models  # noqa: F401
import app.domains.saved_views.models  # noqa: F401
import app.domains.staff.models  # noqa: F401
import app.domains.startups.models  # noqa: F401
import app.domains.task_sources.models  # noqa: F401
import app.domains.taskflow.models  # noqa: F401
import app.domains.tasks.models  # noqa: F401
import app.domains.telegram.models  # noqa: F401
import app.domains.users.models  # noqa: F401
import app.domains.virtual_office.models  # noqa: F401
