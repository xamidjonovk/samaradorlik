"""Telegram linking — HTTP API (samaradorlik-47k.2 / TG-2).

Two authenticated endpoints backing the link screen: init issues the deeplink,
status is polled while the user completes the handshake inside Telegram.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status as http_status
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user
from app.domains.telegram import service
from app.domains.telegram.models import TelegramLinkStatus
from app.domains.telegram.schemas import (
    LinkInitRequest,
    LinkInitResponse,
    LinkStatusResponse,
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
