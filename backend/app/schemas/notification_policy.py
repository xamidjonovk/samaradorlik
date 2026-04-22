from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, model_validator

from app.models.notification_policy import IOSInterruptionLevel, PushPriority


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
