"""Telegram user resolution + TELEGRAM channel sender (samaradorlik-0z6.1).

Resolution runs for real against the DB. The sender's outbound HTTP call is
patched — everything else (policy, mutes, quiet hours, link lookup) executes
as it would in production.
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete

import app.shared.db.registry  # noqa: F401 — configure all ORM mappers
from app.domains.notifications.models import (
    NotificationChannel,
    NotificationPolicy,
    UserNotificationPrefs,
)
from app.domains.telegram import sender
from app.domains.telegram.identity import (
    NotLinked,
    find_telegram_user,
    resolve_telegram_user,
)
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal

pytestmark = pytest.mark.asyncio

EVENT = "task.assigned"


async def _mk_user(*, telegram_user_id: int | None = None, active: bool = True) -> uuid.UUID:
    uid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=uid,
                username=f"tgid_{uid.hex[:6]}",
                email=f"tgid_{uid.hex[:6]}@t.test",
                full_name="TG Identity User",
                hashed_password="x",
                role=Role.XODIM,
                score=0,
                is_active=active,
                telegram_user_id=telegram_user_id,
            )
        )
        await db.commit()
    return uid


@pytest.fixture
async def created_users():
    ids: list[uuid.UUID] = []
    yield ids
    async with AsyncSessionLocal() as db:
        for uid in ids:
            await db.execute(
                delete(UserNotificationPrefs).where(UserNotificationPrefs.user_id == uid)
            )
            await db.execute(delete(User).where(User.id == uid))
        await db.commit()


@pytest.fixture
def sent(monkeypatch):
    """Capture outbound sendMessage payloads instead of hitting the Bot API."""
    calls: list[tuple[int, str, dict | None]] = []

    async def _fake_post(chat_id, text, reply_markup):
        calls.append((chat_id, text, reply_markup))

    monkeypatch.setattr(sender, "_post_message", _fake_post)
    monkeypatch.setattr(sender.settings, "TELEGRAM_BOT_TOKEN", "test-token")
    return calls


# ---- resolution ------------------------------------------------------------


async def test_resolve_linked_user(created_users):
    tg_id = 500001
    uid = await _mk_user(telegram_user_id=tg_id)
    created_users.append(uid)

    async with AsyncSessionLocal() as db:
        user = await resolve_telegram_user(db, tg_id)
    assert user.id == uid


async def test_resolve_unlinked_raises(created_users):
    async with AsyncSessionLocal() as db:
        with pytest.raises(NotLinked):
            await resolve_telegram_user(db, 500002)


async def test_resolve_skips_deactivated_user(created_users):
    """Losing web access must also revoke the Telegram surface."""
    tg_id = 500003
    uid = await _mk_user(telegram_user_id=tg_id, active=False)
    created_users.append(uid)

    async with AsyncSessionLocal() as db:
        with pytest.raises(NotLinked):
            await resolve_telegram_user(db, tg_id)


async def test_find_returns_none_when_unlinked(created_users):
    async with AsyncSessionLocal() as db:
        assert await find_telegram_user(db, 500004) is None


# ---- channel enum ----------------------------------------------------------


def test_telegram_channel_exists():
    assert NotificationChannel.TELEGRAM.value == "telegram"


# ---- sender ----------------------------------------------------------------


async def test_sender_delivers_to_linked_user(created_users, sent):
    tg_id = 500010
    uid = await _mk_user(telegram_user_id=tg_id)
    created_users.append(uid)

    async with AsyncSessionLocal() as db:
        res = await sender.send_to_user(
            db, user_id=uid, event_type=EVENT, title="Yangi topshiriq", body="Batafsil"
        )

    assert res == {"skipped": False, "sent": True}
    chat_id, text, _ = sent[0]
    assert chat_id == tg_id
    assert "Yangi topshiriq" in text and "Batafsil" in text


async def test_sender_skips_unlinked_user(created_users, sent):
    uid = await _mk_user(telegram_user_id=None)
    created_users.append(uid)

    async with AsyncSessionLocal() as db:
        res = await sender.send_to_user(
            db, user_id=uid, event_type=EVENT, title="T", body="B"
        )

    assert res["skipped"] is True and res["reason"] == "not_linked"
    assert sent == []


async def test_sender_respects_quiet_hours(created_users, sent, monkeypatch):
    tg_id = 500011
    uid = await _mk_user(telegram_user_id=tg_id)
    created_users.append(uid)

    async with AsyncSessionLocal() as db:
        db.add(UserNotificationPrefs(user_id=uid, quiet_start=0, quiet_end=23))
        await db.commit()

    # Pin "now" inside the window rather than depending on wall-clock time.
    monkeypatch.setattr(
        sender, "collect_quiet_delays", lambda now, policy, prefs: [object()]
    )

    async with AsyncSessionLocal() as db:
        res = await sender.send_to_user(
            db, user_id=uid, event_type=EVENT, title="T", body="B"
        )

    assert res["skipped"] is True and res["reason"] == "quiet_hours"
    assert sent == []


async def test_sender_quiet_hours_bypass(created_users, sent, monkeypatch):
    tg_id = 500012
    uid = await _mk_user(telegram_user_id=tg_id)
    created_users.append(uid)

    monkeypatch.setattr(
        sender, "collect_quiet_delays", lambda now, policy, prefs: [object()]
    )

    async with AsyncSessionLocal() as db:
        res = await sender.send_to_user(
            db,
            user_id=uid,
            event_type=EVENT,
            title="T",
            body="B",
            skip_quiet_hours=True,
        )

    assert res == {"skipped": False, "sent": True}
    assert len(sent) == 1


async def test_sender_respects_user_mute(created_users, sent):
    tg_id = 500013
    uid = await _mk_user(telegram_user_id=tg_id)
    created_users.append(uid)

    async with AsyncSessionLocal() as db:
        db.add(UserNotificationPrefs(user_id=uid, muted_events=[EVENT]))
        await db.commit()

    async with AsyncSessionLocal() as db:
        res = await sender.send_to_user(
            db, user_id=uid, event_type=EVENT, title="T", body="B"
        )

    assert res["skipped"] is True and res["reason"] == "user_muted"
    assert sent == []


async def test_sender_skips_when_token_missing(created_users, monkeypatch):
    tg_id = 500014
    uid = await _mk_user(telegram_user_id=tg_id)
    created_users.append(uid)

    monkeypatch.setattr(sender.settings, "TELEGRAM_BOT_TOKEN", "")

    async with AsyncSessionLocal() as db:
        res = await sender.send_to_user(
            db, user_id=uid, event_type=EVENT, title="T", body="B"
        )

    assert res["skipped"] is True and res["reason"] == "telegram_not_configured"


async def test_sender_swallows_delivery_failure(created_users, monkeypatch):
    """A Bot API outage must not propagate into the caller's transaction."""
    tg_id = 500015
    uid = await _mk_user(telegram_user_id=tg_id)
    created_users.append(uid)

    async def _boom(chat_id, text, reply_markup):
        raise RuntimeError("bot api down")

    monkeypatch.setattr(sender, "_post_message", _boom)
    monkeypatch.setattr(sender.settings, "TELEGRAM_BOT_TOKEN", "test-token")

    async with AsyncSessionLocal() as db:
        res = await sender.send_to_user(
            db, user_id=uid, event_type=EVENT, title="T", body="B"
        )

    assert res["sent"] is False and "bot api down" in res["error"]


async def test_sender_truncates_long_body(created_users, sent):
    tg_id = 500016
    uid = await _mk_user(telegram_user_id=tg_id)
    created_users.append(uid)

    async with AsyncSessionLocal() as db:
        res = await sender.send_to_user(
            db, user_id=uid, event_type=EVENT, title="T", body="x" * 6000
        )

    assert res["sent"] is True
    assert len(sent[0][1]) <= sender.MAX_MESSAGE_CHARS


async def test_sender_skips_disabled_policy(created_users, sent):
    tg_id = 500017
    uid = await _mk_user(telegram_user_id=tg_id)
    created_users.append(uid)
    event = f"tg.test.disabled.{uuid.uuid4().hex[:8]}"

    async with AsyncSessionLocal() as db:
        db.add(NotificationPolicy(event_type=event, enabled=False))
        await db.commit()

    try:
        async with AsyncSessionLocal() as db:
            res = await sender.send_to_user(
                db, user_id=uid, event_type=event, title="T", body="B"
            )
        assert res["skipped"] is True and res["reason"] == "policy_disabled"
        assert sent == []
    finally:
        async with AsyncSessionLocal() as db:
            await db.execute(
                delete(NotificationPolicy).where(NotificationPolicy.event_type == event)
            )
            await db.commit()
