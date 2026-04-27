from fastapi import APIRouter

from app.api.v1 import admin
from app.domains.audit import api as audit
from app.domains.auth import api as auth
from app.domains.blockers import api as blockers
from app.domains.calendar import api as calendar
from app.domains.deadline_requests import api as deadline_requests
from app.domains.departments import api as departments
from app.domains.notifications import api as notifications
from app.domains.recurrences import api as recurrences
from app.domains.reports import api as reports
from app.domains.saved_views import api as saved_views
from app.domains.tasks import api as tasks
from app.domains.users import api as users

api_router = APIRouter(prefix="/v1")

api_router.include_router(auth.router)
api_router.include_router(tasks.router)
api_router.include_router(blockers.router)
api_router.include_router(users.router)
api_router.include_router(departments.router)
api_router.include_router(notifications.router)
api_router.include_router(admin.router)
api_router.include_router(deadline_requests.task_router)
api_router.include_router(deadline_requests.router)
api_router.include_router(calendar.router)
api_router.include_router(saved_views.router)
api_router.include_router(recurrences.router)
api_router.include_router(reports.router)
api_router.include_router(audit.router)
