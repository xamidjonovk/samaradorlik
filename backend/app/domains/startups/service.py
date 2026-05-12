"""Startups domain — service layer.

Startup module is decoupled from users table. No user FKs stored in startup rows.
Auth (get_current_user) is still required on write endpoints for RBAC — but the
actor's identity is NOT persisted into startup columns.

Permission rules (mirrors frontend permissions.ts):
  write: super_admin, rahbar, bolim_boshlighi
  read:  any authenticated user
"""
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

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


def can_edit(user: User, startup: Startup) -> bool:  # noqa: ARG001
    """super_admin / rahbar / bolim_boshlighi may write; everyone else is read-only."""
    return user.role in (Role.SUPER_ADMIN, Role.RAHBAR, Role.BOLIM_BOSHLIGHI)


def can_delete(user: User, startup: Startup) -> bool:  # noqa: ARG001
    """Same as can_edit — no creator-ownership branch."""
    return user.role in (Role.SUPER_ADMIN, Role.RAHBAR, Role.BOLIM_BOSHLIGHI)


def can_manage_files(user: User, startup: Startup) -> bool:
    """Same as can_edit."""
    return can_edit(user, startup)


def can_manage_members(user: User, startup: Startup) -> bool:
    """Same as can_edit."""
    return can_edit(user, startup)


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
    """Add members from spec. No dedup check — duplicate names are allowed.

    Does NOT remove existing members not in the spec list — use the DELETE
    endpoint for explicit removal.
    """
    added: list[StartupMember] = []

    for spec in member_specs:
        member = StartupMember(
            id=uuid.uuid4(),
            startup_id=startup.id,
            name=spec.name,
            role_label=spec.role_label,
            bio=spec.bio,
            created_at=datetime.now(timezone.utc),
        )
        db.add(member)
        startup.members.append(member)
        added.append(member)

    return added
