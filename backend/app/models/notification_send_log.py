import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class NotificationSendSource(str, enum.Enum):
    MANUAL = "manual"
    SYSTEM = "system"
    SCHEDULED = "scheduled"


class NotificationSendOutcome(str, enum.Enum):
    SENT = "sent"
    PARTIAL = "partial"
    FAILED = "failed"
    SKIPPED = "skipped"
    NO_DEVICES = "no_devices"


class NotificationSendLog(Base):
    """One row per send_to_user call.

    Captures sender, recipient, token-level outcomes (success/failed/revoked),
    and skip reason (policy_disabled, user_muted, quiet_hours, no_devices,
    fcm_not_configured) for super_admin monitoring + abuse detection.
    """
    __tablename__ = "notification_send_log"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source: Mapped[NotificationSendSource] = mapped_column(
        SAEnum(
            NotificationSendSource,
            name="notificationsendsource",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=NotificationSendSource.SYSTEM,
        index=True,
    )
    sender_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    recipient_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    recipient_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    success_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    revoked_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    outcome: Mapped[NotificationSendOutcome] = mapped_column(
        SAEnum(
            NotificationSendOutcome,
            name="notificationsendoutcome",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        index=True,
    )
    skip_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    delayed_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_summary: Mapped[str | None] = mapped_column(String(512), nullable=True)
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
