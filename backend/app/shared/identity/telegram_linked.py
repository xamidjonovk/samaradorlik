"""Derived `telegram_linked` flag shared by the users and auth response schemas.

`users.telegram_user_id` is the durable record of a completed Telegram
handshake, but it is an internal id and is never exposed to clients. What the
client needs is the boolean: is this account linked? Both `UserOut`
(/users/me) and `UserBrief` (/auth/login) carry it, so the derivation lives
here rather than being duplicated per schema module (samaradorlik-qdt.1).

Pure Pydantic/stdlib — no app.domains imports, so app.shared stays inside
import-linter contract 1.
"""
from __future__ import annotations


class WithTelegramLinked:
    """Read-through proxy over an ORM User adding a derived `telegram_linked`.

    Pydantic's from_attributes path reads attributes off the source object.
    `telegram_linked` is derived rather than a column, so it is supplied by
    this proxy instead of being written onto the SQLAlchemy row — assigning to
    the row would dirty the session and risk an unintended UPDATE on flush.
    """

    __slots__ = ("_row",)

    def __init__(self, row):
        self._row = row

    @property
    def telegram_linked(self) -> bool:
        return getattr(self._row, "telegram_user_id", None) is not None

    def __getattr__(self, name):
        return getattr(self._row, name)


def derive_telegram_linked(data):
    """Pydantic `mode="before"` model-validator body.

    Handles both construction paths, because call sites are split between
    `Model.from_user(row)` and bare `Model.model_validate(row)`; deriving the
    flag in only one of them would leave the other silently reporting False.
    An explicit `telegram_linked` already present in a dict always wins.
    """
    if isinstance(data, dict):
        if "telegram_linked" not in data and "telegram_user_id" in data:
            return {
                **data,
                "telegram_linked": data.get("telegram_user_id") is not None,
            }
        return data
    if hasattr(data, "telegram_user_id") and not hasattr(data, "telegram_linked"):
        return WithTelegramLinked(data)
    return data
