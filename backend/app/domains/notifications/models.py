"""Notifications bounded context — ORM models.

Consolidates per-user notifications, channel preferences, FCM device tokens,
admin push policy, per-user quiet-hours/mute prefs, and the FCM send audit log.
"""
import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.session import Base


# ---- in-app notifications --------------------------------------------------


class NotificationType(str, enum.Enum):
    TASK_ASSIGNED = "task_assigned"
    TASK_STATUS_CHANGED = "task_status_changed"
    TASK_COMPLETED = "task_completed"
    TASK_CANCELLED = "task_cancelled"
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
    TASK_ESCALATED = "task_escalated"
    TASK_REASSIGNMENT_LOCKED = "task_reassignment_locked"
    APPROVAL_REJECTED = "approval_rejected"
    APPROVAL_LEVEL_DECIDED = "approval_level_decided"
    DEPENDENT_CANCELLED = "dependent_cancelled"
    AUTO_BLOCKER = "auto_blocker"
    TASK_RESPONSE_CREATED = "task_response_created"
    # task-flow review gate: a creation path assigned only the allowed subset and
    # flagged the task for a REVIEWER to resolve the rejected assignees.
    TASK_NEEDS_REVIEW = "task_needs_review"
    # samaradorlik-6fo: Gemini judged a submitted response irrelevant to its
    # task; the executor is asked to add detail and resubmit.
    RESPONSE_IRRELEVANT = "response_irrelevant"
    # samaradorlik-hpj: review wizard + effort-estimate watchdog.
    # REQUESTED — fill in the wizard (sent at assignment, re-nagged until done).
    # AT_RISK_UNSTARTED — remaining time no longer covers the estimate: start now.
    # ESTIMATE_EXCEEDS_DEADLINE — impossible plan caught at review time.
    TASK_REVIEW_REQUESTED = "task_review_requested"
    TASK_AT_RISK_UNSTARTED = "task_at_risk_unstarted"
    TASK_ESTIMATE_EXCEEDS_DEADLINE = "task_estimate_exceeds_deadline"
    # Dashboardga fayllar: the assignee is re-nagged every period until an
    # approved summary exists for the current cycle.
    DASHBOARD_ITEM_DUE = "dashboard_item_due"
    # Muammoli vaziyatlar: every event targets one resolved user id. The
    # domain never turns a person request into a department/all-staff send.
    PROBLEM_INFORMATION_REQUESTED = "problem_information_requested"
    PROBLEM_SENT_TO_LEADER = "problem_sent_to_leader"
    PROBLEM_MESSAGE = "problem_message"
    PROBLEM_ESCALATED = "problem_escalated"
    PROBLEM_RESOLVED = "problem_resolved"
    PROBLEM_REQUEST_REMINDER = "problem_request_reminder"
    AI_COMMAND_MESSAGE = "ai_command_message"
    AI_COMMAND_INFORMATION_REQUEST = "ai_command_information_request"


class NotificationChannel(str, enum.Enum):
    IN_APP = "in_app"
    PUSH = "push"
    EMAIL = "email"
    SMS = "sms"
    # samaradorlik-0z6.1: Telegram delivery for users who completed the phase-1
    # linking handshake. Unlinked users are skipped by the sender, not errored.
    TELEGRAM = "telegram"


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


# ---- admin push policy -----------------------------------------------------


class PushPriority(str, enum.Enum):
    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"


class IOSInterruptionLevel(str, enum.Enum):
    ACTIVE = "active"
    PASSIVE = "passive"
    TIME_SENSITIVE = "time_sensitive"
    CRITICAL = "critical"


class NotificationPolicy(Base):
    """Admin-tunable push delivery policy per event_type.

    event_type is a free-form dotted string (task.assigned, blocker.created,
    deadline_request.submitted, kpi.weekly, etc) to allow new events without
    schema migrations.
    """
    __tablename__ = "notification_policy"

    event_type: Mapped[str] = mapped_column(String(64), primary_key=True)

    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    priority: Mapped[PushPriority] = mapped_column(
        SAEnum(PushPriority, name="pushpriority", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=PushPriority.NORMAL,
    )
    ttl_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=86400)
    android_channel_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ios_interruption_level: Mapped[IOSInterruptionLevel] = mapped_column(
        SAEnum(
            IOSInterruptionLevel,
            name="iosinterruptionlevel",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=IOSInterruptionLevel.ACTIVE,
    )
    require_biometric_unlock: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    quiet_hours_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quiet_hours_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quiet_hours_respect: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


# ---- mobile FCM device tokens ---------------------------------------------


class DevicePlatform(str, enum.Enum):
    IOS = "ios"
    ANDROID = "android"


class DeviceToken(Base):
    """Mobile FCM device token registry (projects-5mu).

    Mobile-only: web push uses `user_devices`. Soft-delete via revoked_at so
    FCM sender can skip without row churn.
    """
    __tablename__ = "device_tokens"
    __table_args__ = (
        UniqueConstraint("fcm_token", name="uq_device_tokens_fcm_token"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    platform: Mapped[DevicePlatform] = mapped_column(
        SAEnum(DevicePlatform, name="deviceplatform", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )
    fcm_token: Mapped[str] = mapped_column(String(512), nullable=False)
    app_version: Mapped[str | None] = mapped_column(String(32), nullable=True)

    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship("User")


# ---- per-user push prefs ---------------------------------------------------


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


# ---- FCM send audit log ----------------------------------------------------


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
