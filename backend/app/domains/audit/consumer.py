"""Bridge from app.shared.audit.publisher into the AuditLog table.

Registered at audit package import — `app.main` imports
`app.domains.audit.api`, which triggers __init__ and installs this
handler before the first request handler runs.
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.models import AuditLog
from app.shared.audit import publisher
from app.shared.audit.events import AuditEvent


async def _handle(db: AsyncSession, event: AuditEvent) -> None:
    """Materialize an AuditEvent into an append-only AuditLog row.

    The row is queued on the caller's session so it commits inside the
    request's outer transaction, matching prior inline `db.add(AuditLog(...))`
    semantics.
    """
    db.add(
        AuditLog(
            entity_type=event.entity_type,
            entity_id=event.entity_id,
            action=event.action,
            old_data=event.old_data,
            new_data=event.new_data,
            user_id=event.user_id,
            user_email=event.user_email,
            ip_address=event.ip_address,
        )
    )


def install() -> None:
    """Register the AuditLog row writer with the shared publisher."""
    publisher.register_handler(_handle)
