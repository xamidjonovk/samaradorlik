"""Recurrence domain service — RBAC + cron schedule helpers."""
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from croniter import croniter

from app.shared.core.rbac import Role
from app.domains.recurrences.models import TaskRecurrence
from app.domains.users.models import User


def can_manage(user: User, rec: TaskRecurrence) -> bool:
    if user.role in (Role.SUPER_ADMIN, Role.RAHBAR):
        return True
    return rec.created_by == user.id


def compute_next(cron_expr: str, tz_name: str, base: Optional[datetime] = None) -> datetime:
    tz = ZoneInfo(tz_name)
    base_local = (base or datetime.now(timezone.utc)).astimezone(tz)
    itr = croniter(cron_expr, base_local)
    return itr.get_next(datetime).astimezone(timezone.utc)
