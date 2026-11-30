"""Majlis — the 2-hour reminder sweep.

Runs on Celery beat every few minutes and asks one question: which scheduled
meetings start inside the lead window and still have someone who has not been
reminded?

Deliberately NOT a one-off task queued two hours ahead. That design loses every
pending reminder when a worker restarts, and it cannot cope with the meeting
time changing — the stale ETA would fire against the old time while the new one
passed unannounced. A short periodic sweep over durable state has neither
problem: restart the world and the next tick still finds the work.

Idempotency lives in `majlis_participant.reminder_sent_at`. A retried task,
an overlapping tick or a duplicated beat can never double-send, because the
query only selects rows where that column is NULL and the sender stamps it.
"""
from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from sqlalchemy import exists, select

logger = logging.getLogger(__name__)


def _run_async(coro):
    """Run on the worker's persistent loop — see app.shared.celery.loop."""
    from app.shared.celery.loop import run_async

    return run_async(coro)


@shared_task(
    name="app.celery.tasks.majlis_reminders.send_majlis_reminders",
    bind=True,
    max_retries=3,
)
def send_majlis_reminders(self):
    try:
        return _run_async(_do_sweep())
    except Exception as exc:  # noqa: BLE001
        logger.error("send_majlis_reminders failed: %s", exc)
        raise self.retry(exc=exc, countdown=60)


async def _do_sweep() -> dict:
    from app.domains.majlis import service as majlis_svc
    from app.domains.majlis.models import (
        REMINDER_LEAD_HOURS,
        Majlis,
        MajlisParticipant,
        MajlisStatus,
    )
    from app.shared.db.session import AsyncSessionLocal

    now = majlis_svc.now_utc()
    horizon = now + timedelta(hours=REMINDER_LEAD_HOURS)

    swept = 0
    delivered = 0

    async with AsyncSessionLocal() as db:
        pending_participant = exists().where(
            MajlisParticipant.majlis_id == Majlis.id,
            MajlisParticipant.reminder_sent_at.is_(None),
        )

        rows = (
            await db.execute(
                select(Majlis).where(
                    Majlis.status == MajlisStatus.SCHEDULED,
                    Majlis.deleted_at.is_(None),
                    # Created inside the lead window — the creation notice
                    # already reached everyone, so no near-identical reminder.
                    Majlis.skip_reminder.is_(False),
                    Majlis.starts_at > now,
                    Majlis.starts_at <= horizon,
                    pending_participant,
                )
            )
        ).scalars().all()

        for majlis in rows:
            creator_name = "—"
            creator = getattr(majlis, "creator", None)
            if creator is not None:
                creator_name = getattr(creator, "full_name", None) or "—"

            try:
                delivered += await majlis_svc.send_reminders(db, majlis, creator_name)
                swept += 1
            except Exception:  # noqa: BLE001 — one bad meeting must not stop the sweep
                logger.exception("majlis: reminder sweep failed for %s", majlis.id)

        await db.commit()

    if swept:
        logger.info(
            "majlis reminder sweep: %s meeting(s), %s message(s) delivered",
            swept,
            delivered,
        )
    return {"meetings": swept, "delivered": delivered}
