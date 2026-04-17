from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
from uuid import UUID

from app.models.notification import NotificationType, NotificationChannel


class NotificationOut(BaseModel):
    id: UUID
    user_id: UUID
    type: NotificationType
    title: str
    body: str
    data: dict = {}
    is_read: bool
    channel: NotificationChannel
    created_at: datetime

    model_config = {"from_attributes": True}


class NotificationListOut(BaseModel):
    items: List[NotificationOut]
    total: int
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
