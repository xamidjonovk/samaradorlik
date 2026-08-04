"""Telegram account linking — service + API tests (samaradorlik-47k.2 / TG-2)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, update

from app.domains.auth.deps import get_current_user
from app.domains.telegram import service
from app.domains.telegram.models import TelegramLink, TelegramLinkStatus
from app.domains.telegram.schemas import normalize_phone
from app.domains.users.models import User
from app.main import app
from app.shared.core.config import settings
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal

pytestmark = pytest.mark.asyncio


PHONE = "+998901234567"
OTHER_PHONE = "+998907654321"


@pytest.fixture
async def users():
    u1_id = uuid.uuid4()
    u2_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        for uid, tag in ((u1_id, "tg_u1"), (u2_id, "tg_u2")):
            db.add(
                User(
                    id=uid,
                    username=f"{tag}_{uid.hex[:6]}",
                    email=f"{tag}_{uid.hex[:6]}@t.test",
                    full_name=f"TG {tag}",
                    hashed_password="x",
                    role=Role.XODIM,
                    score=0,
                )
            )
        await db.commit()

    yield {"u1": u1_id, "u2": u2_id}

    async with AsyncSessionLocal() as db:
        await db.execute(delete(TelegramLink).where(TelegramLink.user_id.in_([u1_id, u2_id])))
        await db.execute(delete(User).where(User.id.in_([u1_id, u2_id])))
        await db.commit()


async def _get_user(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return (await db.execute(select(User).where(User.id == uid))).scalar_one()


# ---- phone normalization ---------------------------------------------------


def test_normalize_phone_accepts_masked_and_bare_forms():
    # Web mask, Telegram's no-plus form, and national 9-digit entry all
    # collapse to the same canonical value.
    assert normalize_phone("+998 90 123 45 67") == PHONE
    assert normalize_phone("998901234567") == PHONE
    assert normalize_phone("901234567") == PHONE
    assert normalize_phone("+998-90-123-45-67") == PHONE


def test_normalize_phone_rejects_invalid():
    for bad in ["", "12345", "+79001234567", "9981234567890123"]:
        with pytest.raises(ValueError):
            normalize_phone(bad)


# ---- service ---------------------------------------------------------------


async def test_issue_token_creates_pending_link(users):
    async with AsyncSessionLocal() as db:
        link = await service.issue_token(db, users["u1"], "+998 90 123 45 67")

    assert link.status == TelegramLinkStatus.PENDING
    assert link.phone == PHONE
    assert link.telegram_user_id is None
    assert 0 < len(link.token) <= 32
    assert not link.is_expired()
    assert service.build_deeplink(link.token).endswith(f"?start={link.token}")


async def test_issue_token_supersedes_previous_pending(users):
    async with AsyncSessionLocal() as db:
        first = await service.issue_token(db, users["u1"], PHONE)
        second = await service.issue_token(db, users["u1"], PHONE)

    assert first.token != second.token

    async with AsyncSessionLocal() as db:
        # The old deeplink must stop working the moment a new one is issued.
        with pytest.raises(service.TokenExpired):
            await service.resolve_token(db, first.token)
        alive = await service.resolve_token(db, second.token)
        assert alive.id == second.id


async def test_resolve_token_unknown(users):
    async with AsyncSessionLocal() as db:
        with pytest.raises(service.TokenNotFound):
            await service.resolve_token(db, "does-not-exist")


async def test_resolve_token_expired_marks_row(users):
    async with AsyncSessionLocal() as db:
        link = await service.issue_token(db, users["u1"], PHONE)
        # Backdate past the TTL rather than sleeping.
        link.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        await db.commit()

        with pytest.raises(service.TokenExpired):
            await service.resolve_token(db, link.token)

    async with AsyncSessionLocal() as db:
        row = (
            await db.execute(select(TelegramLink).where(TelegramLink.id == link.id))
        ).scalar_one()
        assert row.status == TelegramLinkStatus.EXPIRED


async def test_verify_and_bind_success(users):
    async with AsyncSessionLocal() as db:
        link = await service.issue_token(db, users["u1"], PHONE)
        # Telegram sends the phone with no '+'.
        bound = await service.verify_and_bind(db, link.token, 55501, "998901234567")

    assert bound.status == TelegramLinkStatus.LINKED
    assert bound.telegram_user_id == 55501

    user = await _get_user(users["u1"])
    assert user.telegram_user_id == 55501


async def test_token_is_single_use(users):
    async with AsyncSessionLocal() as db:
        link = await service.issue_token(db, users["u1"], PHONE)
        await service.verify_and_bind(db, link.token, 55502, PHONE)

    async with AsyncSessionLocal() as db:
        # Replaying the same deeplink must not rebind.
        with pytest.raises(service.TokenAlreadyUsed):
            await service.verify_and_bind(db, link.token, 55599, PHONE)


async def test_phone_mismatch_rejects_but_keeps_pending(users):
    async with AsyncSessionLocal() as db:
        link = await service.issue_token(db, users["u1"], PHONE)
        with pytest.raises(service.PhoneMismatch):
            await service.verify_and_bind(db, link.token, 55503, OTHER_PHONE)

    user = await _get_user(users["u1"])
    assert user.telegram_user_id is None

    async with AsyncSessionLocal() as db:
        row = (
            await db.execute(select(TelegramLink).where(TelegramLink.id == link.id))
        ).scalar_one()
        # Still usable — the user gets to retry with the right contact.
        assert row.status == TelegramLinkStatus.PENDING

        bound = await service.verify_and_bind(db, link.token, 55503, PHONE)
        assert bound.status == TelegramLinkStatus.LINKED


async def test_unparseable_shared_contact_is_mismatch(users):
    async with AsyncSessionLocal() as db:
        link = await service.issue_token(db, users["u1"], PHONE)
        with pytest.raises(service.PhoneMismatch):
            await service.verify_and_bind(db, link.token, 55504, "not-a-phone")


async def test_telegram_account_cannot_bind_to_two_users(users):
    async with AsyncSessionLocal() as db:
        l1 = await service.issue_token(db, users["u1"], PHONE)
        await service.verify_and_bind(db, l1.token, 55505, PHONE)

    async with AsyncSessionLocal() as db:
        l2 = await service.issue_token(db, users["u2"], OTHER_PHONE)
        with pytest.raises(service.AlreadyLinked):
            await service.verify_and_bind(db, l2.token, 55505, OTHER_PHONE)


async def test_rebinding_same_telegram_account_to_same_user_is_allowed(users):
    """Relink after a phone change must not trip the AlreadyLinked guard."""
    async with AsyncSessionLocal() as db:
        l1 = await service.issue_token(db, users["u1"], PHONE)
        await service.verify_and_bind(db, l1.token, 55506, PHONE)

    async with AsyncSessionLocal() as db:
        l2 = await service.issue_token(db, users["u1"], OTHER_PHONE)
        bound = await service.verify_and_bind(db, l2.token, 55506, OTHER_PHONE)
        assert bound.status == TelegramLinkStatus.LINKED


async def test_get_status_none_before_any_link(users):
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.id == users["u1"]))).scalar_one()
        assert await service.get_status(db, user) is None


# ---- API -------------------------------------------------------------------


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.fixture(autouse=True)
def _bot_username(monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_USERNAME", "test_bot", raising=False)
    yield
    app.dependency_overrides.pop(get_current_user, None)


async def test_api_init_returns_deeplink(users):
    user = await _get_user(users["u1"])
    async with await _client_for(user) as client:
        r = await client.post("/v1/telegram/link/init", json={"phone": "+998 90 123 45 67"})

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["deeplink"] == f"https://t.me/test_bot?start={body['token']}"


async def test_api_init_rejects_bad_phone(users):
    user = await _get_user(users["u1"])
    async with await _client_for(user) as client:
        r = await client.post("/v1/telegram/link/init", json={"phone": "12345"})
    assert r.status_code == 422


async def test_api_status_lifecycle(users):
    user = await _get_user(users["u1"])
    async with await _client_for(user) as client:
        r = await client.get("/v1/telegram/link/status")
        assert r.status_code == 200
        assert r.json()["linked"] is False
        assert r.json()["status"] is None

        init = (
            await client.post("/v1/telegram/link/init", json={"phone": PHONE})
        ).json()

        r = await client.get("/v1/telegram/link/status")
        assert r.json()["status"] == TelegramLinkStatus.PENDING.value
        assert r.json()["linked"] is False

        async with AsyncSessionLocal() as db:
            await service.verify_and_bind(db, init["token"], 55507, PHONE)

        # Re-read the user so the dependency override sees telegram_user_id set.
        linked_user = await _get_user(users["u1"])
        app.dependency_overrides[get_current_user] = lambda: linked_user
        r = await client.get("/v1/telegram/link/status")
        assert r.json()["linked"] is True
        assert r.json()["status"] == TelegramLinkStatus.LINKED.value


async def test_api_init_503_without_bot_username(users, monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_USERNAME", "", raising=False)
    user = await _get_user(users["u1"])
    async with await _client_for(user) as client:
        r = await client.post("/v1/telegram/link/init", json={"phone": PHONE})
    assert r.status_code == 503


# ---- telegram_linked gate flag (samaradorlik-qdt.1) ------------------------


async def test_me_exposes_telegram_linked_flag(users):
    """/users/me carries the derived flag the first-login gate reads.

    Distinct from GET /telegram/link/status (asserted above), which stays the
    source of truth for the link screen's own polling. The bind handshake is
    covered by test_api_status_lifecycle; here the column is set directly so
    the assertion is about the schema derivation alone.
    """
    user = await _get_user(users["u1"])
    async with await _client_for(user) as client:
        r = await client.get("/v1/users/me")
        assert r.status_code == 200
        assert r.json()["telegram_linked"] is False
        # The legacy free-text profile field must not be conflated with it.
        assert r.json()["telegram"] is None

        async with AsyncSessionLocal() as db:
            await db.execute(
                update(User)
                .where(User.id == users["u1"])
                .values(telegram_user_id=55508)
            )
            await db.commit()

        linked_user = await _get_user(users["u1"])
        app.dependency_overrides[get_current_user] = lambda: linked_user
        r = await client.get("/v1/users/me")
        assert r.json()["telegram_linked"] is True


async def test_user_out_derives_linked_on_both_build_paths():
    """UserOut.from_user and bare model_validate must agree.

    Call sites are split between the two (admin.py and taskflow/api.py use
    model_validate directly), so deriving the flag in only one would leave
    those endpoints silently reporting False.
    """
    from app.domains.auth.schemas import UserBrief
    from app.domains.users.schemas import UserOut

    # Built detached, so column defaults that Postgres would supply on flush
    # are set by hand here — this test is about the derived flag only.
    row = User(
        id=uuid.uuid4(),
        username="probe",
        email="probe@t.test",
        full_name="Probe",
        hashed_password="x",
        role=Role.XODIM,
        score=0,
        level=9,
        is_active=True,
        totp_enabled=False,
        must_change_password=False,
        can_send_manual_fcm=False,
        assignment_locked=False,
        created_at=datetime.now(timezone.utc),
    )

    row.telegram_user_id = None
    assert UserOut.from_user(row).telegram_linked is False
    assert UserOut.model_validate(row).telegram_linked is False
    assert UserBrief.model_validate(row).telegram_linked is False

    row.telegram_user_id = 4242
    assert UserOut.from_user(row).telegram_linked is True
    assert UserOut.model_validate(row).telegram_linked is True
    assert UserBrief.model_validate(row).telegram_linked is True


# ---- pending-by-phone fallback (bot restart) --------------------------------


async def test_find_pending_by_phone_returns_live_link(users):
    """Bot xotirasidagi token yo'qolganda ishlatiladigan zaxira yo'l.

    `/start <token>` dan keyin bot qayta ishga tushsa, kontakt kelganida
    chat_id -> token xaritasi bo'sh bo'ladi. Shunda havola ulashilgan raqam
    bo'yicha topiladi — aks holda foydalanuvchi to'g'ri havola bilan ham
    «bog'lanmagan» degan javob olardi.
    """
    async with AsyncSessionLocal() as db:
        link = await service.issue_token(db, users["u1"], PHONE)

    async with AsyncSessionLocal() as db:
        # Telegram sends the phone with no '+'.
        found = await service.find_pending_by_phone(db, "998901234567")
        assert found is not None
        assert found.token == link.token


async def test_find_pending_by_phone_ignores_expired_and_unknown(users):
    async with AsyncSessionLocal() as db:
        link = await service.issue_token(db, users["u1"], PHONE)
        link.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        await db.commit()

    async with AsyncSessionLocal() as db:
        assert await service.find_pending_by_phone(db, PHONE) is None
        # Hech qachon havola olinmagan raqam.
        assert await service.find_pending_by_phone(db, OTHER_PHONE) is None
        # Yaroqsiz raqam xato ko'tarmaydi, shunchaki topilmaydi.
        assert await service.find_pending_by_phone(db, "salom") is None


async def test_find_pending_by_phone_takes_the_newest(users):
    """Raqam bo'yicha faqat eng oxirgi tirik havola qaytadi."""
    async with AsyncSessionLocal() as db:
        await service.issue_token(db, users["u1"], PHONE)
        second = await service.issue_token(db, users["u1"], PHONE)

    async with AsyncSessionLocal() as db:
        found = await service.find_pending_by_phone(db, PHONE)
        assert found is not None
        assert found.token == second.token


async def test_phone_mismatch_reports_expected_number(users):
    """Xato xabari qaysi raqam kutilganini ayta olishi kerak."""
    async with AsyncSessionLocal() as db:
        link = await service.issue_token(db, users["u1"], PHONE)
        with pytest.raises(service.PhoneMismatch) as exc:
            await service.verify_and_bind(db, link.token, 55510, OTHER_PHONE)
        assert exc.value.expected == PHONE
