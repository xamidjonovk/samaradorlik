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
