"""WS meeting heartbeat — session-scoped channel for the Gemini batch flow.

Projects: projects-xqyx

Architecture
------------
Browser opens WS /ws/meeting/{session_id}?token=...
  - On message "ping": update audio_sessions.last_heartbeat_at, respond "pong"
  - On disconnect: start grace timer keyed by session_id
  - Reconnect (same session_id): cancel existing grace timer

Grace timer expiry calls finalize.publish_finalize_signal(session_id).

In-process registry: { session_id (str) → asyncio.Task }

Backend restart recovery: on startup the API scans sessions in RECORDING state
with last_heartbeat_at older than heartbeat_grace_seconds and publishes finalize
signals for them.
"""
from __future__ import annotations

import asyncio
import logging
import uuid

logger = logging.getLogger(__name__)

# In-process grace timer registry: session_id → asyncio.Task
_grace_timers: dict[str, asyncio.Task] = {}


def cancel_grace_timer(session_id: str) -> bool:
    """Cancel an existing grace timer for session_id. Returns True if cancelled."""
    task = _grace_timers.pop(session_id, None)
    if task is not None and not task.done():
        task.cancel()
        logger.info("Grace timer cancelled for session=%s (reconnect)", session_id)
        return True
    return False


def start_grace_timer(session_id: str, grace_seconds: int) -> None:
    """Start a grace timer that fires publish_finalize_signal after grace_seconds."""
    cancel_grace_timer(session_id)  # cancel any existing timer

    async def _grace_task():
        try:
            logger.info(
                "Grace timer started session=%s grace=%ds",
                session_id, grace_seconds,
            )
            await asyncio.sleep(grace_seconds)
            logger.info(
                "Grace timer expired session=%s — publishing finalize signal",
                session_id,
            )
            from app.domains.audio.finalize import publish_finalize_signal
            await publish_finalize_signal(session_id, trigger="heartbeat_grace")
        except asyncio.CancelledError:
            logger.debug("Grace timer cancelled (clean) session=%s", session_id)
        except Exception as exc:
            logger.error(
                "Grace timer error session=%s: %s", session_id, exc
            )
        finally:
            _grace_timers.pop(session_id, None)

    loop = asyncio.get_event_loop()
    _grace_timers[session_id] = loop.create_task(_grace_task())


async def recover_stale_sessions() -> None:
    """Sweep sessions in RECORDING state whose heartbeat has expired.

    Called at API startup so a backend restart doesn't strand in-flight sessions.
    """
    from app.shared.db.session import AsyncSessionLocal
    from app.domains.audio.models import AudioSession, AudioSessionStatus
    from app.domains.audio.finalize import publish_finalize_signal
    from sqlalchemy import select
    from datetime import datetime, timezone, timedelta

    logger.info("Running stale session recovery sweep")
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(AudioSession).where(
                AudioSession.status == AudioSessionStatus.RECORDING,
            )
        )
        sessions = result.scalars().all()

    now = datetime.now(timezone.utc)
    count = 0
    for session in sessions:
        if session.last_heartbeat_at is None:
            # No heartbeat recorded — skip (session never had WS open)
            continue

        grace = session.heartbeat_grace_seconds or 120
        # Make heartbeat tz-aware if needed
        hb = session.last_heartbeat_at
        if hb.tzinfo is None:
            hb = hb.replace(tzinfo=timezone.utc)

        elapsed = (now - hb).total_seconds()
        if elapsed > grace:
            logger.info(
                "Stale session found session=%s last_heartbeat=%s elapsed=%.0fs grace=%ds — publishing finalize",
                session.id, session.last_heartbeat_at, elapsed, grace,
            )
            await publish_finalize_signal(str(session.id), trigger="heartbeat_grace")
            count += 1

    logger.info("Stale session recovery complete — published %d finalize signals", count)
