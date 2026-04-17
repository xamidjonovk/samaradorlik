from fastapi import APIRouter

from app.api.v1 import auth, tasks, blockers, users, departments, notifications

api_router = APIRouter(prefix="/v1")

api_router.include_router(auth.router)
api_router.include_router(tasks.router)
api_router.include_router(blockers.router)
api_router.include_router(users.router)
api_router.include_router(departments.router)
api_router.include_router(notifications.router)

# Phase 2 — stubs
from fastapi import APIRouter as _R

reports_router = _R(prefix="/reports", tags=["reports"])
admin_router = _R(prefix="/admin", tags=["admin"])
calendar_router = _R(prefix="/calendar", tags=["calendar"])

api_router.include_router(reports_router)
api_router.include_router(admin_router)
api_router.include_router(calendar_router)
