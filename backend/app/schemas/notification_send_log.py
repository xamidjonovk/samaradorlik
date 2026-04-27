from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel

from app.models.notification_send_log import (
    NotificationSendOutcome,
    NotificationSendSource,
)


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
