from fastapi import APIRouter

from app.api.v1 import auth, tasks, blockers, users, departments, notifications, admin, deadline_requests, calendar, saved_views, recurrences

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

# Phase 2 — stubs
from fastapi import APIRouter as _R

reports_router = _R(prefix="/reports", tags=["reports"])

api_router.include_router(reports_router)
