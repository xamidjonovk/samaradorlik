import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class UserNotificationPrefs(Base):
    """Per-user push prefs: quiet hours window + muted event_type list.

    Layered with admin NotificationPolicy in services.push.send_to_user:
      - muted_events wins (skip send entirely, no delay)
      - quiet window unions with policy quiet — delay eta to later end-of-window

    One row per user (user_id PK). Rows auto-created on first PUT; GET returns
    defaults when row absent so the mobile Settings screen never 404s.
    """

    __tablename__ = "user_notification_prefs"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    quiet_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quiet_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    muted_events: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
