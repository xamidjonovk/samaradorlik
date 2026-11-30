"""Telegram linking — request/response schemas (samaradorlik-47k.2 / TG-2)."""
from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.domains.telegram.models import TelegramLinkStatus


#: Canonical stored form: +998 followed by exactly 9 digits.
UZ_PHONE_RE = re.compile(r"^\+998\d{9}$")


def normalize_phone(raw: str) -> str:
    """Normalize a user- or Telegram-supplied phone to `+998#########`.

    Telegram reports contact phone numbers without a leading `+` (e.g.
    `998901234567`), while the web/mobile mask yields `+998 90 123 45 67`.
    Both must compare equal, so strip every non-digit and re-apply the prefix.

    Raises ValueError when the result is not a valid UZ mobile number.
    """
    digits = re.sub(r"\D", "", raw or "")
    # Tolerate national-format entry (9 digits) and 998-prefixed (12 digits).
    if len(digits) == 9:
        digits = "998" + digits
    elif len(digits) == 12 and digits.startswith("998"):
        pass
    else:
        raise ValueError("Phone must be an Uzbek number in +998######### format")
    normalized = "+" + digits
    if not UZ_PHONE_RE.match(normalized):
        raise ValueError("Phone must be an Uzbek number in +998######### format")
    return normalized


class LinkInitRequest(BaseModel):
    phone: str = Field(..., description="Uzbek phone, any mask; stored as +998#########")

    @field_validator("phone")
    @classmethod
    def _normalize(cls, v: str) -> str:
        return normalize_phone(v)


class LinkInitResponse(BaseModel):
    """Deeplink the client renders as a button + QR code."""

    deeplink: str
    token: str
    expires_at: datetime


class LinkStatusResponse(BaseModel):
    #: None when the user has never initiated a link.
    status: TelegramLinkStatus | None = None
    linked: bool = False
    phone: str | None = None
    expires_at: datetime | None = None


class MiniAppAuthRequest(BaseModel):
    """Raw `window.Telegram.WebApp.initData` query string, verbatim.

    Not parsed client-side on purpose: the signature covers the exact bytes
    Telegram produced, so any re-serialisation on the way here would invalidate
    a legitimate payload.
    """

    init_data: str = Field(..., min_length=1, max_length=8192)
