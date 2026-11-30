"""Tezkor ovozli topshiriq: Telegram fan-out va STT/AI background worker."""
from __future__ import annotations

import html
import logging
import uuid

from celery import shared_task

logger = logging.getLogger(__name__)
_TYPED_NOTE_PREFIX = "Yozma izoh:\n"
_WORKER_CLAIM_PREFIX = "quick_voice_delivery_worker:"
_FALLBACK_IN_PROGRESS = "quick_voice_delivery_fallback_in_progress"


def _caption_details(description: str | None, attachment_names: list[str]) -> str:
    """Telegram-safe summary of typed context accompanying a voice note."""
    typed_note = ""
    if _TYPED_NOTE_PREFIX in (description or ""):
        typed_note = (description or "").split(_TYPED_NOTE_PREFIX, 1)[1].strip()
    details = ""
    if typed_note:
        details += f"\n\n📝 {html.escape(typed_note[:300])}"
    if attachment_names:
        details += "\n\n📎 Biriktirilgan fayllar"
    return details


@shared_task(
    name="app.celery.tasks.quick_voice_task.process_quick_voice_task",
    bind=True,
    max_retries=2,
)
def process_quick_voice_task(
    self,
    task_id: str,
    file_id: str,
    sender_id: str,
    assignee_ids: list[str],
):
    from app.shared.celery.loop import run_async

    # Celery keeps the request id across `self.retry()` and increments the
    # retry counter.  The pair therefore distinguishes a genuine retry (which
    # may resume missing per-recipient actions) from a concurrent/redelivered
    # copy of the same attempt (which must not send Telegram twice).
    request_id = getattr(self.request, "id", None) or uuid.uuid4().hex
    retry_number = getattr(self.request, "retries", 0)
    delivery_attempt = f"{request_id}:{retry_number}"
    try:
        return run_async(
            _process(
                task_id,
                file_id,
                sender_id,
                assignee_ids,
                delivery_attempt=delivery_attempt,
            )
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("quick voice processing failed task=%s", task_id)
        raise self.retry(exc=exc, countdown=20)


async def _process(
    task_id: str,
    file_id: str,
    sender_id: str,
    assignee_ids: list[str],
    *,
    delivery_attempt: str,
) -> dict:
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    # Importing domain packages installs the existing notification consumers.
    import app.domains.notifications  # noqa: F401
    import app.domains.telegram  # noqa: F401
    from app.domains.audit.models import AuditLog
    from app.domains.tasks.events import publish_task_created
    from app.domains.tasks.models import Task, TaskFile
    from app.domains.users.models import User
    from app.domains.virtual_office import gemini as vo_gemini
    from app.domains.assistant import service as assistant_svc
    from app.domains.telegram import keyboards, sender
    from app.shared.db.session import AsyncSessionLocal
    from app.shared.notifications import NotificationEvent, publisher as notifier
    from app.shared.storage import get_object_stream

    tid = uuid.UUID(task_id)
    fid = uuid.UUID(file_id)
    sid = uuid.UUID(sender_id)
    recipients = [uuid.UUID(value) for value in assignee_ids]

    async with AsyncSessionLocal() as db:
        row = await db.execute(
            select(Task)
            .options(selectinload(Task.assignees))
            .where(Task.id == tid)
            .with_for_update()
        )
        task = row.scalar_one_or_none()
        audio_file = await db.get(TaskFile, fid)
        creator = await db.get(User, sid)
        if task is None or audio_file is None or creator is None:
            logger.warning("quick voice durable rows missing task=%s file=%s", tid, fid)
            return {"status": "missing"}

        markers = set(task.tags or [])
        worker_claim = f"{_WORKER_CLAIM_PREFIX}{delivery_attempt}"
        if _FALLBACK_IN_PROGRESS in markers:
            # The HTTP request is currently notifying recipients one by one.
            # Retrying later avoids racing its Telegram send; the completed
            # per-recipient markers then let this worker repair only misses.
            raise RuntimeError("quick voice fallback delivery is still in progress")
        if worker_claim in markers:
            # The same Celery attempt is already active or completed. A later
            # retry has a different retry number and can resume missing actions.
            await db.rollback()
            return {"status": "duplicate", "task_id": str(tid)}
        markers.add(worker_claim)
        task.tags = list(markers)
        await db.commit()
        delivery_owned = True

        stream = get_object_stream(audio_file.minio_key)
        try:
            audio = stream.read()
        finally:
            stream.close()
            stream.release_conn()

        event_marker = "quick_voice_event_published"
        # Event publication is independent from Telegram ownership. If the
        # HTTP fallback claimed user delivery but its Kafka publication failed,
        # a subsequently confirmed worker can still repair this missing event.
        if event_marker not in markers:
            await publish_task_created(
                task_id=str(task.id),
                creator_id=str(creator.id),
                dept_id=str(task.department_id) if task.department_id else None,
                assignee_ids=[str(i) for i in recipients],
            )

            markers.add(event_marker)
            task.tags = list(markers)
            await db.commit()

        typed_note_prefix = _TYPED_NOTE_PREFIX
        typed_note = ""
        if typed_note_prefix in (task.description or ""):
            typed_note = (task.description or "").split(typed_note_prefix, 1)[1].strip()
        attachment_files = (
            await db.execute(
                select(TaskFile)
                .where(
                    TaskFile.task_id == task.id, TaskFile.id != audio_file.id
                )
                .order_by(TaskFile.created_at.asc(), TaskFile.id.asc())
            )
        ).scalars().all()
        attachment_payloads: list[tuple[TaskFile, bytes]] = []
        for attachment in attachment_files:
            attachment_stream = get_object_stream(attachment.minio_key)
            try:
                attachment_content = attachment_stream.read()
            finally:
                attachment_stream.close()
                attachment_stream.release_conn()
            attachment_payloads.append((attachment, attachment_content))

        markup = keyboards.build_task_keyboard(task)
        caption_details = _caption_details(
            task.description, [item.filename for item in attachment_files]
        )
        caption = (
            "🎙 <b>Tezkor ovozli topshiriq</b>\n"
            f"Kimdan: <b>{html.escape(creator.full_name)}</b>"
            f"{caption_details}"
        )
        for uid in recipients:
            audio_marker = f"quick_voice_audio:{uid}"
            unsent_attachments = [
                (attachment, content)
                for attachment, content in attachment_payloads
                if f"quick_voice_file:{uid}:{attachment.id}" not in markers
            ]
            # Telegram albomi ko'pi bilan 10 ta document oladi: audio + 9 ta
            # ilova. Qolgan (amalda faqat 10-ilova bo'lishi mumkin) quyidagi
            # mavjud per-file oqimda alohida yuboriladi.
            grouped_attachments = unsent_attachments[:9]
            if delivery_owned and audio_marker not in markers:
                if grouped_attachments:
                    result = await sender.send_audio_with_attachments_to_user(
                        db,
                        user_id=uid,
                        audio=audio,
                        audio_filename=audio_file.filename,
                        audio_mime_type=audio_file.content_type or "audio/webm",
                        attachments=[
                            (
                                content,
                                attachment.filename,
                                attachment.content_type
                                or "application/octet-stream",
                            )
                            for attachment, content in grouped_attachments
                        ],
                        caption=caption,
                        reply_markup=markup,
                        task=task,
                    )
                else:
                    result = await sender.send_audio_to_user(
                        db,
                        user_id=uid,
                        audio=audio,
                        filename=audio_file.filename,
                        mime_type=audio_file.content_type or "audio/webm",
                        caption=caption,
                        reply_markup=markup,
                        task=task,
                    )
                if result.get("sent") is False:
                    raise RuntimeError(
                        f"Telegram audio delivery failed for {uid}: {result.get('error')}"
                    )
                # not_linked/not_configured qayta urinish bilan o'zgarmaydi;
                # muvaffaqiyat yoki shu permanent skip per-user saqlanadi.
                markers.add(audio_marker)
                if message_id := result.get("message_id"):
                    markers.add(f"quick_voice_message:{uid}:{message_id}")
                for attachment, _content in grouped_attachments:
                    markers.add(f"quick_voice_file:{uid}:{attachment.id}")
                task.tags = list(markers)
                await db.commit()

            attachments_marker = f"quick_voice_files:{uid}"
            if delivery_owned and attachments_marker not in markers:
                for attachment, content in attachment_payloads:
                    attachment_marker = (
                        f"quick_voice_file:{uid}:{attachment.id}"
                    )
                    if attachment_marker in markers:
                        continue
                    result = await sender.send_attachment_to_user(
                        db,
                        user_id=uid,
                        content=content,
                        filename=attachment.filename,
                        mime_type=(
                            attachment.content_type or "application/octet-stream"
                        ),
                        force_document=True,
                    )
                    if result.get("sent") is False:
                        raise RuntimeError(
                            "Telegram attachment delivery failed "
                            f"for {uid}/{attachment.id}: {result.get('error')}"
                        )
                    markers.add(attachment_marker)
                    task.tags = list(markers)
                    await db.commit()
                markers.add(attachments_marker)
                task.tags = list(markers)
                await db.commit()

            notification_marker = f"quick_voice_notification:{uid}"
            if delivery_owned and notification_marker not in markers:
                await notifier.publish(
                    db,
                    NotificationEvent(
                        user_id=uid,
                        notif_type="task_assigned",
                        event_type="task.assigned",
                        title=f"Yangi topshiriq: {task.title}",
                        body=f"{creator.full_name} sizga ovozli tezkor topshiriq berdi.",
                        data={
                            "task_id": str(task.id),
                            "priority": task.priority.value,
                            "skip_telegram": True,
                        },
                        sender_id=creator.id,
                    ),
                )
                markers.add(notification_marker)
                task.tags = list(markers)
                await db.commit()

        transcribed_marker = "quick_voice_transcribed"
        transcript_prefix = "Ovozli topshiriq matni:\n"
        # Mixed submissions may contain a short typed instruction alongside
        # the recording.  Keep it when the AI replaces the temporary
        # description with its transcription/extraction.
        if transcribed_marker in markers and transcript_prefix in (task.description or ""):
            transcript = (task.description or "").split(transcript_prefix, 1)[1].strip()
            if f"\n\n{typed_note_prefix}" in transcript:
                transcript = transcript.split(f"\n\n{typed_note_prefix}", 1)[0].strip()
        else:
            transcript = await assistant_svc.transcribe_audio(
                audio, audio_file.content_type or "audio/webm"
            )
            if not transcript.strip():
                task.description = (
                    "Ovoz topshiriqqa biriktirildi. Nutq matnga aylantirilmadi."
                    + (f"\n\n{typed_note_prefix}{typed_note}" if typed_note else "")
                )
                markers.add("quick_voice_audio_only")
                task.tags = list(markers)
                await db.commit()
                return {"status": "audio_only"}

            extracted = await vo_gemini.extract_single_task(transcript)
            title = (extracted.get("title") or "").strip()
            description = (extracted.get("description") or "").strip()
            task.title = title[:500] or "Ovozli tezkor topshiriq"
            task.description = (
                (f"{description}\n\n" if description else "")
                + f"{transcript_prefix}{transcript.strip()}"
                + (f"\n\n{typed_note_prefix}{typed_note}" if typed_note else "")
            )
            markers.add(transcribed_marker)
            task.tags = list(markers)
            db.add(
                AuditLog(
                    entity_type="task",
                    entity_id=str(task.id),
                    action="quick_voice_transcribed",
                    old_data={"title": "Ovozli tezkor topshiriq"},
                    new_data={"title": task.title, "transcript": transcript[:2000]},
                    user_id=creator.id,
                    user_email=creator.email,
                )
            )
            await db.commit()

        completed_caption = (
            "🎙 <b>Tezkor ovozli topshiriq</b>\n"
            f"Kimdan: <b>{html.escape(creator.full_name)}</b>\n\n"
            f"<b>{html.escape(task.title[:180])}</b>\n"
            f"{html.escape(transcript.strip()[:450])}"
            f"{caption_details}"
        )
        for uid in recipients:
            caption_marker = f"quick_voice_caption_updated:{uid}"
            if caption_marker in markers:
                continue
            message_prefix = f"quick_voice_message:{uid}:"
            message_marker = next(
                (marker for marker in markers if marker.startswith(message_prefix)), None
            )
            # Telegram xabar idisiz (masalan eski topshiriq) alohida matn
            # yubormaymiz — foydalanuvchiga bitta audio xabari qoladi.
            if message_marker is None:
                continue
            result = await sender.edit_audio_caption_for_user(
                db,
                user_id=uid,
                message_id=int(message_marker.rsplit(":", 1)[-1]),
                caption=completed_caption,
                reply_markup=keyboards.build_task_keyboard(task),
            )
            if result.get("sent") is False:
                raise RuntimeError(
                    f"Telegram audio caption edit failed for {uid}: {result.get('error')}"
                )
            markers.add(caption_marker)
            task.tags = list(markers)
            await db.commit()
        return {"status": "done", "task_id": str(task.id)}
