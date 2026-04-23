"""Helpers for per-user refresh-token tracking + forced session revocation.

Refresh tokens are stored in Redis as `refresh:{token[:32]} → user_id`.
We mirror each user's set of live refresh prefixes in `user_refresh:{uid}`
so we can enumerate + delete them when an admin deactivates or soft-deletes
the account. Access tokens are invalidated via the `token_version` column
on users (bumped on revoke; mismatched `v` claim → 401 in get_current_user).
"""
from __future__ import annotations

from uuid import UUID

import redis.asyncio as aioredis


def _user_set_key(user_id: str | UUID) -> str:
    return f"user_refresh:{user_id}"


def refresh_prefix(refresh_token: str) -> str:
    return refresh_token[:32]


async def track_refresh(
    redis_client: aioredis.Redis, user_id: str | UUID, refresh_token: str
) -> None:
    await redis_client.sadd(_user_set_key(user_id), refresh_prefix(refresh_token))


async def untrack_refresh(
    redis_client: aioredis.Redis, user_id: str | UUID, refresh_token: str
) -> None:
    await redis_client.srem(_user_set_key(user_id), refresh_prefix(refresh_token))


async def revoke_all_sessions(
    redis_client: aioredis.Redis, user_id: str | UUID
) -> int:
    """Delete every tracked refresh token for a user. Returns count revoked."""
    key = _user_set_key(user_id)
    prefixes = await redis_client.smembers(key)
    if not prefixes:
        await redis_client.delete(key)
        return 0
    pipe = redis_client.pipeline()
    for p in prefixes:
        pipe.delete(f"refresh:{p}")
    pipe.delete(key)
    await pipe.execute()
    return len(prefixes)
