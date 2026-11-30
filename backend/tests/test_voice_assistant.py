"""Ovozli yordamchi — Yandex SpeechKit STT/TTS + YandexGPT.

Run inside api container:
    docker compose exec api pytest backend/tests/test_voice_assistant.py -v

Yandex chaqiruvlari stub qilinadi — testlar raqam normalizatsiyasi, ko'lam
(scope), prompt tarkibi, endpoint qo'riqchilari va xatolik siyosatini
tekshiradi (provayder o'lik bo'lsa ham ilova ishlashi shart).
"""
from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient, Request, Response
from sqlalchemy import delete

from app.domains.ai import service as ai_service
from app.domains.auth import deps as auth_deps
from app.domains.auth.deps import get_current_user
from app.domains.departments.models import Department
from app.domains.tasks.models import Task, TaskAssignee, TaskPriority, TaskStatus
from app.domains.users.models import User
from app.domains.voice import api as voice_api
from app.domains.voice import service as voice_service
from app.domains.voice import yandex
from app.domains.voice.numbers_uz import numbers_to_words
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal

pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Raqamlarni so'zga aylantirish (TTS dan oldin)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("5 ta", "besh ta"),
        ("12 ta", "o'n ikki ta"),
        ("100", "yuz"),
        ("234", "ikki yuz o'ttiz to'rt"),
        ("1000", "ming"),
        ("2500", "ikki ming besh yuz"),
        ("1000000", "bir million"),
        ("3200000000", "uch milliard ikki yuz million"),
    ],
)
def test_integers_are_spelled_out(raw, expected):
    assert numbers_to_words(raw) == expected


def test_thousands_separator_is_joined_before_spelling():
    """"2 500" ikki alohida son bo'lib o'qilmasligi kerak."""
    assert numbers_to_words("2 500 so'm") == "ikki ming besh yuz so'm"
    assert numbers_to_words("2 500") == "ikki ming besh yuz"


def test_decimals_use_butun():
    assert numbers_to_words("6,8") == "olti butun sakkiz"
    assert numbers_to_words("6.85") == "olti butun sakson besh"


def test_iso_date_becomes_spoken_date():
    """2026-07-31 raqam-raqam bo'lib emas, sana bo'lib o'qilsin."""
    assert numbers_to_words("muddat 2026-07-31") == "muddat o'ttiz birinchi iyul"
    assert numbers_to_words("2026-08-05") == "beshinchi avgust"


def test_plain_text_is_untouched():
    assert numbers_to_words("kechikkan topshiriqlar yo'q") == (
        "kechikkan topshiriqlar yo'q"
    )


def test_dashboard_card_context_uses_the_same_scale_as_the_screen():
    """Ovoz Excel xom sonini emas, ko'rinayotgan KPI miqyosini aytadi."""
    assert voice_service._dashboard_card_value({
        "value": 1,
        "unit": "mlrd so'm",
        "value_format": "auto",
    }) == "1 mlrd so'm"
    assert voice_service._dashboard_card_value({
        "value": 1000,
        "unit": "mln so'm",
        "value_format": "auto",
    }) == "1 mlrd so'm"


# ---------------------------------------------------------------------------
# Provayder mijozi — kalit yo'q bo'lsa hamma narsa None
# ---------------------------------------------------------------------------

async def test_provider_short_circuits_without_key():
    with patch.object(yandex.settings, "YANDEX_API_KEY", ""), \
            patch.object(yandex.settings, "YANDEX_FOLDER_ID", ""):
        assert yandex.enabled() is False
        assert await yandex.stt(b"\x00" * 4000) is None
        assert await yandex.llm("s", "u") is None
        assert await yandex.tts("salom") is None


async def test_llm_retries_a_temporary_provider_failure():
    responses = [
        Response(503, request=Request("POST", yandex.LLM_URL)),
        Response(
            200,
            request=Request("POST", yandex.LLM_URL),
            json={
                "result": {
                    "alternatives": [{"message": {"text": "Tayyor javob"}}]
                }
            },
        ),
    ]

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):  # noqa: ANN002
            return None

        async def post(self, *args, **kwargs):  # noqa: ANN002, ARG002
            return responses.pop(0)

    async def _no_sleep(_delay):  # noqa: ANN001
        return None

    with patch.object(yandex.settings, "YANDEX_API_KEY", "key"), \
            patch.object(yandex.settings, "YANDEX_FOLDER_ID", "folder"), \
            patch.object(yandex.httpx, "AsyncClient", return_value=_Client()), \
            patch.object(yandex.asyncio, "sleep", side_effect=_no_sleep):
        assert await yandex.llm("system", "savol") == "Tayyor javob"
    assert responses == []


async def test_answer_question_returns_local_summary_when_llm_is_down():
    with patch.object(
        voice_service, "build_context", new=AsyncMock(return_value="context")
    ), patch.object(
        voice_service, "_dashboard_context", new=AsyncMock(return_value=("", {}))
    ), patch.object(
        voice_service, "_organization_context", new=AsyncMock(return_value="directory")
    ), patch.object(
        voice_service,
        "build_summary_text",
        new=AsyncMock(return_value="Sizda 3 ta faol topshiriq bor."),
    ), patch.object(yandex, "llm", new=AsyncMock(return_value=None)), patch.object(
        voice_service, "_openai_answer", new=AsyncMock(return_value=None)
    ):
        result = await voice_service.answer_question(
            MagicMock(), user=MagicMock(), question="Nechta topshiriq bor?"
        )

    assert result == {
        "answer": "Sizda 3 ta faol topshiriq bor.",
        "navigation": None,
        "message_draft": None,
    }


async def test_answer_question_uses_openai_when_yandex_llm_is_down():
    raw = '{"answer":"OpenAI zaxira javobi", "screen":{"kind":"none"}}'
    with patch.object(
        voice_service, "build_context", new=AsyncMock(return_value="context")
    ), patch.object(
        voice_service, "_dashboard_context", new=AsyncMock(return_value=("", {}))
    ), patch.object(
        voice_service, "_organization_context", new=AsyncMock(return_value="directory")
    ), patch.object(yandex, "llm", new=AsyncMock(return_value=None)), patch.object(
        voice_service, "_openai_answer", new=AsyncMock(return_value=raw)
    ) as openai_answer:
        result = await voice_service.answer_question(
            MagicMock(), user=MagicMock(), question="Bugun nima muhim?"
        )

    openai_answer.assert_awaited_once()
    assert result["answer"] == "OpenAI zaxira javobi"


async def test_openai_stt_fallback_wraps_pcm_as_wav():
    captured: dict[str, object] = {}

    def _transcribe(audio, **kwargs):  # noqa: ANN001
        captured["audio"] = audio
        captured.update(kwargs)
        return {"text": "Muddati o‘tgan topshiriqlarni ko‘rsating"}

    with patch.object(voice_service, "transcribe_audio", side_effect=_transcribe):
        result = await voice_service.transcribe_with_openai(
            b"\x00\x00" * 3200, sample_rate=16000
        )

    assert result == "Muddati o‘tgan topshiriqlarni ko‘rsating"
    assert captured["filename"] == "voice-question.wav"
    assert captured["mime_type"] == "audio/wav"
    assert bytes(captured["audio"])[:4] == b"RIFF"


# ---------------------------------------------------------------------------
# Ovozga moslangan prompt
# ---------------------------------------------------------------------------

def test_system_prompt_forbids_markdown_and_binds_to_context():
    prompt = voice_service.build_system_prompt("=== UMUMIY SANOQLAR ===\nFaol: 3")
    assert "OVOZ bilan" in prompt
    assert "Markdown" in prompt
    assert "2-4 ta gap" in prompt
    assert "faqat topshiriqlar bo'yicha ma'lumot bera olaman" in prompt
    assert "Faol: 3" in prompt


def test_system_prompt_maps_user_wording_to_data_terms():
    """Savoldagi so'z ma'lumotdagi atamaga moslanishi kerak."""
    prompt = voice_service.build_system_prompt("ctx")
    for word in ("shoshilinch", "muddati o'tgan", "bloklangan", "ish yuki",
                 "ustuvorlik: yuqori", "OXIRGI BAJARILGANLAR"):
        assert word in prompt


def test_uzbek_day_without_year_uses_current_tashkent_year():
    current_year = datetime.now(timezone(timedelta(hours=5))).year
    assert voice_service._extract_deadline("Muddati 14-avgust bo'lganlarini ko'rsat") == (
        f"{current_year}-08-14"
    )


def test_uzbek_day_with_case_suffix_is_used_as_a_task_deadline():
    current_year = datetime.now(timezone(timedelta(hours=5))).year
    assert voice_service._extract_deadline(
        "14-avgustdagi muddati bor topshiriqlarni ko'rsat"
    ) == f"{current_year}-08-14"


def test_single_named_recipient_is_never_treated_as_everyone():
    assert voice_service._explicit_all_recipients(
        "Sun'iy intellekt bo'yicha maslahatchi Komiljonga xabar jo'nat"
    ) is False
    assert voice_service._explicit_all_recipients("Barcha xodimlarga xabar jo'nat") is True

    komiljon = SimpleNamespace(
        full_name="Komiljon Karimov",
        job_title="Sun'iy intellekt bo'yicha maslahatchi",
        role_description=None,
        role_description_self=None,
    )
    boshqa = SimpleNamespace(
        full_name="Ali Valiyev",
        job_title="Bosh mutaxassis",
        role_description=None,
        role_description_self=None,
    )
    assert voice_service._users_mentioned(
        "Sun'iy intellekt bo'yicha maslahatchi Komiljonga xabar jo'nat",
        [boshqa, komiljon],
    ) == [komiljon]


async def test_recipient_resolver_overrides_wrong_all_mode_for_named_person():
    komiljon = SimpleNamespace(
        id=uuid.uuid4(),
        full_name="Komiljon Karimov",
        job_title="Sun'iy intellekt bo'yicha maslahatchi",
        role_description=None,
        role_description_self=None,
        department_id=None,
    )
    boshqa = SimpleNamespace(
        id=uuid.uuid4(),
        full_name="Ali Valiyev",
        job_title="Bosh mutaxassis",
        role_description=None,
        role_description_self=None,
        department_id=None,
    )
    result = MagicMock()
    result.scalars.return_value.all.return_value = [boshqa, komiljon]
    db = MagicMock()
    db.execute = AsyncMock(return_value=result)

    ids, names = await voice_service._resolve_recipients(
        db,
        {"mode": "all", "names": [], "departments": []},
        question="Sun'iy intellekt bo'yicha maslahatchi Komiljonga xabar jo'nat",
    )

    assert ids == [str(komiljon.id)]
    assert names == ["Komiljon Karimov"]


def test_explicit_page_command_uses_server_page_catalog():
    assert voice_service._direct_page_match("Narx monitoring sahifasini och") == "region_prices"
    assert voice_service._direct_page_match("Topshiriqlarni ko'rsat") == "tasks"
    assert voice_service._direct_page_match("Bugun narxlar qanday?") is None


def test_source_catalog_match_tolerates_sentence_suffixes():
    source = SimpleNamespace(name="Viloyat hokimi")
    assert voice_service._best_named_match(
        "Viloyat hokimidan tushgan topshiriqlar", [source]
    ) is source


# ---------------------------------------------------------------------------
# Endpointlar — DB dan real snapshot, provayder stub
# ---------------------------------------------------------------------------

@pytest.fixture
async def scenario():
    dept_id = uuid.uuid4()
    user_id = uuid.uuid4()
    other_user_id = uuid.uuid4()
    overdue_id = uuid.uuid4()
    soon_id = uuid.uuid4()
    urgent_id = uuid.uuid4()
    other_id = uuid.uuid4()
    now = datetime.now(timezone.utc)

    async with AsyncSessionLocal() as db:
        db.add(Department(id=dept_id, name=f"VC_DEPT_{dept_id.hex[:4]}", code=f"VC{dept_id.hex[:4]}"))
        db.add(User(
            id=user_id, username=f"vc_{user_id.hex[:6]}", email=f"vc_{user_id.hex[:6]}@t.test",
            full_name="Ali Valiyev", hashed_password="x", role=Role.XODIM,
            department_id=dept_id, score=0,
        ))
        db.add(User(
            id=other_user_id, username=f"vd_{other_user_id.hex[:6]}",
            email=f"vd_{other_user_id.hex[:6]}@t.test", full_name="Begona Xodim",
            hashed_password="x", role=Role.XODIM, department_id=dept_id, score=0,
        ))
        await db.commit()

        db.add_all([
            Task(
                id=overdue_id, title="VC_KECHIKKAN hisobot", status=TaskStatus.IN_PROGRESS,
                priority=TaskPriority.HIGH, deadline=now - timedelta(days=4),
                creator_id=other_user_id, department_id=dept_id,
            ),
            Task(
                id=soon_id, title="VC_YAQIN taqdimot", status=TaskStatus.ASSIGNED,
                priority=TaskPriority.MEDIUM, deadline=now + timedelta(days=3),
                creator_id=other_user_id, department_id=dept_id,
            ),
            # Dashboarddagi "Shoshilinch" ta'rifi: muddati 24 soat ichida.
            Task(
                id=urgent_id, title="VC_SHOSHILINCH kengash", status=TaskStatus.ASSIGNED,
                priority=TaskPriority.HIGH, deadline=now + timedelta(hours=5),
                creator_id=other_user_id, department_id=dept_id,
            ),
            Task(
                id=other_id, title="VC_BEGONA vazifa", status=TaskStatus.IN_PROGRESS,
                priority=TaskPriority.HIGH, deadline=now - timedelta(days=9),
                creator_id=other_user_id, department_id=dept_id,
            ),
        ])
        await db.commit()

        db.add_all([
            TaskAssignee(id=uuid.uuid4(), task_id=overdue_id, user_id=user_id),
            TaskAssignee(id=uuid.uuid4(), task_id=soon_id, user_id=user_id),
            TaskAssignee(id=uuid.uuid4(), task_id=urgent_id, user_id=user_id),
            TaskAssignee(id=uuid.uuid4(), task_id=other_id, user_id=other_user_id),
        ])
        await db.commit()

    yield {"user_id": user_id, "dept_id": dept_id}

    task_ids = [overdue_id, soon_id, urgent_id, other_id]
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


async def _load_user(user_id) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, user_id)


PCM = b"\x01\x02" * 4000  # 16 000 bayt ≈ 0.5s LPCM 16 kHz


async def test_ask_runs_stt_llm_tts_chain(scenario):
    user = await _load_user(scenario["user_id"])
    seen: dict[str, str] = {}

    async def _stt(pcm, *, sample_rate=16000, lang=None):  # noqa: ARG001
        return "Menga kechikkan topshiriqlar haqida ma'lumot ber"

    async def _llm(system_text, user_text, *, max_tokens=300):  # noqa: ARG001
        seen["system"] = system_text
        seen["user"] = user_text
        return "Sizda bitta kechikkan topshiriq bor."

    async def _tts(text, *, lang=None, voice=None):  # noqa: ARG001
        seen["tts"] = text
        return b"OggS-fake-audio"

    client = await _client_for(user)
    try:
        with _allow_all_perms(), \
                patch.object(yandex, "stt", side_effect=_stt), \
                patch.object(yandex, "llm", side_effect=_llm), \
                patch.object(yandex, "tts", side_effect=_tts):
            r = await client.post(
                "/v1/voice/ask?sr=16000",
                content=PCM,
                headers={"Content-Type": "application/octet-stream"},
            )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["question"] == "Menga kechikkan topshiriqlar haqida ma'lumot ber"
    assert body["answer"] == "Sizda bitta kechikkan topshiriq bor."
    assert base64.b64decode(body["audio_b64"]) == b"OggS-fake-audio"

    # Foydalanuvchi ko'lamidagi topshiriqlar system promptga tushdi ...
    assert "VC_KECHIKKAN hisobot" in seen["system"]
    # ... begona topshiriq esa tushmadi (XODIM ko'lami: faqat o'ziniki)
    assert "VC_BEGONA vazifa" not in seen["system"]
    assert seen["user"] == "Menga kechikkan topshiriqlar haqida ma'lumot ber"


async def test_typed_ask_reuses_assistant_without_stt_or_tts(scenario):
    user = await _load_user(scenario["user_id"])
    seen: dict[str, str] = {}

    async def _llm(system_text, user_text, *, max_tokens=300):  # noqa: ARG001
        seen["system"] = system_text
        seen["user"] = user_text
        return "Matnli savolga javob."

    client = await _client_for(user)
    try:
        with _allow_all_perms(), \
                patch.object(yandex, "llm", side_effect=_llm), \
                patch.object(yandex, "stt") as stt, \
                patch.object(yandex, "tts") as tts:
            response = await client.post(
                "/v1/voice/ask-text",
                json={"text": "  Qaysi topshiriqlar kechikkan?  "},
            )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "question": "Qaysi topshiriqlar kechikkan?",
        "answer": "Matnli savolga javob.",
        "audio_b64": None,
        "navigation": None,
        "message_draft": None,
    }
    assert seen["user"] == "Qaysi topshiriqlar kechikkan?"
    assert "VC_KECHIKKAN hisobot" in seen["system"]
    stt.assert_not_called()
    tts.assert_not_called()


async def test_task_request_uses_resolved_filters_and_db_answer():
    source_id = uuid.uuid4()
    raw = json.dumps({
        "answer": "Model taxmini ishlatilmasligi kerak.",
        "screen": {
            "kind": "tasks",
            "source": "Viloyat hokimi",
            "deadline_from": "",
            "deadline_to": "",
        },
        "message": {"recipient": {"mode": "none"}},
    })
    resolved = {"source_id": str(source_id), "source_name": "Viloyat hokimi"}
    task = SimpleNamespace(title="VC_KECHIKKAN hisobot")
    with patch.object(
        voice_service, "build_context", new=AsyncMock(return_value="context")
    ), patch.object(
        voice_service, "_dashboard_context", new=AsyncMock(return_value=("", {}))
    ), patch.object(
        voice_service, "_organization_context", new=AsyncMock(return_value="directory")
    ), patch.object(
        voice_service, "_resolve_task_filters", new=AsyncMock(return_value=resolved)
    ), patch.object(
        voice_service, "_filtered_tasks", new=AsyncMock(return_value=(1, [task]))
    ), patch.object(yandex, "llm", new=AsyncMock(return_value=raw)):
        result = await voice_service.answer_question(
            MagicMock(),
            user=MagicMock(),
            question="Viloyat hokimidan tushgan topshiriqlarni ko'rsat",
        )

    assert result["navigation"]["url"] == (
        f"/tasks?scope=auto&source_id={source_id}"
    )
    assert "1 ta topshiriq topildi" in result["answer"]
    assert "VC_KECHIKKAN hisobot" in result["answer"]
    assert "Model taxmini" not in result["answer"]


async def test_dated_task_request_overrides_an_incorrect_dashboard_screen():
    current_year = datetime.now(timezone(timedelta(hours=5))).year
    raw = json.dumps({
        "answer": "Model taxmini ishlatilmasligi kerak.",
        "screen": {"kind": "dashboard", "dashboard_id": "wrong"},
        "message": {"recipient": {"mode": "none"}},
    })
    resolved = {
        "deadline_from": f"{current_year}-08-14",
        "deadline_to": f"{current_year}-08-14",
    }
    task = SimpleNamespace(title="VC_14_AVGUST hisobot")
    with patch.object(voice_service, "build_context", new=AsyncMock(return_value="context")), \
            patch.object(voice_service, "_dashboard_context", new=AsyncMock(return_value=("", {}))), \
            patch.object(voice_service, "_organization_context", new=AsyncMock(return_value="directory")), \
            patch.object(voice_service, "_resolve_task_filters", new=AsyncMock(return_value=resolved)), \
            patch.object(voice_service, "_filtered_tasks", new=AsyncMock(return_value=(1, [task]))), \
            patch.object(yandex, "llm", new=AsyncMock(return_value=raw)):
        result = await voice_service.answer_question(
            MagicMock(),
            user=MagicMock(),
            question="14-avgustdagi muddati bor topshiriqlarni ko'rsat",
        )

    assert result["navigation"]["url"] == (
        f"/tasks?scope=auto&deadline_from={current_year}-08-14T00%3A00%3A00"
        f"&deadline_to={current_year}-08-14T23%3A59%3A59"
    )
    assert "VC_14_AVGUST hisobot" in result["answer"]


async def test_ask_rejects_too_short_audio(scenario):
    user = await _load_user(scenario["user_id"])
    client = await _client_for(user)
    try:
        with _allow_all_perms():
            r = await client.post(
                "/v1/voice/ask",
                content=b"\x00" * 100,
                headers={"Content-Type": "application/octet-stream"},
            )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 400
    assert r.json()["detail"] == "audio too short"


async def test_ask_returns_422_when_speech_not_recognized(scenario):
    user = await _load_user(scenario["user_id"])

    async def _empty_stt(pcm, *, sample_rate=16000, lang=None):  # noqa: ARG001
        return ""

    client = await _client_for(user)
    try:
        with _allow_all_perms(), patch.object(
            yandex, "stt", side_effect=_empty_stt
        ), patch.object(
            voice_service, "transcribe_with_openai", new=AsyncMock(return_value=None)
        ):
            r = await client.post(
                "/v1/voice/ask",
                content=PCM,
                headers={"Content-Type": "application/octet-stream"},
            )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 422
    assert r.json()["detail"] == "speech not recognized"


async def test_ask_uses_openai_stt_when_speechkit_returns_no_text():
    request = MagicMock()
    request.body = AsyncMock(return_value=PCM)
    with patch.object(yandex, "stt", new=AsyncMock(return_value=None)), patch.object(
        voice_service,
        "transcribe_with_openai",
        new=AsyncMock(return_value="Qaysi topshiriqlar kechikkan?"),
    ) as openai_stt, patch.object(
        voice_service,
        "answer_question",
        new=AsyncMock(return_value={"answer": "Sizda kechikkan topshiriq bor."}),
    ), patch.object(voice_service, "synthesize", new=AsyncMock(return_value=None)):
        result = await voice_api.voice_ask(
            request, sr=16000, db=MagicMock(), current_user=MagicMock()
        )

    assert result.question == "Qaysi topshiriqlar kechikkan?"
    openai_stt.assert_awaited_once_with(PCM, sample_rate=16000)


async def test_ask_survives_dead_llm_and_tts(scenario):
    """Provayder o'lik bo'lsa ham 200 va foydali lokal xulosa qaytadi."""
    user = await _load_user(scenario["user_id"])

    async def _stt(pcm, *, sample_rate=16000, lang=None):  # noqa: ARG001
        return "Nechta topshiriq bor?"

    async def _dead(*args, **kwargs):  # noqa: ARG001
        return None

    client = await _client_for(user)
    try:
        with _allow_all_perms(), \
                patch.object(yandex, "stt", side_effect=_stt), \
                patch.object(yandex, "llm", side_effect=_dead), \
                patch.object(voice_service, "_openai_answer", new=AsyncMock(return_value=None)), \
                patch.object(yandex, "tts", side_effect=_dead):
            r = await client.post(
                "/v1/voice/ask",
                content=PCM,
                headers={"Content-Type": "application/octet-stream"},
            )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 200
    body = r.json()
    assert body["answer"] != voice_service.LLM_FAILURE_TEXT
    assert "topshiriq" in body["answer"].lower()
    assert body["audio_b64"] is None


async def test_summary_is_derived_from_counts(scenario):
    user = await _load_user(scenario["user_id"])
    spoken: dict[str, str] = {}

    async def _tts(text, *, lang=None, voice=None):  # noqa: ARG001
        spoken["text"] = text
        return b"OggS-fake"

    client = await _client_for(user)
    try:
        with _allow_all_perms(), patch.object(yandex, "tts", side_effect=_tts):
            r = await client.get("/v1/voice/summary")
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 200, r.text
    body = r.json()
    assert "3 ta faol topshiriq" in body["text"]
    assert "1 tasining muddati o'tgan" in body["text"]
    assert "1 tasi shoshilinch" in body["text"]
    # TTS ga raqamlar so'z holida boradi
    assert "uch ta faol topshiriq" in spoken["text"]
    assert "bir tasining muddati o'tgan" in spoken["text"]


async def test_status_reflects_provider_config(scenario):
    user = await _load_user(scenario["user_id"])
    client = await _client_for(user)
    try:
        with patch.object(yandex, "enabled", return_value=False):
            off = await client.get("/v1/voice/status")
        with patch.object(yandex, "enabled", return_value=True):
            on = await client.get("/v1/voice/status")
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert off.json() == {"enabled": False}
    assert on.json() == {"enabled": True}


async def test_context_carries_every_active_task_and_all_cuts(scenario):
    """Kontekst chelaklar emas, topshiriqlarning o'zini va barcha kesimlarni beradi."""
    user = await _load_user(scenario["user_id"])
    async with AsyncSessionLocal() as db:
        snapshot = await ai_service.get_task_snapshot(db, user=user)
        context = await voice_service.build_context(db, user=user)

    c = snapshot["counts"]
    assert c["active_total"] == 3
    assert c["overdue"] == 1
    assert c["urgent"] == 1  # muddati 5 soatdan keyin

    # Ko'lamdagi har bir faol topshiriq ro'yxatda bor
    for title in ("VC_KECHIKKAN hisobot", "VC_YAQIN taqdimot", "VC_SHOSHILINCH kengash"):
        assert title in context
    assert "VC_BEGONA vazifa" not in context

    # Toifa yorliqlari savoldagi so'z bilan solishtirish uchun
    assert "toifa: shoshilinch" in context
    assert "toifa: muddati o'tgan" in context

    # Kesimlar
    assert "=== BO'LIMLAR KESIMI ===" in context
    assert "=== IJROCHILAR KESIMI ===" in context
    assert "Ali Valiyev: faol 3 ta" in context
    assert "Shoshilinch (muddati 24 soat ichida tugaydi): 1" in context


async def test_context_flags_truncation(scenario):
    """Ro'yxat kesilsa, LLM buni bilishi uchun kontekstda yozilishi kerak."""
    user = await _load_user(scenario["user_id"])
    async with AsyncSessionLocal() as db:
        snapshot = await ai_service.get_task_snapshot(db, user=user)

    assert snapshot["tasks_truncated"] is False
    truncated = {**snapshot, "tasks": snapshot["tasks"][:1], "tasks_truncated": True}
    assert "jami 3 tadan birinchi 1 tasi" in ai_service.render_task_context(truncated)
