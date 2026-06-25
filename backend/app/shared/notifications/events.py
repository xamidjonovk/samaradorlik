"""Typed contract emitted by domains, consumed by notifications fan-out."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class NotificationEvent:
    """Domain-emitted notification request.

    Fields use plain strings for cross-domain enum values so app.shared stays
    independent of app.domains.notifications:

    notif_type: NotificationType.value (e.g. "task_assigned")
    event_type: NotificationPolicy key  (e.g. "task.assigned")
    source:     NotificationSendSource.value (default "system")
    """

    user_id: UUID
    notif_type: str
    event_type: str
    title: str
    body: str
    data: dict[str, Any] = field(default_factory=dict)
    sender_id: UUID | None = None
    source: str = "system"
