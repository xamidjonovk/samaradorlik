"""In-process notification publisher seam.

Domains emit a NotificationEvent via publisher.publish; the notifications
domain registers a consumer at startup that applies policy and fans out to
channels (in-app row, dashboard kafka, FCM push). Keeps app.shared free of
app.domains imports while letting any aggregate raise notifications.
"""
from app.shared.notifications import publisher
from app.shared.notifications.events import NotificationEvent
from app.shared.notifications.query import (
    SendLogRow,
    latest_send_log_per_user,
)

__all__ = [
    "NotificationEvent",
    "SendLogRow",
    "latest_send_log_per_user",
    "publisher",
]
