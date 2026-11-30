"""Telegram linking — HTTP API (samaradorlik-47k.2 / TG-2).

Two authenticated endpoints back the link screen: init issues the deeplink,
status is polled while the user completes the handshake inside Telegram.

A third, *unauthenticated* endpoint backs the Mini App: when the site is opened
inside Telegram it exchanges a signed `initData` blob for a normal session. It
is unauthenticated in the sense that it carries no bearer token — the bot-token
HMAC over `initData` is the credential, and it is only accepted for a Telegram
account that already completed the linking handshake, so it grants no access
that the linked user did not already have.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status as http_status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user
from app.domains.telegram import miniapp, service
from app.domains.telegram.models import TelegramLinkStatus
from app.domains.telegram.schemas import (
    LinkInitRequest,
    LinkInitResponse,
    LinkStatusResponse,
    MiniAppAuthRequest,
)
from app.domains.users.models import User
from app.shared.core.config import settings
from app.shared.db.session import get_db

router = APIRouter(prefix="/telegram", tags=["telegram"])


@router.post("/link/init", response_model=LinkInitResponse)
async def init_link(
    payload: LinkInitRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LinkInitResponse:
    """Issue a single-use deeplink binding this user to the supplied phone."""
    if not settings.TELEGRAM_BOT_USERNAME:
        # Without a bot username the deeplink would be malformed; fail loudly
        # rather than handing the client a t.me/?start=... dead link.
        raise HTTPException(
            status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Telegram bot is not configured",
        )

    link = await service.issue_token(db, current_user.id, payload.phone)
    return LinkInitResponse(
        deeplink=service.build_deeplink(link.token),
        token=link.token,
        expires_at=link.expires_at,
    )


@router.get("/link/status", response_model=LinkStatusResponse)
async def link_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LinkStatusResponse:
    """Current link state for the caller — polled by the link screen."""
    # users.telegram_user_id is the durable truth: it survives even if the
    # handshake row is later superseded by a relink attempt.
    if current_user.telegram_user_id is not None:
        link = await service.get_status(db, current_user)
        return LinkStatusResponse(
            status=TelegramLinkStatus.LINKED,
            linked=True,
            phone=link.phone if link else None,
            expires_at=None,
        )

    link = await service.get_status(db, current_user)
    if link is None:
        return LinkStatusResponse(status=None, linked=False)

    return LinkStatusResponse(
        status=link.status,
        linked=link.status == TelegramLinkStatus.LINKED,
        phone=link.phone,
        expires_at=link.expires_at if link.status == TelegramLinkStatus.PENDING else None,
    )


#: Every failure below answers with this one string. Distinguishing "bad
#: signature" from "unknown account" would tell a prober which Telegram ids are
#: registered, and the Mini App can do nothing different in either case.
_MINIAPP_DENIED = "Telegram orqali kirish amalga oshmadi"


@router.post("/miniapp/auth")
async def miniapp_auth(
    payload: MiniAppAuthRequest,
    db: AsyncSession = Depends(get_db),
):
    """Exchange verified Mini App `initData` for a normal session.

    Returns the same `TokenResponse` shape as `POST /auth/login`, so the web
    client stores the result through its existing token path.

    Two accounts are deliberately refused even with a valid signature:
    `must_change_password` (a temp admin-set password must be rotated through
    the web form) and `totp_enabled` (the second factor cannot be waived just
    because the browser is embedded in Telegram). Both are told to sign in
    normally rather than silently downgraded.
    """
    # Imported here, not at module scope: auth.api imports a wide slice of the
    # auth domain, and pulling it in eagerly makes telegram → auth → telegram
    # cycles trivially easy to introduce later.
    from app.domains.auth.api import _get_redis, _issue_session_tokens
    from app.domains.auth.policy import get_token_policy

    try:
        fields = miniapp.verify_init_data(
            payload.init_data,
            settings.TELEGRAM_BOT_TOKEN,
            max_age_sec=settings.TELEGRAM_INITDATA_MAX_AGE_SEC,
        )
        tg_user_id = miniapp.telegram_user_id(fields)
    except miniapp.InitDataError:
        raise HTTPException(
            status_code=http_status.HTTP_401_UNAUTHORIZED, detail=_MINIAPP_DENIED
        )

    result = await db.execute(
        select(User).where(
            User.telegram_user_id == tg_user_id,
            User.is_active == True,  # noqa: E712 — SQL boolean, not identity
            User.deleted_at.is_(None),
        )
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=http_status.HTTP_401_UNAUTHORIZED, detail=_MINIAPP_DENIED
        )

    if user.must_change_password or user.totp_enabled:
        raise HTTPException(
            status_code=http_status.HTTP_403_FORBIDDEN,
            detail="Bu hisob uchun brauzerdan login qiling",
        )

    policy = await get_token_policy(db)
    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()

    return await _issue_session_tokens(_get_redis(), user, policy, mobile=True)
