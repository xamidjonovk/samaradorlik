"""Initiative domain — service layer.

Status machine (locked decisions):
  draft  → new            : creator only
  new    → approved|rejected : dept-head of creator's dept, or initiative:approve perm, or super_admin
  rejected → draft        : creator (revise & resubmit)
  super_admin bypass: may move to any state (for corrections)

Dept-head resolution:
  approver allowed if:
    (user.role == BOLIM_BOSHLIGHI AND user.department_id == initiative.department_id)
    OR user has initiative:approve perm
    OR user.role == SUPER_ADMIN
"""
import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.models import AuditLog
from app.domains.initiative.models import (
    Initiative,
    InitiativeStatus,
    InitiativeStatusChange,
    STATUS_TRANSITIONS,
)
from app.domains.users.models import User
from app.shared.core.rbac import Role


# ---------------------------------------------------------------------------
# Status transition
# ---------------------------------------------------------------------------

def _is_super_admin(user: User) -> bool:
    return user.role == Role.SUPER_ADMIN


def _is_dept_head_of(user: User, initiative: Initiative) -> bool:
    """True if user is the department head of the initiative's department."""
    return (
        user.role == Role.BOLIM_BOSHLIGHI
        and user.department_id is not None
        and user.department_id == initiative.department_id
    )


async def _has_approve_perm(user: User, db: AsyncSession) -> bool:
    """Check if user has initiative:approve permission via dynamic RBAC."""
    from redis import asyncio as aioredis
    from app.domains.permissions import service as perm_service
    from app.shared.core.config import settings

    redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        return await perm_service.has_permission(user, "initiative:approve", db=db, redis=redis)
    finally:
        await redis.aclose()


def validate_transition(
    current: InitiativeStatus,
    target: InitiativeStatus,
    *,
    user: User,
    initiative: Initiative,
) -> tuple[bool, str]:
    """Return (allowed, reason).

    Enforces actor rules in addition to status-machine edges:
      draft → new         : creator only
      new → approved|rejected : dept-head match, or approve-perm, or super_admin
      rejected → draft    : creator only
    super_admin bypasses edge check but actor rules still differentiate who triggered.
    """
    if _is_super_admin(user):
        if current == target:
            return False, "Already in that status"
        return True, ""

    allowed_targets = STATUS_TRANSITIONS.get(current, [])
    if target not in allowed_targets:
        return False, f"Transition {current.value} → {target.value} is not permitted"

    is_creator = (user.id == initiative.creator_user_id)

    # draft → new: creator only
    if current == InitiativeStatus.DRAFT and target == InitiativeStatus.NEW:
        if not is_creator:
            return False, "Only the creator may submit an initiative"
        return True, ""

    # new → approved|rejected: dept-head or approve-perm (checked in service async call)
    if current == InitiativeStatus.NEW and target in (
        InitiativeStatus.APPROVED, InitiativeStatus.REJECTED
    ):
        # Dept-head match is enough (perm check done in endpoint before calling here)
        return True, ""

    # rejected → draft: creator only
    if current == InitiativeStatus.REJECTED and target == InitiativeStatus.DRAFT:
        if not is_creator:
            return False, "Only the creator may reopen a rejected initiative"
        return True, ""

    return False, f"Transition {current.value} → {target.value} is not permitted"


async def record_status_change(
    db: AsyncSession,
    initiative: Initiative,
    target: InitiativeStatus,
    actor: User,
    reason: Optional[str] = None,
) -> InitiativeStatusChange:
    """Write InitiativeStatusChange + AuditLog, update initiative.status."""
    from_status = initiative.status

    change = InitiativeStatusChange(
        id=uuid.uuid4(),
        initiative_id=initiative.id,
        from_status=from_status,
        to_status=target,
        actor_user_id=actor.id,
        reason=reason,
        created_at=datetime.now(timezone.utc),
    )
    db.add(change)

    audit = AuditLog(
        id=uuid.uuid4(),
        entity_type="initiative",
        entity_id=str(initiative.id),
        action="status_changed",
        old_data={"status": from_status.value if from_status else None},
        new_data={"status": target.value, "reason": reason},
        user_id=actor.id,
        user_email=actor.email,
        created_at=datetime.now(timezone.utc),
    )
    db.add(audit)

    initiative.status = target
    initiative.updated_at = datetime.now(timezone.utc)

    return change


# ---------------------------------------------------------------------------
# Visibility
# ---------------------------------------------------------------------------

async def can_view(user: User, initiative: Initiative, db: AsyncSession) -> bool:
    """True if user may view this initiative (not soft-deleted)."""
    if _is_super_admin(user):
        return True
    # Creator
    if user.id == initiative.creator_user_id:
        return True
    # Dept-head of creator's dept
    if _is_dept_head_of(user, initiative):
        return True
    # Shared-with-me: department or user share
    from app.domains.initiative.models import InitiativeShare
    q = select(InitiativeShare).where(
        InitiativeShare.initiative_id == initiative.id,
    )
    result = await db.execute(q)
    shares = result.scalars().all()
    for share in shares:
        if share.target_user_id == user.id:
            return True
        if (
            share.target_department_id is not None
            and share.target_department_id == user.department_id
        ):
            return True
    return False


# ---------------------------------------------------------------------------
# KPI
# ---------------------------------------------------------------------------

async def user_kpi(user_id: UUID, db: AsyncSession) -> dict:
    """Return KPI block for a user:
      total, by_status counts, approval_rate, monthly_trend.
    """
    # Total + by status
    stmt = (
        select(Initiative.status, func.count().label("cnt"))
        .where(
            Initiative.creator_user_id == user_id,
            Initiative.deleted_at.is_(None),
        )
        .group_by(Initiative.status)
    )
    rows = (await db.execute(stmt)).all()

    by_status: dict[str, int] = {s.value: 0 for s in InitiativeStatus}
    for row in rows:
        by_status[row.status.value] = row.cnt
    total = sum(by_status.values())

    approved = by_status.get(InitiativeStatus.APPROVED.value, 0)
    rejected = by_status.get(InitiativeStatus.REJECTED.value, 0)
    denom = approved + rejected
    approval_rate = round(approved / denom, 4) if denom > 0 else 0.0

    # Monthly trend (grouped by year+month of created_at)
    trend_stmt = (
        select(
            extract("year", Initiative.created_at).label("yr"),
            extract("month", Initiative.created_at).label("mo"),
            func.count().label("cnt"),
        )
        .where(
            Initiative.creator_user_id == user_id,
            Initiative.deleted_at.is_(None),
        )
        .group_by("yr", "mo")
        .order_by("yr", "mo")
    )
    trend_rows = (await db.execute(trend_stmt)).all()
    monthly_trend = [
        {"year": int(r.yr), "month": int(r.mo), "count": r.cnt}
        for r in trend_rows
    ]

    return {
        "user_id": user_id,
        "total": total,
        "by_status": by_status,
        "approval_rate": approval_rate,
        "monthly_trend": monthly_trend,
    }
