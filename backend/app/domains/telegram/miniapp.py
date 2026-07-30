"""Telegram Mini App `initData` verification (bot-token HMAC).

When the web app is opened from inside Telegram, `window.Telegram.WebApp`
hands the page an `initData` query string signed by Telegram with the bot
token. Verifying that signature proves *Telegram* vouches for the identity, so
a user who has already completed the linking handshake can be signed in without
typing a password.

The algorithm is fixed by Telegram (Bot API, "Validating data received via the
Mini App") and any deviation silently accepts forgeries, so it is implemented
literally:

    data_check_string = "\\n".join(sorted(f"{k}={v}" for k != "hash"))
    secret_key        = HMAC_SHA256(key=b"WebAppData", msg=bot_token)
    expected          = HMAC_SHA256(key=secret_key, msg=data_check_string).hex()

Three details that are easy to get wrong and are load-bearing here:

* the *values* go into the check string percent-decoded, but nothing is
  re-encoded — `user` is a raw JSON blob and must stay byte-identical;
* `signature` is excluded alongside `hash`. Telegram added it for third-party
  Ed25519 validation; leaving it in the check string breaks every payload from
  a client that sends it;
* the comparison uses `hmac.compare_digest`, not `==`, so a wrong hash cannot
  be recovered a byte at a time from response timing.

`auth_date` freshness is enforced too: a signature stays valid forever, so an
initData string leaked from a browser history would otherwise be a permanent
credential.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from urllib.parse import parse_qsl

logger = logging.getLogger(__name__)

#: Fields Telegram itself signs but excludes from the check string.
_EXCLUDED = ("hash", "signature")


class InitDataError(Exception):
    """initData is malformed, unsigned, forged or stale."""


def _check_string(fields: dict[str, str]) -> str:
    return "\n".join(
        f"{key}={fields[key]}" for key in sorted(fields) if key not in _EXCLUDED
    )


def verify_init_data(
    init_data: str, bot_token: str, *, max_age_sec: int | None = None
) -> dict:
    """Return the parsed, verified initData fields.

    Raises `InitDataError` on any failure — callers map that to a 401 without
    distinguishing the cause, since telling a caller *why* their forgery failed
    is free help.
    """
    if not bot_token:
        raise InitDataError("telegram bot token is not configured")
    if not init_data:
        raise InitDataError("empty initData")

    # keep_blank_values: an empty `start_param=` is still part of the signature.
    fields = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=False))
    received = fields.get("hash")
    if not received:
        raise InitDataError("initData has no hash")

    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(
        secret_key, _check_string(fields).encode(), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(expected, received):
        raise InitDataError("initData signature mismatch")

    if max_age_sec:
        try:
            auth_date = int(fields.get("auth_date", "0"))
        except ValueError as exc:
            raise InitDataError("initData has a malformed auth_date") from exc
        # Only staleness is rejected. A clock skew that puts auth_date slightly
        # in the future is the user's device being fast, not an attack.
        if auth_date <= 0 or time.time() - auth_date > max_age_sec:
            raise InitDataError("initData is stale")

    return fields


def telegram_user_id(fields: dict) -> int:
    """Pull `user.id` out of verified initData fields."""
    raw = fields.get("user")
    if not raw:
        raise InitDataError("initData carries no user")
    try:
        user = json.loads(raw)
        return int(user["id"])
    except (ValueError, TypeError, KeyError) as exc:
        raise InitDataError("initData user is malformed") from exc
