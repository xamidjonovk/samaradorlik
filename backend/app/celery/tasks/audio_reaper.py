"""Celery beat task: reap stuck audio_sessions left in status=recording.

Background
----------
When a browser tab is closed or the network drops mid-recording, the client
never sends ``PATCH /sessions/{id}/end``.  These sessions stay in status=recording
forever, blocking dashboards and occupying resources.

Algorithm
---------
Every 60 seconds, find ``AudioSession`` rows where:

  1. status = 'recording'
  2. last activity > AUDIO_SESSION_IDLE_REAP_SECONDS ago

"Last activity" is defined as:
  - MAX(AudioChunk.created_at) for the session, if any chunks exist
  - Otherwise AudioSession.started_at (fallback: AudioSession.created_at)

Sessions that satisfy both conditions are marked ``status=error`` and
``ended_at=now()`` in a single UPDATE transaction.  Each reaped session id and
its last-activity timestamp are logged for observability.

Sessions with recent chunk activity are NOT touched — the active recorder keeps
streaming and its last-chunk timestamp will be within the idle window.

Configuration
-------------
``AUDIO_SESSION_IDLE_REAP_SECONDS`` (env var, default 300 = 5 minutes)
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone

from celery import shared_task

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _run(coro):
    """Run a coroutine in a fresh event loop (Celery task context).

    Mirrors the same helper in stt_worker.py — kept local to avoid coupling.

    The shared `app.shared.db.session.engine` is a module-level singleton
    whose asyncpg pool caches connections bound to whichever loop created
    them. This task gets a brand-new loop every Beat tick, so a connection
    pooled on a previous tick raises "Future ... attached to a different
    loop" once checked out again here. Disposing the pool — in the same loop,
    before it closes — clears those stale connections; the engine itself
    stays usable and lazily reconnects on the next tick.
    """
    from app.shared.db.session import engine

    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.run_until_complete(engine.dispose())
        loop.close()


def _idle_threshold_seconds() -> int:
    """Return the idle threshold in seconds from env or default (300)."""
    try:
        return int(os.environ.get("AUDIO_SESSION_IDLE_REAP_SECONDS", "300"))
    except (ValueError, TypeError):
        logger.warning(
            "AUDIO_SESSION_IDLE_REAP_SECONDS is not a valid integer — using 300"
        )
        return 300


# ---------------------------------------------------------------------------
# Async core
# ---------------------------------------------------------------------------

async def _reap_idle_sessions() -> int:
    """Mark idle recording sessions as error.

    Returns the number of sessions reaped.
    """
    from app.shared.db.session import AsyncSessionLocal
    from app.domains.audio.models import AudioSession, AudioChunk, AudioSessionStatus
    from sqlalchemy import select, func, update
    from datetime import timedelta

    threshold_seconds = _idle_threshold_seconds()
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=threshold_seconds)

    logger.debug(
        "Reaper: scanning for recording sessions idle since %s (threshold=%ds)",
        cutoff.isoformat(), threshold_seconds,
    )

    async with AsyncSessionLocal() as db:
        # --- Step 1: find candidate sessions (status=recording) ---
        candidate_result = await db.execute(
            select(AudioSession).where(
                AudioSession.status == AudioSessionStatus.RECORDING
            )
        )
        candidates: list[AudioSession] = list(candidate_result.scalars().all())

        if not candidates:
            logger.debug("Reaper: no recording sessions found")
            return 0

        candidate_ids = [s.id for s in candidates]

        # --- Step 2: find max chunk created_at per candidate session ---
        chunk_result = await db.execute(
            select(
                AudioChunk.session_id,
                func.max(AudioChunk.created_at).label("last_chunk_at"),
            )
            .where(AudioChunk.session_id.in_(candidate_ids))
            .group_by(AudioChunk.session_id)
        )
        last_chunk_map: dict = {
            row.session_id: row.last_chunk_at
            for row in chunk_result.all()
        }

        # --- Step 3: determine which sessions are idle ---
        # Build a {session: last_activity_ts} dict using the per-session map.
        idle_sessions: list[tuple[AudioSession, datetime]] = []
        for session in candidates:
            last_activity: datetime | None = last_chunk_map.get(session.id)

            if last_activity is None:
                # No chunks at all — use started_at or created_at as floor
                last_activity = session.started_at or session.created_at

            # Make last_activity timezone-aware for comparison
            if last_activity is not None and last_activity.tzinfo is None:
                last_activity = last_activity.replace(tzinfo=timezone.utc)

            if last_activity is None or last_activity < cutoff:
                idle_sessions.append((session, last_activity))

        if not idle_sessions:
            logger.debug(
                "Reaper: all %d recording sessions have recent activity", len(candidates)
            )
            return 0

        # --- Step 4: bulk-update idle sessions in a single statement ---
        idle_ids = [s.id for s, _ in idle_sessions]

        await db.execute(
            update(AudioSession)
            .where(AudioSession.id.in_(idle_ids))
            .values(
                status=AudioSessionStatus.ERROR,
                ended_at=now,
            )
        )
        await db.commit()

        # --- Step 5: log each reaped session for observability ---
        for session, last_activity in idle_sessions:
            logger.info(
                "Reaper: reaped session=%s last_activity=%s idle_seconds=%.0f",
                session.id,
                last_activity.isoformat() if last_activity else "never",
                (now - last_activity).total_seconds() if last_activity else float("inf"),
            )

        logger.info(
            "Reaper: reaped %d idle recording session(s) (threshold=%ds)",
            len(idle_sessions), threshold_seconds,
        )
        return len(idle_sessions)


# ---------------------------------------------------------------------------
# Celery task entrypoint
# ---------------------------------------------------------------------------

@shared_task(
    name="app.celery.tasks.audio_reaper.reap_stuck_sessions",
    bind=False,
    max_retries=3,
    default_retry_delay=30,
    acks_late=True,
)
def reap_stuck_sessions() -> dict:
    """Beat task: mark idle recording sessions as error.

    Safe to call multiple times — UPDATE is idempotent: sessions already in
    error/done/ended are excluded by the status=recording filter.
    """
    try:
        reaped = _run(_reap_idle_sessions())
        return {"reaped": reaped}
    except Exception as exc:
        logger.exception("Reaper task failed: %s", exc)
        raise
