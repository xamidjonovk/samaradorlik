"""Voice → task via the Virtual Office pipeline (samaradorlik-0z6.3 / TGP2-3).

A manager's voice message must produce exactly the tasks the web Virtual
Office screen would produce from the same audio. So this module contains no
STT, no extraction and no assignment logic — it recreates the two things the
web route does around `service.run_audio` and nothing more:

  1. gate on `VIRTUAL_OFFICE_MANAGE` (the web route's `_MANAGE` dependency);
  2. create a `VoSession`, park the audio in MinIO, and spawn `run_audio`,
     which transcribes, extracts and auto-assigns into real tasks.

The permission check calls `perm_service.has_permission` directly rather than
the `require_permission` FastAPI dependency: the dependency is only a wrapper
that resolves `current_user`/`db` from a request and then calls this same
function, and there is no request here. The underlying DB-backed rule — and
therefore the answer — is identical.
"""
from __future__ import annotations

import logging

import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.permissions import service as perm_service
from app.domains.users.models import User
from app.domains.virtual_office import membership, service as vo_service
from app.domains.virtual_office.models import VoSession
from app.shared.core.config import settings
from app.shared.core.rbac import Permission
from app.shared.storage import put_object

logger = logging.getLogger(__name__)


class VoiceError(Exception):
    """User-facing precondition failure (rendered verbatim by the bot)."""


async def can_create_tasks(db: AsyncSession, user: User) -> bool:
    """True when `user` holds VIRTUAL_OFFICE_MANAGE.

    Same check the web VO routes enforce via `Depends(_MANAGE)`.
    """
    redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        return await perm_service.has_permission(
            user, Permission.VIRTUAL_OFFICE_MANAGE, db=db, redis=redis
        )
    finally:
        try:
            await redis.aclose()
        except Exception:  # noqa: BLE001 — close failure must not block the action
            logger.debug("redis close failed", exc_info=True)


async def start_session(
    db: AsyncSession, *, user: User, audio: bytes, mime: str
) -> VoSession:
    """Create the VO session and kick off background processing.

    Mirrors `POST /virtual-office/sessions/audio`. Returns as soon as the
    pipeline is spawned — task creation happens in the background, exactly as
    it does for the web client, so the bot replies "processing" rather than
    blocking on Gemini.
    """
    if not audio:
        raise VoiceError("Audio boʻsh")

    members = await membership.assignable_members(db, user)
    if not members:
        raise VoiceError("Ofisda aʼzo yoʻq — topshiriq belgilab boʻlmaydi")

    sess = VoSession(
        creator_id=user.id,
        source_type="audio",
        status="processing",
        source_filename="telegram_voice.ogg",
    )
    db.add(sess)
    await db.flush()

    key = f"vo/{sess.id}/telegram_voice.ogg"
    try:
        put_object(key, audio, content_type=mime)
        sess.source_key = key
    except Exception as exc:  # noqa: BLE001 — storage outage
        sess.status = "failed"
        sess.error_message = str(exc)[:1000]
        await db.commit()
        raise VoiceError("Audioni saqlab boʻlmadi") from exc

    sess.status = "transcribing"
    await db.commit()

    vo_service.spawn(vo_service.run_audio(sess.id, user.id, audio, mime))
    logger.info("telegram voice session %s started by %s", sess.id, user.id)
    return sess
