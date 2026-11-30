"""Telegram phase-2 task surface (epic samaradorlik-0z6).

Covers TGP2-2 .. TGP2-5 by driving the bot handlers with mocked Telegram
payloads. The backend runs for real — the point of these tests is that the bot
reaches the *same* services as the web API, so status transitions, permission
gates and response creation are asserted against the database rather than
against mocks.

Only the Telegram network edge (sendMessage / getFile / download), Kafka and
push are stubbed.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import delete, select

import app.shared.db.registry  # noqa: F401 — configure all ORM mappers
from app.domains.audit.models import AuditLog
from app.domains.notifications.models import Notification
from app.domains.tasks.models import (
    Task,
    TaskAssignee,
    TaskFile,
    TaskResponse,
    TaskStatus,
)
from app.domains.telegram import actions, bot
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal

pytestmark = pytest.mark.asyncio

CHAT_ID = 771001
TG_EXEC = 880001
TG_CREATOR = 880002
TG_STRANGER = 880003


@pytest.fixture(autouse=True)
def _silence_externals(monkeypatch):
    monkeypatch.setattr(
        "app.shared.kafka.producer.publish", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(
        "app.domains.notifications.service.enqueue_push", lambda **kw: None
    )
    # Relevance analysis (samaradorlik-6fo) enqueues over Celery/Redis. Patched
    # with raising=False because another test module swaps the task object for
    # a plain function that has no `.delay`; the submit path wraps this enqueue
    # in try/except either way, so a miss here cannot mask a real failure.
    monkeypatch.setattr(
        "app.celery.tasks.analyze_response.analyze_response_task.delay",
        lambda *a, **kw: None,
        raising=False,
    )


@pytest.fixture(autouse=True)
def _clear_state():
    bot._pending.clear()
    bot._awaiting_response.clear()
    bot._awaiting_reject.clear()
    yield
    bot._pending.clear()
    bot._awaiting_response.clear()
    bot._awaiting_reject.clear()


class FakeClient:
    """Records outbound bot calls; serves canned file bytes."""

    def __init__(self, file_bytes: bytes = b"hello") -> None:
        self.sent: list[tuple[int, str, dict | None]] = []
        self.answered: list[tuple[str, str | None]] = []
        self.file_bytes = file_bytes

    async def send_message(self, chat_id, text, reply_markup=None):
        self.sent.append((chat_id, text, reply_markup))

    async def answer_callback_query(self, callback_id, text=None):
        self.answered.append((callback_id, text))

    async def get_file_path(self, file_id):
        return f"voice/{file_id}.ogg"

    async def download_file(self, file_path):
        return self.file_bytes

    @property
    def last_text(self) -> str:
        return self.sent[-1][1]

    @property
    def last_markup(self) -> dict | None:
        return self.sent[-1][2]


@pytest.fixture
async def world():
    """Creator + executor + stranger, all Telegram-linked, and one task."""
    creator_id, exec_id, stranger_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    dept_id = uuid.uuid4()
    task_id = uuid.uuid4()

    async with AsyncSessionLocal() as db:
        from app.domains.departments.models import Department

        db.add(Department(id=dept_id, name=f"tg_dept_{dept_id.hex[:6]}"))
        db.add_all([
            User(
                id=creator_id, username=f"tg_c_{creator_id.hex[:6]}",
                email=f"tg_c_{creator_id.hex[:6]}@t.test", full_name="TgCreator",
                hashed_password="x", role=Role.RAHBAR, department_id=dept_id,
                score=0, is_active=True, telegram_user_id=TG_CREATOR,
            ),
            User(
                id=exec_id, username=f"tg_e_{exec_id.hex[:6]}",
                email=f"tg_e_{exec_id.hex[:6]}@t.test", full_name="TgExec",
                hashed_password="x", role=Role.XODIM, department_id=dept_id,
                score=0, is_active=True, telegram_user_id=TG_EXEC,
            ),
            User(
                id=stranger_id, username=f"tg_s_{stranger_id.hex[:6]}",
                email=f"tg_s_{stranger_id.hex[:6]}@t.test", full_name="TgStranger",
                hashed_password="x", role=Role.XODIM, department_id=dept_id,
                score=0, is_active=True, telegram_user_id=TG_STRANGER,
            ),
        ])
        await db.flush()

        db.add(Task(
            id=task_id, title="Telegram test topshirigi",
            description="Tavsif", creator_id=creator_id, department_id=dept_id,
            status=TaskStatus.ASSIGNED,
            deadline=datetime.now(timezone.utc) + timedelta(days=3),
        ))
        await db.flush()
        db.add(TaskAssignee(
            task_id=task_id, user_id=exec_id, status=TaskStatus.ASSIGNED
        ))
        await db.commit()

    yield {
        "creator": creator_id, "exec": exec_id,
        "stranger": stranger_id, "task": task_id, "dept": dept_id,
    }

    uids = [creator_id, exec_id, stranger_id]
    async with AsyncSessionLocal() as db:
        from app.domains.departments.models import Department
        from app.domains.tasks.models import TaskApproval

        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(uids)))
        await db.execute(delete(Notification).where(Notification.user_id.in_(uids)))
        await db.execute(delete(TaskFile).where(TaskFile.task_id == task_id))
        await db.execute(delete(TaskResponse).where(TaskResponse.task_id == task_id))
        await db.execute(delete(TaskApproval).where(TaskApproval.task_id == task_id))
        await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == task_id))
        await db.execute(delete(Task).where(Task.id == task_id))
        await db.execute(delete(User).where(User.id.in_(uids)))
        await db.execute(delete(Department).where(Department.id == dept_id))
        await db.commit()


def _cbq(data: str, tg_user: int = TG_EXEC) -> dict:
    return {
        "update_id": 1,
        "callback_query": {
            "id": "cb1",
            "from": {"id": tg_user},
            "message": {"chat": {"id": CHAT_ID}},
            "data": data,
        },
    }


def _msg(text: str | None = None, tg_user: int = TG_EXEC, **extra) -> dict:
    message: dict = {"chat": {"id": CHAT_ID}, "from": {"id": tg_user}}
    if text is not None:
        message["text"] = text
    message.update(extra)
    return {"update_id": 2, "message": message}


async def _status(task_id: uuid.UUID) -> TaskStatus:
    async with AsyncSessionLocal() as db:
        return (
            await db.execute(select(Task.status).where(Task.id == task_id))
        ).scalar_one()


async def _set_status(task_id: uuid.UUID, status: TaskStatus) -> None:
    async with AsyncSessionLocal() as db:
        task = await db.get(Task, task_id)
        task.status = status
        rows = (
            await db.execute(
                select(TaskAssignee).where(TaskAssignee.task_id == task_id)
            )
        ).scalars().all()
        for row in rows:
            row.status = status
        await db.commit()


# ---- callback payload encoding --------------------------------------------


def test_callback_roundtrip():
    tid = uuid.uuid4()
    verb, parsed_id, arg = bot._parse_cb(bot._cb(bot.CB_STATUS, tid, "in_progress"))
    assert (verb, parsed_id, arg) == (bot.CB_STATUS, tid, "in_progress")
    # Telegram caps callback_data at 64 bytes.
    assert len(bot._cb(bot.CB_STATUS, tid, "in_progress")) <= 64


def test_callback_rejects_malformed():
    assert bot._parse_cb("") is None
    assert bot._parse_cb("s") is None
    assert bot._parse_cb("s:not-a-uuid") is None


# ---- TGP2-2: view + status moves -------------------------------------------


async def test_view_task_renders_detail_and_buttons(world):
    client = FakeClient()
    await bot.handle_update(client, _cbq(bot._cb(bot.CB_VIEW, world["task"])))

    assert "Telegram test topshirigi" in client.last_text
    labels = [b["text"] for row in client.last_markup["inline_keyboard"] for b in row]
    # ASSIGNED offers only "start" — IN_REVIEW is not reachable from here.
    assert bot.STATUS_LABELS[TaskStatus.IN_PROGRESS] in labels
    assert bot.STATUS_LABELS[TaskStatus.IN_REVIEW] not in labels
    assert client.answered  # spinner cleared


async def test_status_move_assigned_to_in_progress(world):
    client = FakeClient()
    await bot.handle_update(
        client, _cbq(bot._cb(bot.CB_STATUS, world["task"], "in_progress"))
    )

    assert await _status(world["task"]) == TaskStatus.IN_PROGRESS
    # The refreshed card now offers the review move.
    labels = [b["text"] for row in client.last_markup["inline_keyboard"] for b in row]
    assert bot.STATUS_LABELS[TaskStatus.IN_REVIEW] in labels


async def test_status_move_honors_transitions(world):
    """ASSIGNED → IN_REVIEW is not in STATUS_TRANSITIONS, so it is refused."""
    client = FakeClient()
    await bot.handle_update(
        client, _cbq(bot._cb(bot.CB_STATUS, world["task"], "in_review"))
    )

    assert await _status(world["task"]) == TaskStatus.ASSIGNED
    assert client.sent[0][1] == bot.MSG_STALE_CALLBACK


async def test_stale_callback_refreshes_state(world):
    """A button pressed after the task moved on refreshes instead of erroring."""
    await _set_status(world["task"], TaskStatus.IN_PROGRESS)
    client = FakeClient()

    # Button was rendered while the task was still ASSIGNED.
    await bot.handle_update(
        client, _cbq(bot._cb(bot.CB_STATUS, world["task"], "in_progress"))
    )

    assert client.sent[0][1] == bot.MSG_STALE_CALLBACK
    assert "Telegram test topshirigi" in client.last_text


async def test_callback_from_unlinked_user_prompts_link(world):
    client = FakeClient()
    await bot.handle_update(
        client, _cbq(bot._cb(bot.CB_VIEW, world["task"]), tg_user=999999)
    )
    assert client.last_text == bot.MSG_NOT_LINKED


async def test_callback_on_missing_task(world):
    client = FakeClient()
    await bot.handle_update(client, _cbq(bot._cb(bot.CB_VIEW, uuid.uuid4())))
    assert client.last_text == bot.MSG_TASK_NOT_FOUND


async def test_permission_denied_surfaces_message(world):
    """A non-executor gets the backend's own refusal, not a silent no-op."""
    await _set_status(world["task"], TaskStatus.IN_PROGRESS)
    client = FakeClient()

    bot._awaiting_response[CHAT_ID] = world["task"]
    await bot.handle_update(client, _msg("javob", tg_user=TG_STRANGER))

    assert "ijrochilar" in client.last_text.lower() or "executor" in client.last_text.lower()
    async with AsyncSessionLocal() as db:
        count = (
            await db.execute(
                select(TaskResponse).where(TaskResponse.task_id == world["task"])
            )
        ).scalars().all()
    assert count == []


# ---- TGP2-4: response submission -------------------------------------------


async def test_respond_button_arms_chat(world):
    await _set_status(world["task"], TaskStatus.IN_PROGRESS)
    client = FakeClient()

    await bot.handle_update(client, _cbq(bot._cb(bot.CB_RESPOND, world["task"])))

    assert client.last_text == bot.MSG_ASK_RESPONSE
    assert bot._awaiting_response[CHAT_ID] == world["task"]


async def test_text_response_creates_task_response(world):
    await _set_status(world["task"], TaskStatus.IN_PROGRESS)
    client = FakeClient()
    bot._awaiting_response[CHAT_ID] = world["task"]

    await bot.handle_update(client, _msg("Bajarildi, hisobot tayyor"))

    assert client.last_text == bot.MSG_RESPONSE_SENT
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(TaskResponse).where(TaskResponse.task_id == world["task"])
            )
        ).scalars().all()
    assert len(rows) == 1
    assert rows[0].comment == "Bajarildi, hisobot tayyor"
    assert rows[0].author_id == world["exec"]
    assert CHAT_ID not in bot._awaiting_response


async def test_document_response_uploads_file(world, monkeypatch):
    await _set_status(world["task"], TaskStatus.IN_PROGRESS)
    stored: list[tuple[str, bytes]] = []
    monkeypatch.setattr(
        bot, "put_object", lambda key, data, mime: stored.append((key, data))
    )

    client = FakeClient(file_bytes=b"report-bytes")
    bot._awaiting_response[CHAT_ID] = world["task"]

    await bot.handle_update(
        client,
        _msg(
            caption="Hisobot ilova qilindi",
            document={
                "file_id": "doc1",
                "file_name": "hisobot.pdf",
                "mime_type": "application/pdf",
                "file_size": 1024,
            },
        ),
    )

    assert client.last_text == bot.MSG_RESPONSE_SENT
    assert stored and stored[0][1] == b"report-bytes"

    async with AsyncSessionLocal() as db:
        files = (
            await db.execute(select(TaskFile).where(TaskFile.task_id == world["task"]))
        ).scalars().all()
        responses = (
            await db.execute(
                select(TaskResponse).where(TaskResponse.task_id == world["task"])
            )
        ).scalars().all()
    assert len(files) == 1 and files[0].filename == "hisobot.pdf"
    # The file must be grouped into the response, as the web flow does.
    assert files[0].response_id == responses[0].id


async def test_oversize_file_rejected_before_download(world, monkeypatch):
    await _set_status(world["task"], TaskStatus.IN_PROGRESS)
    downloaded: list[str] = []

    async def _tracking_download(file_path):
        downloaded.append(file_path)
        return b"x"

    client = FakeClient()
    monkeypatch.setattr(client, "download_file", _tracking_download)
    bot._awaiting_response[CHAT_ID] = world["task"]

    await bot.handle_update(
        client,
        _msg(
            caption="katta fayl",
            document={
                "file_id": "big",
                "file_name": "big.zip",
                "mime_type": "application/zip",
                "file_size": bot.MAX_TELEGRAM_FILE_BYTES + 1,
            },
        ),
    )

    assert client.last_text == bot.MSG_FILE_TOO_BIG
    assert downloaded == []  # never fetched
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(TaskResponse).where(TaskResponse.task_id == world["task"])
            )
        ).scalars().all()
    assert rows == []


async def test_response_rejected_when_task_not_in_progress(world):
    """The web rule (responses only while IN_PROGRESS) applies here too."""
    client = FakeClient()
    bot._awaiting_response[CHAT_ID] = world["task"]  # task is ASSIGNED

    await bot.handle_update(client, _msg("erta javob"))

    assert "IN_PROGRESS" in client.last_text
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(TaskResponse).where(TaskResponse.task_id == world["task"])
            )
        ).scalars().all()
    assert rows == []


# ---- TGP2-5: review actions ------------------------------------------------


async def test_review_buttons_only_in_review(world):
    client = FakeClient()
    await bot.handle_update(client, _cbq(bot._cb(bot.CB_VIEW, world["task"])))
    labels = [b["text"] for row in client.last_markup["inline_keyboard"] for b in row]
    assert not any("Tasdiqlash" in l for l in labels)

    await _set_status(world["task"], TaskStatus.IN_REVIEW)
    client2 = FakeClient()
    await bot.handle_update(client2, _cbq(bot._cb(bot.CB_VIEW, world["task"])))
    labels2 = [b["text"] for row in client2.last_markup["inline_keyboard"] for b in row]
    assert any("Tasdiqlash" in l for l in labels2)
    assert any("Rad etish" in l for l in labels2)


async def test_reject_requires_reason_then_reverts(world):
    await _set_status(world["task"], TaskStatus.IN_REVIEW)
    async with AsyncSessionLocal() as db:
        from app.domains.tasks import approvals as approval_svc

        task = await actions.load_task(db, world["task"])
        await approval_svc.start_approval_round(db, task)
        await db.commit()

    client = FakeClient()
    # Creator taps reject → bot asks for a reason instead of acting.
    await bot.handle_update(
        client, _cbq(bot._cb(bot.CB_REJECT, world["task"]), tg_user=TG_CREATOR)
    )
    assert client.last_text == bot.MSG_ASK_REJECT_REASON
    assert await _status(world["task"]) == TaskStatus.IN_REVIEW

    # Too-short reason keeps the chat armed (backend requires >= 3 chars).
    await bot.handle_update(client, _msg("ok", tg_user=TG_CREATOR))
    assert client.last_text == bot.MSG_ASK_REJECT_REASON
    assert CHAT_ID in bot._awaiting_reject

    await bot.handle_update(
        client, _msg("Hisobot yetarli emas", tg_user=TG_CREATOR)
    )
    assert client.last_text == bot.MSG_REJECTED
    assert await _status(world["task"]) == TaskStatus.IN_PROGRESS


async def test_approve_completes_task(world):
    await _set_status(world["task"], TaskStatus.IN_REVIEW)
    async with AsyncSessionLocal() as db:
        from app.domains.tasks import approvals as approval_svc

        task = await actions.load_task(db, world["task"])
        await approval_svc.start_approval_round(db, task)
        await db.commit()

    client = FakeClient()
    await bot.handle_update(
        client, _cbq(bot._cb(bot.CB_APPROVE, world["task"]), tg_user=TG_CREATOR)
    )

    assert client.last_text == bot.MSG_APPROVED
    # Creator-only chain: approving the sole L0 row completes the task.
    assert await _status(world["task"]) == TaskStatus.COMPLETED


async def test_non_reviewer_approve_denied(world):
    await _set_status(world["task"], TaskStatus.IN_REVIEW)
    async with AsyncSessionLocal() as db:
        from app.domains.tasks import approvals as approval_svc

        task = await actions.load_task(db, world["task"])
        await approval_svc.start_approval_round(db, task)
        await db.commit()

    client = FakeClient()
    await bot.handle_update(
        client, _cbq(bot._cb(bot.CB_APPROVE, world["task"]), tg_user=TG_STRANGER)
    )

    assert await _status(world["task"]) == TaskStatus.IN_REVIEW
    assert client.last_text != bot.MSG_APPROVED
