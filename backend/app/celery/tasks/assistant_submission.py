"""Assistant submission STT/AI pipeline — HTTP javobidan keyin ishlaydi."""
from __future__ import annotations

import logging

from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(
    name="app.celery.tasks.assistant_submission.process_assistant_submission",
    bind=True,
    max_retries=2,
)
def process_assistant_submission(self, submission_id: str, creator_id: str):
    from app.shared.celery.loop import run_async

    try:
        return run_async(_process_submission(submission_id, creator_id))
    except Exception as exc:  # noqa: BLE001
        logger.exception("assistant background processing failed sub=%s", submission_id)
        raise self.retry(exc=exc, countdown=20)


async def _process_submission(submission_id: str, creator_id: str) -> dict:
    import uuid

    from sqlalchemy import select

    from app.domains.assistant import events as assistant_events
    from app.domains.assistant import service as assistant_svc
    from app.domains.assistant.models import (
        AssistantDraft,
        AssistantSubmission,
        DraftState,
        SubmissionStatus,
    )
    from app.shared.db.session import AsyncSessionLocal
    from app.shared.storage import get_object_stream

    sid = uuid.UUID(submission_id)
    cid = uuid.UUID(creator_id)
    async with AsyncSessionLocal() as db:
        sub = await db.get(AssistantSubmission, sid)
        draft = (
            await db.execute(
                select(AssistantDraft).where(AssistantDraft.submission_id == sid)
            )
        ).scalar_one_or_none()
        if sub is None or draft is None:
            return {"status": "missing"}
        if sub.status == SubmissionStatus.ANALYZED.value:
            return {"status": "already_done"}

        if sub.audio_key and not sub.transcript:
            try:
                stream = get_object_stream(sub.audio_key)
                try:
                    audio = stream.read()
                finally:
                    stream.close()
                    stream.release_conn()
                transcript = await assistant_svc.transcribe_audio(
                    audio, sub.audio_mime or "audio/webm"
                )
                sub.transcript = (transcript or "").strip() or None
                await db.commit()
            except Exception as exc:  # noqa: BLE001
                logger.exception("assistant background STT failed sub=%s", sid)
                sub.status = SubmissionStatus.FAILED.value
                sub.error_message = f"Ovozni matnga aylantirib bo'lmadi: {exc}"[:1000]
                draft.state = DraftState.FAILED.value
                draft.error_message = sub.error_message
                assistant_svc.record_event(
                    db,
                    draft,
                    to_state=DraftState.FAILED.value,
                    from_state=DraftState.ANALYZING.value,
                    actor_id=None,
                    note=sub.error_message,
                )
                await db.commit()
                return {"status": "failed"}

        await assistant_svc.analyze_submission(db, sid, cid)
        await db.refresh(draft)
        await assistant_events.notify_reviewers(
            db,
            assistant_events.DRAFT_CREATED,
            {"draft_id": str(draft.id)},
        )
        return {"status": draft.state, "draft_id": str(draft.id)}
