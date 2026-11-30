"""Telegram bot worker handler tests (samaradorlik-47k.3 / TG-3).

Drives the handlers with mocked Telegram update payloads — no network. The
service layer runs for real against the DB so the handshake is verified
end-to-end from the bot's side.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, select

from app.domains.telegram import bot, service
from app.domains.telegram.models import TelegramLink, TelegramLinkStatus
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal

pytestmark = pytest.mark.asyncio

PHONE = "+998901234567"
CHAT_ID = 424242
TG_USER_ID = 998877


class FakeClient:
    """Stands in for TelegramClient — records outbound sendMessage calls."""

    def __init__(self) -> None:
        self.sent: list[tuple[int, str, dict | None]] = []

    async def send_message(self, chat_id, text, reply_markup=None):
        self.sent.append((chat_id, text, reply_markup))

    @property
    def last_text(self) -> str:
        return self.sent[-1][1]

    @property
    def last_markup(self) -> dict | None:
        return self.sent[-1][2]


@pytest.fixture
async def user():
    uid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=uid,
                username=f"tgbot_{uid.hex[:6]}",
                email=f"tgbot_{uid.hex[:6]}@t.test",
                full_name="TG Bot User",
                hashed_password="x",
                role=Role.XODIM,
                score=0,
            )
        )
        await db.commit()

    yield uid

    async with AsyncSessionLocal() as db:
        await db.execute(delete(TelegramLink).where(TelegramLink.user_id == uid))
        await db.execute(delete(User).where(User.id == uid))
        await db.commit()


@pytest.fixture(autouse=True)
def _clear_pending():
    bot._pending.clear()
    yield
    bot._pending.clear()


async def _issue(uid: uuid.UUID, phone: str = PHONE) -> TelegramLink:
    async with AsyncSessionLocal() as db:
        return await service.issue_token(db, uid, phone)


def _msg(text: str | None = None, contact: dict | None = None) -> dict:
    message: dict = {
        "chat": {"id": CHAT_ID},
        "from": {"id": TG_USER_ID},
    }
    if text is not None:
        message["text"] = text
    if contact is not None:
        message["contact"] = contact
    return {"update_id": 1, "message": message}


# ---- /start ----------------------------------------------------------------


def test_extract_token():
    assert bot._extract_token("/start abc123") == "abc123"
    assert bot._extract_token("/start") is None
    assert bot._extract_token("/start   ") is None
    assert bot._extract_token("hello") is None
    # Telegram appends the bot name in group contexts.
    assert bot._extract_token("/start@my_bot tok") == "tok"


async def test_start_with_valid_token_prompts_contact(user):
    link = await _issue(user)
    client = FakeClient()

    await bot.handle_update(client, _msg(f"/start {link.token}"))

    assert client.last_text == bot.MSG_ASK_CONTACT
    # The one-tap keyboard is what makes the contact verifiable.
    assert client.last_markup["keyboard"][0][0]["request_contact"] is True
    assert bot._pending[CHAT_ID] == link.token


async def test_start_without_token(user):
    client = FakeClient()
    await bot.handle_update(client, _msg("/start"))
    assert client.last_text == bot.MSG_NO_TOKEN
    assert CHAT_ID not in bot._pending


async def test_start_with_unknown_token(user):
    client = FakeClient()
    await bot.handle_update(client, _msg("/start bogus-token"))
    assert client.last_text == bot.MSG_INVALID


async def test_start_with_expired_token(user):
    link = await _issue(user)
    async with AsyncSessionLocal() as db:
        row = (
            await db.execute(select(TelegramLink).where(TelegramLink.id == link.id))
        ).scalar_one()
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        await db.commit()

    client = FakeClient()
    await bot.handle_update(client, _msg(f"/start {link.token}"))
    assert client.last_text == bot.MSG_EXPIRED


async def test_start_with_consumed_token(user):
    link = await _issue(user)
    async with AsyncSessionLocal() as db:
        await service.verify_and_bind(db, link.token, TG_USER_ID, PHONE)

    client = FakeClient()
    await bot.handle_update(client, _msg(f"/start {link.token}"))
    assert client.last_text == bot.MSG_USED


# ---- contact share ---------------------------------------------------------


async def test_contact_match_binds(user):
    link = await _issue(user)
    client = FakeClient()
    await bot.handle_update(client, _msg(f"/start {link.token}"))

    # Telegram reports the phone without a '+'.
    await bot.handle_update(
        client,
        _msg(contact={"phone_number": "998901234567", "user_id": TG_USER_ID}),
    )

    assert client.last_text == bot.MSG_LINKED
    assert CHAT_ID not in bot._pending

    async with AsyncSessionLocal() as db:
        u = (await db.execute(select(User).where(User.id == user))).scalar_one()
        assert u.telegram_user_id == TG_USER_ID


async def test_contact_mismatch_allows_retry(user):
    link = await _issue(user)
    client = FakeClient()
    await bot.handle_update(client, _msg(f"/start {link.token}"))

    await bot.handle_update(
        client,
        _msg(contact={"phone_number": "+998907654321", "user_id": TG_USER_ID}),
    )
    assert client.last_text == bot.MSG_MISMATCH
    # Still pending, keyboard re-offered, so the user can share the right one.
    assert bot._pending[CHAT_ID] == link.token
    assert client.last_markup["keyboard"][0][0]["request_contact"] is True

    await bot.handle_update(
        client, _msg(contact={"phone_number": PHONE, "user_id": TG_USER_ID})
    )
    assert client.last_text == bot.MSG_LINKED


async def test_contact_without_prior_start(user):
    client = FakeClient()
    await bot.handle_update(
        client, _msg(contact={"phone_number": PHONE, "user_id": TG_USER_ID})
    )
    assert client.last_text == bot.MSG_NO_TOKEN


async def test_forwarded_contact_of_another_user_rejected(user):
    link = await _issue(user)
    client = FakeClient()
    await bot.handle_update(client, _msg(f"/start {link.token}"))

    # Correct number, but the contact card belongs to someone else.
    await bot.handle_update(
        client, _msg(contact={"phone_number": PHONE, "user_id": TG_USER_ID + 1})
    )
    assert client.last_text == bot.MSG_CONTACT_NOT_OWN

    async with AsyncSessionLocal() as db:
        u = (await db.execute(select(User).where(User.id == user))).scalar_one()
        assert u.telegram_user_id is None


async def test_contact_on_expired_token(user):
    link = await _issue(user)
    client = FakeClient()
    await bot.handle_update(client, _msg(f"/start {link.token}"))

    async with AsyncSessionLocal() as db:
        row = (
            await db.execute(select(TelegramLink).where(TelegramLink.id == link.id))
        ).scalar_one()
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        await db.commit()

    await bot.handle_update(
        client, _msg(contact={"phone_number": PHONE, "user_id": TG_USER_ID})
    )
    assert client.last_text == bot.MSG_EXPIRED
    assert CHAT_ID not in bot._pending


# ---- misc ------------------------------------------------------------------


async def test_plain_text_nudges_back_to_flow(user):
    link = await _issue(user)
    client = FakeClient()
    await bot.handle_update(client, _msg(f"/start {link.token}"))

    await bot.handle_update(client, _msg("salom"))
    assert client.last_text == bot.MSG_ASK_CONTACT


async def test_plain_text_without_pending(user):
    client = FakeClient()
    await bot.handle_update(client, _msg("salom"))
    assert client.last_text == bot.MSG_NO_TOKEN


async def test_update_without_message_is_ignored(user):
    client = FakeClient()
    await bot.handle_update(client, {"update_id": 9, "callback_query": {}})
    assert client.sent == []
