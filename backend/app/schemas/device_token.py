from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.device_token import DevicePlatform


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
