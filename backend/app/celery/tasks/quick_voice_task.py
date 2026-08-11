"""Tezkor ovozli topshiriq: Telegram fan-out va STT/AI background worker."""
from __future__ import annotations

import html
import logging

from celery import shared_task

logger = logging.getLogger(__name__)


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

    try:
        return run_async(_process(task_id, file_id, sender_id, assignee_ids))
    except Exception as exc:  # noqa: BLE001
        logger.exception("quick voice processing failed task=%s", task_id)
        raise self.retry(exc=exc, countdown=20)


async def _process(
    task_id: str,
    file_id: str,
    sender_id: str,
    assignee_ids: list[str],
) -> dict:
    import uuid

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
        )
        task = row.scalar_one_or_none()
        audio_file = await db.get(TaskFile, fid)
        creator = await db.get(User, sid)
        if task is None or audio_file is None or creator is None:
            logger.warning("quick voice durable rows missing task=%s file=%s", tid, fid)
            return {"status": "missing"}

        stream = get_object_stream(audio_file.minio_key)
        try:
            audio = stream.read()
        finally:
            stream.close()
            stream.release_conn()

        markers = set(task.tags or [])
        event_marker = "quick_voice_event_published"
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

        markup = keyboards.build_task_keyboard(task)
        caption = (
            "🎙 <b>Tezkor ovozli topshiriq</b>\n"
            f"Kimdan: <b>{html.escape(creator.full_name)}</b>"
        )
        for uid in recipients:
            audio_marker = f"quick_voice_audio:{uid}"
            if audio_marker not in markers:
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
                task.tags = list(markers)
                await db.commit()

            notification_marker = f"quick_voice_notification:{uid}"
            if notification_marker not in markers:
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
        if transcribed_marker in markers and transcript_prefix in (task.description or ""):
            transcript = (task.description or "").split(transcript_prefix, 1)[1].strip()
        else:
            transcript = await assistant_svc.transcribe_audio(
                audio, audio_file.content_type or "audio/webm"
            )
            if not transcript.strip():
                task.description = "Ovoz topshiriqqa biriktirildi. Nutq matnga aylantirilmadi."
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
            f"{html.escape(transcript.strip()[:700])}"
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
