import uuid
import enum
from datetime import datetime
from typing import Optional
from sqlalchemy import String, Text, Boolean, ForeignKey, DateTime, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB

from app.db.session import Base


class NotificationType(str, enum.Enum):
    TASK_ASSIGNED = "task_assigned"
    TASK_STATUS_CHANGED = "task_status_changed"
    TASK_COMPLETED = "task_completed"
    DEADLINE_48H = "deadline_48h"
    DEADLINE_24H = "deadline_24h"
    DEADLINE_MISSED = "deadline_missed"
    BLOCKER_CREATED = "blocker_created"
    BLOCKER_RESOLVED = "blocker_resolved"
    NEW_COMMENT = "new_comment"
    WEEKLY_DIGEST = "weekly_digest"
    SCORE_CHANGED = "score_changed"
    DEADLINE_REQUEST_CREATED = "deadline_request_created"
    DEADLINE_REQUEST_APPROVED = "deadline_request_approved"
    DEADLINE_REQUEST_REJECTED = "deadline_request_rejected"
    REPORT_READY = "report_ready"
    MANUAL_BROADCAST = "manual.broadcast"


class NotificationChannel(str, enum.Enum):
    IN_APP = "in_app"
    PUSH = "push"
    EMAIL = "email"
    SMS = "sms"


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    type: Mapped[NotificationType] = mapped_column(SAEnum(NotificationType), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)

    # Extra context (task_id, blocker_id, etc.)
    data: Mapped[dict] = mapped_column(JSONB, default=dict)

    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    channel: Mapped[NotificationChannel] = mapped_column(SAEnum(NotificationChannel), default=NotificationChannel.IN_APP)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    user: Mapped["User"] = relationship("User", back_populates="notifications")


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    event_type: Mapped[NotificationType] = mapped_column(SAEnum(NotificationType), primary_key=True)
    channel: Mapped[NotificationChannel] = mapped_column(SAEnum(NotificationChannel), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    # Note: DEADLINE_MISSED cannot be disabled (enforced in service layer)
