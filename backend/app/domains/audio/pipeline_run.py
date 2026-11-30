"""Durable pipeline-run helpers — crash-safe workflow state for audio AI pipeline.

Provides the core Temporal.io benefit (resume from last checkpoint on crash)
without deploying a Temporal server.  Uses the PipelineRun table as the
persistent workflow history.

Typical usage in finalize.py
-----------------------------
    run = await get_or_create_run(db, session_id)
    if not await step_needed(run, PipelineStep.DOWNLOAD_CHUNKS):
        data = run.step_completions["download_chunks"]["result"]
    else:
        data = await download_and_encode(session_id)
        await mark_step_done(db, run, PipelineStep.DOWNLOAD_CHUNKS, result=data)

Projects: projects-n01j
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audio.models import (
    PipelineRun,
    PipelineRunStatus,
    PipelineStep,
)

logger = logging.getLogger(__name__)

# Maximum automatic retries before a run is marked FAILED (not retried further).
# Kafka will still redeliver — the run just starts fresh each time after this.
MAX_AUTO_RETRIES = 5


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def get_or_create_run(db: AsyncSession, session_id: str | uuid.UUID) -> PipelineRun:
    """Return the existing PipelineRun for session_id, or create a new one.

    On creation the run is in PENDING status with no step completions.
    On reuse the run is left as-is so the caller can inspect step_completions
    to determine which steps to skip.

    Called at the top of finalize_session() — before any heavy work.
    """
    sid = uuid.UUID(str(session_id))
    result = await db.execute(
        select(PipelineRun).where(PipelineRun.session_id == sid)
    )
    run = result.scalar_one_or_none()

    if run is None:
        run = PipelineRun(
            session_id=sid,
            status=PipelineRunStatus.PENDING,
            step_completions={},
            retry_count=0,
        )
        db.add(run)
        await db.flush()
        logger.info("PipelineRun created session=%s run=%s", session_id, run.id)
    else:
        # Increment retry counter on re-entry (Kafka redeliver)
        run.retry_count = (run.retry_count or 0) + 1
        run.status = PipelineRunStatus.RUNNING
        await db.flush()
        logger.info(
            "PipelineRun resumed session=%s run=%s retry=%d steps_done=%s",
            session_id, run.id, run.retry_count,
            list((run.step_completions or {}).keys()),
        )

    return run


async def reset_retry_budget(
    db: AsyncSession, session_id: str | uuid.UUID
) -> None:
    """Give an explicit user retry a fresh automatic-retry budget.

    Completed checkpoints remain intact, but transient failure counters and
    terminal error state are cleared atomically with the session retry.
    """
    sid = uuid.UUID(str(session_id))
    await db.execute(
        update(PipelineRun)
        .where(PipelineRun.session_id == sid)
        .values(
            retry_count=0,
            status=PipelineRunStatus.PENDING,
            error_reason=None,
            completed_at=None,
        )
    )


async def mark_run_started(db: AsyncSession, run: PipelineRun) -> None:
    """Transition run to RUNNING and record the first step attempt."""
    run.status = PipelineRunStatus.RUNNING
    await db.flush()


async def step_needed(run: PipelineRun, step: PipelineStep) -> bool:
    """Return True when step has NOT already completed in a prior attempt.

    A step is skipped when its name is present in run.step_completions.
    This is the resume-from-checkpoint mechanism: previously-completed
    steps are not re-executed on Kafka redeliver.
    """
    completions = run.step_completions or {}
    if step.value in completions:
        logger.info(
            "PipelineRun run=%s skipping already-done step=%s",
            run.id, step.value,
        )
        return False
    return True


async def mark_step_done(
    db: AsyncSession,
    run: PipelineRun,
    step: PipelineStep,
    *,
    result: dict[str, Any] | None = None,
) -> None:
    """Record step as completed and persist to DB.

    The result dict is stored in step_completions[step.value]["result"] so
    downstream steps can read it without re-executing the step.

    SQLAlchemy JSONB mutation tracking: we replace the dict entirely to
    ensure the dirty flag is set correctly.
    """
    completions = dict(run.step_completions or {})
    completions[step.value] = {
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "result": result or {},
    }
    run.step_completions = completions
    run.current_step = step.value
    await db.flush()
    logger.info(
        "PipelineRun run=%s step=%s done (session=%s)",
        run.id, step.value, run.session_id,
    )


async def mark_run_completed(db: AsyncSession, run: PipelineRun) -> None:
    """Transition run to COMPLETED and stamp completed_at."""
    run.status = PipelineRunStatus.COMPLETED
    run.completed_at = datetime.now(timezone.utc)
    await db.flush()
    logger.info(
        "PipelineRun COMPLETED run=%s session=%s steps=%s",
        run.id, run.session_id, list((run.step_completions or {}).keys()),
    )


async def mark_run_failed(
    db: AsyncSession,
    run: PipelineRun,
    *,
    error_reason: str,
    retrying: bool = False,
) -> None:
    """Transition run to FAILED or RETRYING with the given error reason.

    Use retrying=True for transient errors (Kafka will redeliver).
    Use retrying=False for permanent errors (mark FAILED, stop retrying).
    """
    run.status = PipelineRunStatus.RETRYING if retrying else PipelineRunStatus.FAILED
    run.error_reason = error_reason[:512]
    await db.flush()
    logger.warning(
        "PipelineRun %s run=%s session=%s reason=%s",
        run.status.value, run.id, run.session_id, error_reason[:120],
    )


def get_step_result(run: PipelineRun, step: PipelineStep) -> dict[str, Any]:
    """Return the stored result dict for a completed step (empty dict if missing)."""
    completions = run.step_completions or {}
    entry = completions.get(step.value, {})
    return entry.get("result", {})


async def list_stalled_runs(db: AsyncSession, *, stall_minutes: int = 30) -> list[PipelineRun]:
    """Return RUNNING/RETRYING runs not updated in the last stall_minutes.

    Used by admin tooling to surface stuck pipelines for manual retry.
    """
    from datetime import timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=stall_minutes)
    result = await db.execute(
        select(PipelineRun).where(
            PipelineRun.status.in_([PipelineRunStatus.RUNNING, PipelineRunStatus.RETRYING]),
            PipelineRun.updated_at < cutoff,
        )
    )
    return list(result.scalars().all())
