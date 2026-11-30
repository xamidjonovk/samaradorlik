"""End-to-end check for app.shared.audit publisher seam (projects-1f0).

Asserts that:
1. Domain code emitting AuditEvent reaches the AuditLog row writer with all
   fields propagated.
2. The seam is decoupled — without a registered consumer, publish is a no-op.
"""
from __future__ import annotations

import uuid

import pytest

from app.shared.audit import AuditEvent, publisher


@pytest.mark.asyncio
async def test_publisher_dispatches_to_registered_consumer():
    """publish() materializes an AuditEvent into an AuditLog row on the session."""
    # Ensure the consumer handler is wired regardless of test ordering.
    from app.domains.audit import consumer
    consumer.install()

    added: list = []

    class _DB:
        def add(self, obj):
            added.append(obj)

    actor_id = uuid.uuid4()
    event = AuditEvent(
        entity_type="task",
        entity_id="abc",
        action="dependency_unlocked",
        old_data={"status": "LOCKED"},
        new_data={"status": "ASSIGNED", "trigger": "parent_completed"},
        user_id=actor_id,
    )

    await publisher.publish(_DB(), event)

    assert len(added) == 1
    row = added[0]
    assert row.entity_type == "task"
    assert row.entity_id == "abc"
    assert row.action == "dependency_unlocked"
    assert row.old_data == {"status": "LOCKED"}
    assert row.new_data == {"status": "ASSIGNED", "trigger": "parent_completed"}
    assert row.user_id == actor_id


@pytest.mark.asyncio
async def test_publish_without_consumer_is_noop(monkeypatch):
    """No registered handler → no error, no side effect (test-bootstrap safety)."""
    monkeypatch.setattr(publisher, "_handlers", [])

    class _DB:
        def add(self, _):
            raise AssertionError("db.add must not be called when no consumer wired")

    await publisher.publish(
        _DB(),
        AuditEvent(
            entity_type="task",
            entity_id="abc",
            action="dependency_unlocked",
        ),
    )
