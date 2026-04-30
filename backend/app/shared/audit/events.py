"""Typed contract emitted by domains, consumed by the audit fan-out."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class AuditEvent:
    """Domain-emitted audit-trail request.

    Fields mirror app.domains.audit.models.AuditLog so the consumer can
    materialize a row directly. user_id is optional for system-driven actions
    (auto-blockers, dependency unlocks triggered by background jobs).
    """

    entity_type: str
    entity_id: str
    action: str
    user_id: UUID | None = None
    old_data: dict[str, Any] | None = None
    new_data: dict[str, Any] | None = None
    user_email: str | None = None
    ip_address: str | None = None
