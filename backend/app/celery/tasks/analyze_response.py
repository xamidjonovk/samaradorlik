"""Celery task: score a submitted TaskResponse's relevance via Gemini.

samaradorlik-6fo.3 (RR-3). Enqueued (non-blocking) when an executor submits a
TaskResponse. Loads the task context + response text, downloads the response's
files from MinIO (skipping any over RESPONSE_ANALYSIS_MAX_FILE_MB), calls the
multimodal relevance client, and persists the verdict on the response row.

Transient/permanent split mirrors stt_worker:
- TransientAnalysisError → let Celery retry (429/5xx, upload timeout).
- PermanentAnalysisError → status=failed, NO flag; review is never blocked.

On an "irrelevant" verdict (score < RELEVANCE_THRESHOLD) it raises a TaskFlag
IRRELEVANT_RESPONSE and notifies the executor to add detail and resubmit.
"""
import logging
import os
import tempfile

from celery import shared_task
from app.shared.celery.asyncio_runner import run_async

logger = logging.getLogger(__name__)

# Notification wiring — new event for the executor "resubmit" prompt.
_NOTIF_RESPONSE_IRRELEVANT = "response_irrelevant"
_RESPONSE_IRRELEVANT_EVENT = "task.response_irrelevant"


# Shared runner: disposes the connection pool before the loop closes, so a
# pooled asyncpg connection is never reused from a different event loop.
_run_async = run_async


@shared_task(
    name="app.celery.tasks.analyze_response.analyze_response_task",
    bind=True,
    max_retries=3,
)
def analyze_response_task(self, response_id: str):
    """Entry point. Retries on transient Gemini/infra failures only."""
    from app.domains.task_analysis.relevance_client import TransientAnalysisError

    try:
        _run_async(_do_analyze(response_id))
    except TransientAnalysisError as exc:
        logger.warning("analyze_response transient failure id=%s: %s", response_id, exc)
        raise self.retry(exc=exc, countdown=60)
    except Exception as exc:  # permanent / unexpected — already persisted as failed
        logger.error("analyze_response terminal failure id=%s: %s", response_id, exc)
        # Do not re-raise; a permanent fail must not block review or requeue.


async def _do_analyze(response_id: str):
    import uuid as _uuid
    from datetime import datetime, timezone

    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    from app.shared.core.config import settings
    from app.shared.db.session import AsyncSessionLocal
    from app.shared.storage import get_object_stream
    from app.shared.notifications import NotificationEvent, publisher as notifier
    from app.domains.task_analysis.relevance_client import (
        PermanentAnalysisError,
        ResponseFile,
        analyze_relevance,
    )
    from app.domains.tasks import flags as flag_svc
    from app.domains.tasks.models import (
        RelevanceStatus,
        RelevanceVerdict,
        Task,
        TaskFlagType,
        TaskResponse,
    )

    rid = _uuid.UUID(str(response_id))
    max_mb = getattr(settings, "RESPONSE_ANALYSIS_MAX_FILE_MB", 20)
    max_bytes = max_mb * 1024 * 1024

    async with AsyncSessionLocal() as db:
        row = await db.execute(
            select(TaskResponse)
            .options(selectinload(TaskResponse.files), selectinload(TaskResponse.task))
            .where(TaskResponse.id == rid)
        )
        response = row.scalar_one_or_none()
        if response is None:
            logger.warning("analyze_response: response %s not found", rid)
            return

        task: Task = response.task
        response_text = (response.comment or "").strip()
        files = list(response.files or [])

        # No text AND no files → nothing to analyze. Mark failed with a reason.
        if not response_text and not files:
            response.relevance_status = RelevanceStatus.FAILED
            response.relevance_reasoning = "No response text or files to analyze."
            response.analyzed_at = datetime.now(timezone.utc)
            await db.commit()
            logger.info("analyze_response: nothing to analyze for %s", rid)
            return

        task_context = {
            "title": task.title,
            "description": task.description,
        }

        # Download files to temp, skipping oversize ones (noted in reasoning).
        tmpdir = tempfile.mkdtemp(prefix="relevance_")
        upload_files: list[ResponseFile] = []
        skipped_notes: list[str] = []
        try:
            for tf in files:
                size = tf.size_bytes or 0
                if size and size > max_bytes:
                    skipped_notes.append(
                        f"{tf.filename} skipped ({size // (1024*1024)} MB > {max_mb} MB cap)"
                    )
                    continue
                dest = os.path.join(tmpdir, f"{tf.id}_{tf.filename}")
                try:
                    stream = get_object_stream(tf.minio_key)
                    try:
                        with open(dest, "wb") as fh:
                            for chunk in stream.stream(64 * 1024):
                                fh.write(chunk)
                    finally:
                        stream.close()
                        stream.release_conn()
                except Exception as dl_exc:
                    # A single missing/broken file is not fatal — note and continue.
                    skipped_notes.append(f"{tf.filename} skipped (download failed)")
                    logger.warning("analyze_response: file %s download failed: %s", tf.id, dl_exc)
                    continue
                # Oversize check by actual bytes in case size_bytes was stale.
                if os.path.getsize(dest) > max_bytes:
                    skipped_notes.append(f"{tf.filename} skipped (over {max_mb} MB cap)")
                    os.remove(dest)
                    continue
                upload_files.append(
                    ResponseFile(
                        path=dest,
                        mime_type=tf.content_type or "application/octet-stream",
                        filename=tf.filename,
                    )
                )

            # If text was empty and every file got skipped, there is nothing left.
            if not response_text and not upload_files:
                response.relevance_status = RelevanceStatus.FAILED
                response.relevance_reasoning = (
                    "No analyzable content. " + "; ".join(skipped_notes)
                ).strip()
                response.analyzed_at = datetime.now(timezone.utc)
                await db.commit()
                logger.info("analyze_response: all content skipped for %s", rid)
                return

            try:
                result = analyze_relevance(
                    task_context, response_text, files=upload_files,
                    skipped_notes=skipped_notes,
                )
            except PermanentAnalysisError as exc:
                response.relevance_status = RelevanceStatus.FAILED
                response.relevance_reasoning = f"Analysis unavailable: {exc}"[:2000]
                response.analyzed_at = datetime.now(timezone.utc)
                await db.commit()
                logger.warning("analyze_response permanent-fail id=%s: %s", rid, exc)
                return
        finally:
            _cleanup_tmp(tmpdir)

        # Persist the verdict.
        reasoning = result.reasoning
        if skipped_notes:
            reasoning = (reasoning + " (" + "; ".join(skipped_notes) + ")")[:2000]

        response.relevance_score = result.relevance_score
        response.relevance_verdict = (
            RelevanceVerdict.IRRELEVANT
            if result.verdict == "irrelevant"
            else RelevanceVerdict.RELEVANT
        )
        response.relevance_reasoning = reasoning
        response.relevance_status = RelevanceStatus.DONE
        response.analyzed_at = datetime.now(timezone.utc)

        if result.verdict == "irrelevant":
            await flag_svc.set_flag(
                db,
                task_id=task.id,
                flag_type=TaskFlagType.IRRELEVANT_RESPONSE,
                reason=reasoning[:500],
                metadata={
                    "response_id": str(response.id),
                    "relevance_score": result.relevance_score,
                    "missing_aspects": result.missing_aspects,
                },
            )
            await notifier.publish(
                db,
                NotificationEvent(
                    user_id=response.author_id,
                    notif_type=_NOTIF_RESPONSE_IRRELEVANT,
                    event_type=_RESPONSE_IRRELEVANT_EVENT,
                    title=f"Javobni to‘ldiring: {task.title}",
                    body=(
                        "Javobingiz vazifaga to‘liq mos kelmadi "
                        f"({result.relevance_score}/100). {reasoning}"
                    )[:240],
                    data={
                        "task_id": str(task.id),
                        "response_id": str(response.id),
                        "relevance_score": result.relevance_score,
                        "missing_aspects": result.missing_aspects,
                    },
                ),
            )

        await db.commit()
        logger.info(
            "analyze_response done id=%s score=%s verdict=%s",
            rid, result.relevance_score, result.verdict,
        )


def _cleanup_tmp(tmpdir: str):
    import shutil
    try:
        shutil.rmtree(tmpdir, ignore_errors=True)
    except Exception:  # pragma: no cover
        pass
