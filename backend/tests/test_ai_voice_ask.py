"""Ovozli topshiriq savol-javob — POST /ai/voice-ask.

Run inside api container:
    docker compose exec api pytest backend/tests/test_ai_voice_ask.py -v

Gemini chaqiruvlari (transcribe / answer_text) stub qilinadi — test faqat
ko'lam (scope), snapshot sanoqlari, prompt tarkibi va endpoint shartnomasini
tekshiradi.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.domains.ai import service as ai_service
from app.domains.auth import deps as auth_deps
from app.domains.auth.deps import get_current_user
from app.domains.departments.models import Department
from app.domains.tasks.models import Task, TaskAssignee, TaskPriority, TaskStatus
from app.domains.users.models import User
from app.domains.virtual_office import gemini as vo_gemini
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal

pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Pure unit — ko'lam yorlig'i, satr render, prompt
# ---------------------------------------------------------------------------

def _user(role: Role, dept_id=None) -> User:
    return User(
        id=uuid.uuid4(),
        username="u",
        email="u@t.test",
        full_name="Test Foydalanuvchi",
        hashed_password="x",
        role=role,
        department_id=dept_id,
    )


def test_scope_is_unbounded_for_rahbar():
    assert ai_service._qa_scope(_user(Role.RAHBAR)) is None
    assert ai_service._qa_scope(_user(Role.SUPER_ADMIN)) is None


def test_scope_is_bounded_for_xodim_and_head():
    assert ai_service._qa_scope(_user(Role.XODIM)) is not None
    assert ai_service._qa_scope(_user(Role.BOLIM_BOSHLIGHI, uuid.uuid4())) is not None


def test_scope_label_matches_role():
    assert "butun tashkilot" in ai_service._qa_scope_label(_user(Role.RAHBAR))
    assert "o'z bo'limi" in ai_service._qa_scope_label(
        _user(Role.BOLIM_BOSHLIGHI, uuid.uuid4())
    )
    assert "faqat o'zi" in ai_service._qa_scope_label(_user(Role.XODIM))


def test_task_row_computes_days_overdue():
    now = datetime(2026, 7, 31, 12, 0, tzinfo=timezone.utc)
    task = Task(
        id=uuid.uuid4(),
        title="Hisobot topshirish",
        status=TaskStatus.IN_PROGRESS,
        priority=TaskPriority.HIGH,
        deadline=now - timedelta(days=3, hours=2),
        creator_id=uuid.uuid4(),
    )
    task.assignees = []
    task.flags = []
    row = ai_service._task_row(task, now)
    assert row["days_overdue"] == 3
    assert row["status"] == "bajarilmoqda"
    assert row["priority"] == "yuqori"


def test_task_row_without_deadline_has_no_overdue():
    now = datetime(2026, 7, 31, 12, 0, tzinfo=timezone.utc)
    task = Task(
        id=uuid.uuid4(),
        title="Muddatsiz",
        status=TaskStatus.ASSIGNED,
        priority=TaskPriority.LOW,
        deadline=None,
        creator_id=uuid.uuid4(),
    )
    task.assignees = []
    task.flags = []
    row = ai_service._task_row(task, now)
    assert row["days_overdue"] is None
    assert row["deadline"] is None


def _snapshot() -> dict:
    return {
        "now": "2026-07-31 12:00",
        "scope_label": "butun tashkilot bo'yicha",
        "user_full_name": "Test Foydalanuvchi",
        "counts": {
            "active_total": 5,
            "overdue": 2,
            "due_today": 1,
            "due_week": 3,
            "no_deadline": 0,
            "completed_recent": 7,
            "by_status": {"bajarilmoqda": 4, "belgilangan": 1},
            "by_priority": {"yuqori": 2, "o'rta": 3},
        },
        "overdue": [
            {
                "title": "Hisobot topshirish",
                "status": "bajarilmoqda",
                "priority": "yuqori",
                "deadline": "2026-07-28",
                "days_overdue": 3,
                "department": "Moliya bo'limi",
                "assignees": ["Ali Valiyev"],
                "flags": ["kechikkan"],
            }
        ],
        "due_soon": [],
        "overdue_by_department": [{"name": "Moliya bo'limi", "count": 2}],
        "overdue_by_assignee": [{"name": "Ali Valiyev", "count": 2}],
    }


def test_render_context_carries_counts_and_rows():
    text = ai_service.render_task_context(_snapshot())
    assert "Kechikkan (muddati o'tgan, hali yopilmagan): 2" in text
    assert "Hisobot topshirish" in text
    assert "kechikish: 3 kun" in text
    assert "Moliya bo'limi: 2 ta" in text
    # bo'sh ro'yxat "(yo'q)" bilan ko'rsatiladi, tashlab ketilmaydi
    assert "(yo'q)" in text


def test_prompt_binds_answer_to_context_and_tasks_only():
    prompt = ai_service.build_task_qa_prompt(
        "Menga kechikkan topshiriqlar haqida ma'lumot ber",
        ai_service.render_task_context(_snapshot()),
    )
    assert "Menga kechikkan topshiriqlar haqida ma'lumot ber" in prompt
    assert "faqat topshiriqlar bo'yicha ma'lumot bera olaman" in prompt
    assert "O'ZBEK tilida" in prompt
    assert "Hisobot topshirish" in prompt


# ---------------------------------------------------------------------------
# Endpoint — DB dan real snapshot yig'iladi, Gemini stub
# ---------------------------------------------------------------------------

@pytest.fixture
async def scenario():
    dept_id = uuid.uuid4()
    user_id = uuid.uuid4()
    overdue_id = uuid.uuid4()
    soon_id = uuid.uuid4()
    other_id = uuid.uuid4()          # boshqa foydalanuvchi topshirig'i
    other_user_id = uuid.uuid4()
    now = datetime.now(timezone.utc)

    async with AsyncSessionLocal() as db:
        db.add(Department(id=dept_id, name=f"VA_DEPT_{dept_id.hex[:4]}", code=f"VA{dept_id.hex[:4]}"))
        db.add(User(
            id=user_id, username=f"va_{user_id.hex[:6]}", email=f"va_{user_id.hex[:6]}@t.test",
            full_name="Ali Valiyev", hashed_password="x", role=Role.XODIM,
            department_id=dept_id, score=0,
        ))
        db.add(User(
            id=other_user_id, username=f"vb_{other_user_id.hex[:6]}",
            email=f"vb_{other_user_id.hex[:6]}@t.test", full_name="Begona Xodim",
            hashed_password="x", role=Role.XODIM, department_id=dept_id, score=0,
        ))
        await db.commit()

        db.add_all([
            Task(
                id=overdue_id, title="VA_KECHIKKAN hisobot", status=TaskStatus.IN_PROGRESS,
                priority=TaskPriority.HIGH, deadline=now - timedelta(days=4),
                creator_id=other_user_id, department_id=dept_id,
            ),
            Task(
                id=soon_id, title="VA_YAQIN taqdimot", status=TaskStatus.ASSIGNED,
                priority=TaskPriority.MEDIUM, deadline=now + timedelta(days=3),
                creator_id=other_user_id, department_id=dept_id,
            ),
            Task(
                id=other_id, title="VA_BEGONA vazifa", status=TaskStatus.IN_PROGRESS,
                priority=TaskPriority.HIGH, deadline=now - timedelta(days=9),
                creator_id=other_user_id, department_id=dept_id,
            ),
        ])
        await db.commit()

        db.add_all([
            TaskAssignee(id=uuid.uuid4(), task_id=overdue_id, user_id=user_id),
            TaskAssignee(id=uuid.uuid4(), task_id=soon_id, user_id=user_id),
            TaskAssignee(id=uuid.uuid4(), task_id=other_id, user_id=other_user_id),
        ])
        await db.commit()

    yield {"user_id": user_id, "dept_id": dept_id}

    task_ids = [overdue_id, soon_id, other_id]
    async with AsyncSessionLocal() as db:
        await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id.in_(task_ids)))
        await db.execute(delete(Task).where(Task.id.in_(task_ids)))
        await db.execute(delete(User).where(User.id.in_([user_id, other_user_id])))
        await db.execute(delete(Department).where(Department.id == dept_id))
        await db.commit()


def _allow_all_perms():
    async def _fake(user, perm_key, *, db, redis):  # noqa: ARG001
        return True
    return patch.object(auth_deps.perm_service, "has_permission", side_effect=_fake)


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_voice_ask_answers_from_user_scoped_tasks(scenario):
    async with AsyncSessionLocal() as db:
        user = await db.get(User, scenario["user_id"])

    seen: dict[str, str] = {}

    async def _fake_transcribe(data, mime="audio/ogg"):  # noqa: ARG001
        return "Menga kechikkan topshiriqlar haqida ma'lumot ber"

    async def _fake_answer(prompt: str) -> str:
        seen["prompt"] = prompt
        return "Sizda 1 ta kechikkan topshiriq bor."

    client = await _client_for(user)
    try:
        with _allow_all_perms(), \
                patch.object(vo_gemini, "transcribe", side_effect=_fake_transcribe), \
                patch.object(vo_gemini, "answer_text", side_effect=_fake_answer):
            r = await client.post(
                "/v1/ai/voice-ask",
                files={"file": ("q.webm", b"\x1a\x45\xdf\xa3fake-audio", "audio/webm")},
            )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["transcript"] == "Menga kechikkan topshiriqlar haqida ma'lumot ber"
    assert body["answer"] == "Sizda 1 ta kechikkan topshiriq bor."

    prompt = seen["prompt"]
    # Foydalanuvchi ko'lamidagi topshiriqlar promptga tushdi ...
    assert "VA_KECHIKKAN hisobot" in prompt
    assert "VA_YAQIN taqdimot" in prompt
    # ... begona topshiriq esa tushmadi (XODIM ko'lami: faqat o'ziniki)
    assert "VA_BEGONA vazifa" not in prompt
    assert "Kechikkan (muddati o'tgan, hali yopilmagan): 1" in prompt


async def test_snapshot_is_unbounded_for_rahbar(scenario):
    """Rahbar ko'lami cheklanmagan — begona topshiriq ham kesimga tushadi."""
    rahbar = _user(Role.RAHBAR, scenario["dept_id"])
    async with AsyncSessionLocal() as db:
        snapshot = await ai_service.get_task_snapshot(db, user=rahbar)

    titles = {row["title"] for row in snapshot["overdue"]}
    assert "VA_BEGONA vazifa" in titles
    assert "VA_KECHIKKAN hisobot" in titles
    assert snapshot["counts"]["overdue"] >= 2
    # bo'lim / ijrochi kesimi ham to'ldiriladi
    assert any(r["count"] >= 1 for r in snapshot["overdue_by_department"])
    assert any(r["name"] == "Ali Valiyev" for r in snapshot["overdue_by_assignee"])


async def test_voice_ask_rejects_empty_audio(scenario):
    async with AsyncSessionLocal() as db:
        user = await db.get(User, scenario["user_id"])

    client = await _client_for(user)
    try:
        with _allow_all_perms():
            r = await client.post(
                "/v1/ai/voice-ask",
                files={"file": ("q.webm", b"", "audio/webm")},
            )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 400
    assert "bo'sh" in r.json()["detail"]


async def test_voice_ask_rejects_silence(scenario):
    """Transkript bo'sh bo'lsa LLM chaqirilmaydi — 400 qaytadi."""
    async with AsyncSessionLocal() as db:
        user = await db.get(User, scenario["user_id"])

    async def _empty_transcribe(data, mime="audio/ogg"):  # noqa: ARG001
        return "   "

    client = await _client_for(user)
    try:
        with _allow_all_perms(), \
                patch.object(vo_gemini, "transcribe", side_effect=_empty_transcribe):
            r = await client.post(
                "/v1/ai/voice-ask",
                files={"file": ("q.webm", b"\x1a\x45\xdf\xa3fake-audio", "audio/webm")},
            )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 400
    assert "Nutq aniqlanmadi" in r.json()["detail"]
