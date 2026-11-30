"""Bridge from app.shared.notifications.publisher into the FCM stack.

Registered at notifications package import — `app.main` already imports
`app.domains.notifications.api`, which triggers __init__ and installs this
handler before the first request handler runs.
"""
from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.notifications.models import (
    Notification,
    NotificationChannel,
    NotificationSendSource,
    NotificationType,
)
from app.domains.notifications.service import enqueue_push
from app.shared.kafka.producer import publish_notification as kafka_publish_notification
from app.shared.notifications import publisher
from app.shared.notifications.events import NotificationEvent


async def _handle(db: AsyncSession, event: NotificationEvent) -> None:
    """Materialize a NotificationEvent into the three legacy fan-out steps:

    1. in-app Notification row (committed by the request's outer transaction)
    2. dashboard kafka publish (best-effort, errors swallowed in producer)
    3. FCM push via Celery (fire-and-forget)

    The notification row UUID is threaded into FCM data so the Android
    client can dedupe push receive vs in-app fetch (matches prior inline
    behavior in tasks.api / blockers.api / tasks.dependencies).
    """
    # Some domain workflows deliberately use the existing Telegram bot as
    # their only channel. The Telegram consumer still receives the same event;
    # this handler simply avoids materialising in-app/FCM/Kafka copies.
    if (event.data or {}).get("telegram_only"):
        return

    notif_id = uuid.uuid4()
    db.add(
        Notification(
            id=notif_id,
            user_id=event.user_id,
            type=NotificationType(event.notif_type),
            title=event.title,
            body=event.body,
            data=dict(event.data),
            channel=NotificationChannel.IN_APP,
        )
    )
    await kafka_publish_notification(
        user_id=str(event.user_id),
        notif_type=event.notif_type,
        title=event.title,
        body=event.body,
        data=dict(event.data),
        channels=["push", "in_app"],
    )
    enqueue_push(
        user_id=event.user_id,
        event_type=event.event_type,
        title=event.title,
        body=event.body,
        data={**event.data, "id": str(notif_id)},
        source=NotificationSendSource(event.source),
        sender_id=event.sender_id,
        # The telegram domain subscribes to this same publisher, so this event
        # is already on its way to the chat; the push task must not send a
        # second copy.
        telegram_mirrored=True,
    )


def install() -> None:
    """Register the in-app + push fan-out handler with the shared publisher."""
    publisher.register_handler(_handle)
