"""Telegram voice → task via the VO pipeline (samaradorlik-0z6.3 / TGP2-3).

The VO pipeline itself is covered by the virtual-office tests; what matters
here is that the bot hands audio to *that* pipeline behind the *same*
permission gate, and refuses users who lack it. Gemini STT and MinIO are
stubbed — the assertion is on which pipeline entry point got called and with
what, not on transcription quality.
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import delete, select

import app.shared.db.registry  # noqa: F401 — configure all ORM mappers
from app.domains.telegram import bot, voice_tasks
from app.domains.users.models import User
from app.domains.virtual_office.models import VoSession
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal

pytestmark = pytest.mark.asyncio

CHAT_ID = 772002
TG_MANAGER = 881001
TG_WORKER = 881002


class FakeClient:
    def __init__(self, file_bytes: bytes = b"ogg-bytes") -> None:
        self.sent: list[tuple[int, str, dict | None]] = []
        self.file_bytes = file_bytes

    async def send_message(self, chat_id, text, reply_markup=None):
        self.sent.append((chat_id, text, reply_markup))

    async def get_file_path(self, file_id):
        return f"voice/{file_id}.ogg"

    async def download_file(self, file_path):
        return self.file_bytes

    @property
    def last_text(self) -> str:
        return self.sent[-1][1]


@pytest.fixture(autouse=True)
def _clear_state():
    bot._pending.clear()
    bot._awaiting_response.clear()
    bot._awaiting_reject.clear()
    yield
    bot._pending.clear()
    bot._awaiting_response.clear()
    bot._awaiting_reject.clear()


@pytest.fixture(autouse=True)
def _stub_storage(monkeypatch):
    monkeypatch.setattr(voice_tasks, "put_object", lambda key, data, content_type: None)


@pytest.fixture
async def users():
    """A RAHBAR (holds VIRTUAL_OFFICE_MANAGE) and a XODIM (does not)."""
    manager_id, worker_id = uuid.uuid4(), uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(
                id=manager_id, username=f"vo_m_{manager_id.hex[:6]}",
                email=f"vo_m_{manager_id.hex[:6]}@t.test", full_name="VoManager",
                hashed_password="x", role=Role.RAHBAR, score=0,
                is_active=True, level=1, telegram_user_id=TG_MANAGER,
            ),
            User(
                id=worker_id, username=f"vo_w_{worker_id.hex[:6]}",
                email=f"vo_w_{worker_id.hex[:6]}@t.test", full_name="VoWorker",
                hashed_password="x", role=Role.XODIM, score=0,
                is_active=True, level=2, telegram_user_id=TG_WORKER,
            ),
        ])
        await db.commit()

    yield {"manager": manager_id, "worker": worker_id}

    async with AsyncSessionLocal() as db:
        await db.execute(
            delete(VoSession).where(VoSession.creator_id.in_([manager_id, worker_id]))
        )
        await db.execute(delete(User).where(User.id.in_([manager_id, worker_id])))
        await db.commit()


def _voice_msg(tg_user: int, file_size: int = 2048) -> dict:
    return {
        "update_id": 3,
        "message": {
            "chat": {"id": CHAT_ID},
            "from": {"id": tg_user},
            "voice": {
                "file_id": "voice1",
                "mime_type": "audio/ogg",
                "file_size": file_size,
            },
        },
    }


async def test_voice_starts_vo_pipeline(users, monkeypatch):
    """Audio must reach virtual_office.service.run_audio — no parallel pipeline."""
    spawned: list[tuple] = []
    monkeypatch.setattr(
        "app.domains.virtual_office.membership.assignable_members",
        AsyncMock(return_value=[object()]),
    )
    monkeypatch.setattr(
        "app.domains.virtual_office.service.run_audio",
        lambda sess_id, creator_id, audio, mime: spawned.append(
            (sess_id, creator_id, audio, mime)
        ),
    )
    monkeypatch.setattr("app.domains.virtual_office.service.spawn", lambda coro: None)

    client = FakeClient(file_bytes=b"real-audio")
    await bot.handle_update(client, _voice_msg(TG_MANAGER))

    assert client.last_text == bot.MSG_VOICE_ACCEPTED
    assert len(spawned) == 1
    _, creator_id, audio, mime = spawned[0]
    assert creator_id == users["manager"]
    assert audio == b"real-audio"
    assert mime == "audio/ogg"

    # The session row the web flow would also have created.
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(VoSession).where(VoSession.creator_id == users["manager"])
            )
        ).scalars().all()
    assert len(rows) == 1 and rows[0].source_type == "audio"


async def test_voice_denied_without_manage_permission(users, monkeypatch):
    started: list = []
    monkeypatch.setattr(
        voice_tasks, "start_session",
        AsyncMock(side_effect=lambda *a, **kw: started.append(1)),
    )

    client = FakeClient()
    await bot.handle_update(client, _voice_msg(TG_WORKER))

    assert client.last_text == bot.MSG_VOICE_FORBIDDEN
    assert started == []


async def test_voice_from_unlinked_user_prompts_link(users):
    client = FakeClient()
    await bot.handle_update(client, _voice_msg(999998))
    assert client.last_text == bot.MSG_NOT_LINKED


async def test_oversize_voice_rejected(users):
    client = FakeClient()
    await bot.handle_update(
        client, _voice_msg(TG_MANAGER, file_size=bot.MAX_TELEGRAM_FILE_BYTES + 1)
    )
    assert client.last_text == bot.MSG_FILE_TOO_BIG


async def test_voice_without_office_members_reports_reason(users, monkeypatch):
    """VO refuses when there is nobody to assign to; the bot surfaces that."""
    monkeypatch.setattr(
        "app.domains.virtual_office.membership.assignable_members",
        AsyncMock(return_value=[]),
    )

    client = FakeClient()
    await bot.handle_update(client, _voice_msg(TG_MANAGER))

    assert "aʼzo" in client.last_text or "a'zo" in client.last_text
