"""Startups domain — service layer.

Handles permission checks, status-transition validation, AuditLog writes,
and idempotent member upsert. Keep thin — complex queries live in api.py
until complexity warrants moving them here.
"""
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete as sa_delete

from app.domains.audit.models import AuditLog
from app.domains.startups.models import (
    Startup,
    StartupMember,
    StartupStatus,
    StartupStatusChange,
    STATUS_TRANSITIONS,
)
from app.domains.startups.schemas import StartupMemberCreate
from app.domains.users.models import User
from app.shared.core.rbac import Role


# ---------------------------------------------------------------------------
# Permission helpers
# ---------------------------------------------------------------------------

def can_read(user: User, startup: Startup) -> bool:  # noqa: ARG001
    """Everyone with an active session can read startups (universal read)."""
    return True


def can_edit(user: User, startup: Startup) -> bool:
    """
    - super_admin / rahbar: always
    - bolim_boshlighi: same department
    - xodim: if they are a registered team member
    - kuzatuvchi: never
    """
    if user.role in (Role.SUPER_ADMIN, Role.RAHBAR):
        return True
    if user.role == Role.BOLIM_BOSHLIGHI:
        return startup.department_id is not None and startup.department_id == user.department_id
    if user.role == Role.XODIM:
        return any(m.user_id == user.id for m in startup.members)
    return False


def can_delete(user: User, startup: Startup) -> bool:
    """super_admin / rahbar, or bolim_boshlighi of the same department."""
    if user.role in (Role.SUPER_ADMIN, Role.RAHBAR):
        return True
    if user.role == Role.BOLIM_BOSHLIGHI:
        return startup.department_id is not None and startup.department_id == user.department_id
    return False


def can_manage_files(user: User, startup: Startup) -> bool:
    """Same as can_edit."""
    return can_edit(user, startup)


def can_manage_members(user: User, startup: Startup) -> bool:
    """super_admin / rahbar / bolim_boshlighi same-dept can manage members.
    xodim cannot add/remove others from the team."""
    if user.role in (Role.SUPER_ADMIN, Role.RAHBAR):
        return True
    if user.role == Role.BOLIM_BOSHLIGHI:
        return startup.department_id is not None and startup.department_id == user.department_id
    return False


# ---------------------------------------------------------------------------
# Status transition
# ---------------------------------------------------------------------------

def validate_transition(
    current: StartupStatus,
    target: StartupStatus,
    is_super_admin: bool = False,
) -> bool:
    """Return True if the transition is allowed.

    Forward-only by default. super_admin may move to any state for corrections.
    """
    if is_super_admin:
        return current != target
    return target in STATUS_TRANSITIONS.get(current, [])


async def record_status_change(
    db: AsyncSession,
    startup: Startup,
    target: StartupStatus,
    actor: User,
    note: Optional[str] = None,
) -> StartupStatusChange:
    """Write a StartupStatusChange row + AuditLog entry, update startup.status."""
    from_status = startup.status

    change = StartupStatusChange(
        id=uuid.uuid4(),
        startup_id=startup.id,
        from_status=from_status,
        to_status=target,
        changed_by=actor.id,
        note=note,
        created_at=datetime.now(timezone.utc),
    )
    db.add(change)

    audit = AuditLog(
        id=uuid.uuid4(),
        entity_type="startup",
        entity_id=str(startup.id),
        action="status_changed",
        old_data={"status": from_status.value if from_status else None},
        new_data={"status": target.value, "note": note},
        user_id=actor.id,
        user_email=actor.email,
        created_at=datetime.now(timezone.utc),
    )
    db.add(audit)

    startup.status = target
    startup.updated_at = datetime.now(timezone.utc)

    return change


# ---------------------------------------------------------------------------
# Member upsert
# ---------------------------------------------------------------------------

async def upsert_members(
    db: AsyncSession,
    startup: Startup,
    member_specs: list[StartupMemberCreate],
) -> list[StartupMember]:
    """Idempotent: add members that don't exist; skip duplicates.

    Does NOT remove existing members not in the spec list — use the DELETE
    endpoint for explicit removal.
    """
    existing_user_ids = {m.user_id for m in startup.members}
    added: list[StartupMember] = []

    for spec in member_specs:
        if spec.user_id in existing_user_ids:
            continue  # already a member, skip
        member = StartupMember(
            id=uuid.uuid4(),
            startup_id=startup.id,
            user_id=spec.user_id,
            role_label=spec.role_label,
            bio=spec.bio,
            created_at=datetime.now(timezone.utc),
        )
        db.add(member)
        startup.members.append(member)
        existing_user_ids.add(spec.user_id)
        added.append(member)

    return added
