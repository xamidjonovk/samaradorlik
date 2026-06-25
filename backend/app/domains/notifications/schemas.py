"""Notifications bounded context — Pydantic schemas."""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domains.notifications.models import (
    DevicePlatform,
    IOSInterruptionLevel,
    NotificationChannel,
    NotificationSendOutcome,
    NotificationSendSource,
    NotificationType,
    PushPriority,
)


# ---- in-app notifications --------------------------------------------------


class NotificationOut(BaseModel):
    id: UUID
    user_id: UUID
    type: NotificationType
    title: str
    body: str
    data: dict = {}
    is_read: bool
    read_at: Optional[datetime] = None
    channel: NotificationChannel
    created_at: datetime

    model_config = {"from_attributes": True}


class NotificationListOut(BaseModel):
    items: List[NotificationOut]
    total: int
    unread: int
    page: int
    page_size: int


class AdminNotificationOut(BaseModel):
    id: UUID
    user_id: UUID
    user_full_name: str
    user_email: str
    type: NotificationType
    title: str
    body: str
    is_read: bool
    read_at: Optional[datetime] = None
    channel: NotificationChannel
    created_at: datetime

    model_config = {"from_attributes": True}


class AdminNotificationListOut(BaseModel):
    items: List[AdminNotificationOut]
    total: int
    read: int
    unread: int
    page: int
    page_size: int


class PreferenceOut(BaseModel):
    event_type: NotificationType
    channel: NotificationChannel
    enabled: bool

    model_config = {"from_attributes": True}


class PreferenceUpdate(BaseModel):
    event_type: NotificationType
    channel: NotificationChannel
    enabled: bool


# ---- admin push policy -----------------------------------------------------


class NotificationPolicyOut(BaseModel):
    event_type: str
    enabled: bool
    priority: PushPriority
    ttl_seconds: int
    android_channel_id: Optional[str]
    ios_interruption_level: IOSInterruptionLevel
    require_biometric_unlock: bool
    quiet_hours_start: Optional[int]
    quiet_hours_end: Optional[int]
    quiet_hours_respect: bool
    updated_at: Optional[datetime] = None
    last_modified_by_email: Optional[str] = None

    model_config = {"from_attributes": True}


class NotificationPolicyUpdate(BaseModel):
    """Full replacement (upsert). All fields required except nullable columns."""
    enabled: bool = True
    priority: PushPriority = PushPriority.NORMAL
    ttl_seconds: int = Field(default=86400, ge=0, le=2419200)  # 0..28d
    android_channel_id: Optional[str] = Field(default=None, max_length=64)
    ios_interruption_level: IOSInterruptionLevel = IOSInterruptionLevel.ACTIVE
    require_biometric_unlock: bool = False
    quiet_hours_start: Optional[int] = Field(default=None, ge=0, le=23)
    quiet_hours_end: Optional[int] = Field(default=None, ge=0, le=23)
    quiet_hours_respect: bool = True

    @model_validator(mode="after")
    def _quiet_hours_pair(self):
        if (self.quiet_hours_start is None) != (self.quiet_hours_end is None):
            raise ValueError(
                "quiet_hours_start and quiet_hours_end must both be set or both null"
            )
        return self


# ---- mobile FCM device tokens ---------------------------------------------


class DeviceTokenRegister(BaseModel):
    platform: DevicePlatform
    fcm_token: str = Field(min_length=1, max_length=512)
    app_version: Optional[str] = Field(default=None, max_length=32)


class DeviceTokenHeartbeat(BaseModel):
    app_version: Optional[str] = Field(default=None, max_length=32)


class DeviceTokenOut(BaseModel):
    id: UUID
    user_id: UUID
    platform: DevicePlatform
    fcm_token: str
    app_version: Optional[str] = None
    last_seen_at: datetime
    revoked_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ---- per-user push prefs ---------------------------------------------------


class UserNotificationPrefsOut(BaseModel):
    quiet_start: int | None = None
    quiet_end: int | None = None
    muted_events: list[str] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class UserNotificationPrefsUpdate(BaseModel):
    quiet_start: int | None = None
    quiet_end: int | None = None
    muted_events: list[str] = Field(default_factory=list)

    @field_validator("quiet_start", "quiet_end")
    @classmethod
    def _hour_range(cls, v: int | None) -> int | None:
        if v is None:
            return v
        if not 0 <= v <= 23:
            raise ValueError("hour must be 0..23")
        return v

    @field_validator("muted_events")
    @classmethod
    def _dedupe_and_trim(cls, v: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for ev in v:
            ev = (ev or "").strip()
            if not ev or ev in seen:
                continue
            if len(ev) > 64:
                raise ValueError("event_type too long")
            seen.add(ev)
            out.append(ev)
        return out


# ---- FCM send audit log ----------------------------------------------------


class NotificationSendLogOut(BaseModel):
    id: UUID
    event_type: str
    source: NotificationSendSource
    sender_id: Optional[UUID] = None
    sender_email: Optional[str] = None
    sender_full_name: Optional[str] = None
    recipient_user_id: Optional[UUID] = None
    recipient_email: Optional[str] = None
    recipient_full_name: Optional[str] = None
    recipient_count: int
    success_count: int
    failed_count: int
    revoked_count: int
    outcome: NotificationSendOutcome
    skip_reason: Optional[str] = None
    delayed_seconds: Optional[int] = None
    error_summary: Optional[str] = None
    triggered_at: datetime

    model_config = {"from_attributes": True}


class NotificationSendLogListOut(BaseModel):
    items: List[NotificationSendLogOut]
    total: int
    page: int
    page_size: int


class EventTypeBreakdown(BaseModel):
    event_type: str
    sends: int
    success: int
    failed: int
    revoked: int


class NotificationSendMetricsOut(BaseModel):
    window_hours: int
    total_sends: int
    delivered: int  # outcome in (sent, partial)
    failed: int  # outcome=failed
    skipped: int  # outcome=skipped
    no_devices: int  # outcome=no_devices
    quiet_hours_skips: int
    revoked_tokens: int
    failure_rate: float  # failed / total_sends (excluding skipped/no_devices)
    revoked_token_rate: float  # revoked / sum(recipient_count)
    top_failing_events: List[EventTypeBreakdown]
    recent_failures: List[NotificationSendLogOut]
