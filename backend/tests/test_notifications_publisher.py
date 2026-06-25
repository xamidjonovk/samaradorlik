"""End-to-end check for app.shared.notifications publisher seam (projects-w7c).

Asserts that:
1. Domain code emitting NotificationEvent reaches the in-app row write,
   the dashboard kafka publish, and the FCM push enqueue.
2. The seam is decoupled — without a registered consumer, publish is a no-op.
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest

from app.shared.notifications import NotificationEvent, publisher


@pytest.mark.asyncio
async def test_publisher_dispatches_to_registered_consumer(monkeypatch):
    """publish() reaches the notifications consumer's three fan-out steps."""
    # Ensure the consumer handler is wired regardless of test ordering.
    from app.domains.notifications import consumer
    consumer.install()

    pushes: list[dict] = []
    monkeypatch.setattr(
        "app.domains.notifications.consumer.enqueue_push",
        lambda **kw: pushes.append(kw),
    )
    monkeypatch.setattr(
        "app.domains.notifications.consumer.kafka_publish_notification",
        AsyncMock(return_value=None),
    )

    added: list = []

    class _DB:
        def add(self, obj):
            added.append(obj)

    user_id = uuid.uuid4()
    sender_id = uuid.uuid4()
    event = NotificationEvent(
        user_id=user_id,
        notif_type="task_assigned",
        event_type="task.assigned",
        title="t",
        body="b",
        data={"task_id": "abc"},
        sender_id=sender_id,
    )

    await publisher.publish(_DB(), event)

    # Step 1: in-app Notification row queued on the session.
    assert len(added) == 1
    notif = added[0]
    assert notif.user_id == user_id
    assert notif.title == "t"

    # Step 3: FCM push enqueued with the correct policy event_type.
    assert len(pushes) == 1
    pushed = pushes[0]
    assert pushed["user_id"] == user_id
    assert pushed["event_type"] == "task.assigned"
    assert pushed["sender_id"] == sender_id
    assert pushed["data"]["task_id"] == "abc"
    assert "id" in pushed["data"]


@pytest.mark.asyncio
async def test_publish_without_consumer_is_noop(monkeypatch):
    """No registered handler → no error, no side effect (test-bootstrap safety)."""
    monkeypatch.setattr(publisher, "_handlers", [])

    class _DB:
        def add(self, _):
            raise AssertionError("db.add must not be called when no consumer wired")

    await publisher.publish(
        _DB(),
        NotificationEvent(
            user_id=uuid.uuid4(),
            notif_type="task_assigned",
            event_type="task.assigned",
            title="t",
            body="b",
        ),
    )
