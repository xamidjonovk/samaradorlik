from fastapi import APIRouter

from app.api.v1 import auth, tasks, blockers, users, departments, notifications, admin, deadline_requests, saved_views, recurrences, reports, audit
from app.domains.calendar import api as calendar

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
