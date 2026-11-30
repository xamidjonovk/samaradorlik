"""Telegram delivery channel (samaradorlik-0z6.1 / TGP2-1).

The FCM sender in `notifications.service.send_to_user` owns push delivery; this
is the sibling for `NotificationChannel.TELEGRAM`. It reuses the *same* policy
layer (admin `NotificationPolicy`, per-user mutes, quiet hours) so a user who
silenced an event type is silenced on every channel, not just push.

Differences from the FCM path, both deliberate:
  - recipients are resolved from `users.telegram_user_id`, so unlinked users
    are skipped rather than treated as an error;
  - quiet hours *skip* rather than defer. The push path re-enqueues through
    Celery with an eta; Telegram messages carry inline action buttons whose
    task state would likely be stale hours later, so a deferred send would
    surface buttons that no longer apply.

Send failures are swallowed and reported in the result dict: a notification
fan-out must never fail the transaction that produced it.
"""
from __future__ import annotations

import logging
import json
import uuid
from datetime import datetime, timezone

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.notifications.policy import (
    collect_quiet_delays,
    default_policy,
    load_policy,
    load_user_prefs,
)
from app.domains.telegram import format as fmt
from app.domains.users.models import User
from app.shared.core.config import settings

logger = logging.getLogger(__name__)

API_BASE = "https://api.telegram.org"

#: Telegram rejects sendMessage bodies over 4096 UTF-16 code units.
MAX_MESSAGE_CHARS = fmt.MAX_MESSAGE_CHARS


async def _chat_id_for(db: AsyncSession, user_id: uuid.UUID) -> int | None:
    """Telegram chat id for `user_id`, or None when unlinked/inactive.

    For private chats the chat id equals the user id, which is what the
    linking handshake stored.
    """
    result = await db.execute(
        select(User.telegram_user_id).where(
            User.id == user_id,
            User.is_active == True,  # noqa: E712 — SQL boolean, not identity
            User.deleted_at.is_(None),
        )
    )
    return result.scalar_one_or_none()


async def _post_message(
    chat_id: int, text: str, reply_markup: dict | None
) -> None:
    payload: dict[str, object] = {
        "chat_id": chat_id,
        "text": text,
        # `format` produces HTML and escapes the three entities in every
        # user-supplied fragment. Without a parse_mode the tags would render
        # literally; with Markdown, a task title containing `_` would 400.
        "parse_mode": "HTML",
        # A task title that happens to contain a URL should not drag a link
        # card into a notification.
        "disable_web_page_preview": True,
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup

    url = f"{API_BASE}/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(url, json=payload)
        if r.status_code == 400:
            # Telegram answers 400 for an entity it cannot parse. The renderer
            # escapes everything it interpolates, so this should not happen —
            # but "should not" is not "cannot", and a notification lost to a
            # formatting bug is worse than one delivered unformatted. Retry
            # once as plain text before giving up.
            logger.warning("telegram HTML send rejected, retrying as plain text")
            payload.pop("parse_mode", None)
            payload["text"] = fmt.strip_html(text)
            r = await client.post(url, json=payload)
        r.raise_for_status()


async def _post_audio(
    chat_id: int,
    audio: bytes,
    *,
    filename: str,
    mime_type: str,
    caption: str,
    reply_markup: dict | None,
) -> int:
    """Telegram'ga brauzerdan kelgan ovozni audio sifatida yuboradi."""
    data: dict[str, str] = {
        "chat_id": str(chat_id),
        "caption": caption[:1024],
        "parse_mode": "HTML",
    }
    if reply_markup is not None:
        data["reply_markup"] = json.dumps(reply_markup)
    url = f"{API_BASE}/bot{settings.TELEGRAM_BOT_TOKEN}/sendAudio"
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            url,
            data=data,
            files={"audio": (filename, audio, mime_type)},
        )
        # Chrome odatda WebM/Opus beradi; ayrim Telegram Bot API versiyalari
        # sendAudio'da faqat MP3/M4A qabul qiladi. Audio yo'qolmasin — o'sha
        # fayl caption bilan document sifatida baribir yetib boradi.
        if response.status_code == 400:
            response = await client.post(
                f"{API_BASE}/bot{settings.TELEGRAM_BOT_TOKEN}/sendDocument",
                data=data,
                files={"document": (filename, audio, mime_type)},
            )
        response.raise_for_status()
        return int(response.json()["result"]["message_id"])


async def _post_document_group(
    chat_id: int,
    documents: list[tuple[bytes, str, str]],
    *,
    caption: str,
    reply_markup: dict | None,
) -> list[int]:
    """Audio va ilovalarni bitta Telegram document-albomida yuboradi.

    Telegram photo va audio turlarini bitta media group ichida aralashtirishga
    ruxsat bermaydi. Ikkalasini ham document qilib yuborish esa asl fayl nomi
    va baytlarini saqlagan holda ularni bitta vizual xabar guruhiga birlashtiradi.
    """
    if not 2 <= len(documents) <= 10:
        raise ValueError("Telegram document group must contain 2 to 10 files")

    media: list[dict[str, str]] = []
    upload_files: dict[str, tuple[str, bytes, str]] = {}
    for index, (content, filename, mime_type) in enumerate(documents):
        attach_name = f"document_{index}"
        item = {
            "type": "document",
            "media": f"attach://{attach_name}",
        }
        if index == 0:
            item["caption"] = caption[:1024]
            item["parse_mode"] = "HTML"
        media.append(item)
        upload_files[attach_name] = (filename, content, mime_type)

    url = f"{API_BASE}/bot{settings.TELEGRAM_BOT_TOKEN}/sendMediaGroup"
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            url,
            data={"chat_id": str(chat_id), "media": json.dumps(media)},
            files=upload_files,
        )
        response.raise_for_status()
        message_ids = [
            int(message["message_id"])
            for message in response.json()["result"]
        ]

        # sendMediaGroup reply_markup qabul qilmaydi. Albom yetkazilgandan
        # keyin birinchi documentga action tugmalarini biriktiramiz. Tugma
        # xatosi muvaffaqiyatli yuborilgan fayllarni qayta jo'natishga sabab
        # bo'lmasligi kerak, shuning uchun bu best-effort.
        if reply_markup is not None and message_ids:
            try:
                markup_response = await client.post(
                    f"{API_BASE}/bot{settings.TELEGRAM_BOT_TOKEN}/editMessageReplyMarkup",
                    json={
                        "chat_id": chat_id,
                        "message_id": message_ids[0],
                        "reply_markup": reply_markup,
                    },
                )
                if markup_response.is_error:
                    logger.warning(
                        "telegram document group markup failed chat=%s status=%s",
                        chat_id,
                        markup_response.status_code,
                    )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "telegram document group markup failed chat=%s: %s",
                    chat_id,
                    exc,
                )

    return message_ids


async def _post_attachment(
    chat_id: int,
    content: bytes,
    *,
    filename: str,
    mime_type: str,
    force_document: bool = False,
    caption: str = "",
    reply_markup: dict | None = None,
) -> int:
    """Rasmni preview bilan, boshqa faylni document sifatida yuboradi."""
    is_image = mime_type.startswith("image/") and not force_document
    field = "photo" if is_image else "document"
    method = "sendPhoto" if is_image else "sendDocument"
    data = {"chat_id": str(chat_id)}
    if caption:
        data["caption"] = caption[:1024]
        data["parse_mode"] = "HTML"
    if reply_markup is not None:
        data["reply_markup"] = json.dumps(reply_markup)
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{API_BASE}/bot{settings.TELEGRAM_BOT_TOKEN}/{method}",
            data=data,
            files={field: (filename, content, mime_type)},
        )
        # Telegram ayrim image format/o'lchamlarini photo sifatida olmaydi.
        # Bunday holatda fayl yo'qolmasin — document sifatida qayta yuboramiz.
        if is_image and response.status_code == 400:
            response = await client.post(
                f"{API_BASE}/bot{settings.TELEGRAM_BOT_TOKEN}/sendDocument",
                data=data,
                files={"document": (filename, content, mime_type)},
            )
        response.raise_for_status()
        return int(response.json()["result"]["message_id"])


async def send_audio_to_user(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    audio: bytes,
    filename: str,
    mime_type: str,
    caption: str,
    reply_markup: dict | None = None,
    task=None,
) -> dict:
    """Tezkor topshiriq audiosi: quiet-hours va AI natijasini kutmaydi."""
    if not settings.TELEGRAM_BOT_TOKEN:
        return {"skipped": True, "reason": "telegram_not_configured"}
    chat_id = await _chat_id_for(db, user_id)
    if chat_id is None:
        return {"skipped": True, "reason": "not_linked"}
    try:
        message_id = await _post_audio(
            chat_id,
            audio,
            filename=filename,
            mime_type=mime_type,
            caption=caption,
            reply_markup=reply_markup,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("telegram audio send failed user=%s: %s", user_id, exc)
        return {"skipped": False, "sent": False, "error": str(exc)}
    await _increment_task_delivery(db, task)
    return {"skipped": False, "sent": True, "message_id": message_id}


async def send_audio_with_attachments_to_user(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    audio: bytes,
    audio_filename: str,
    audio_mime_type: str,
    attachments: list[tuple[bytes, str, str]],
    caption: str,
    reply_markup: dict | None = None,
    task=None,
) -> dict:
    """Audio va ilovalarni bir xil document-albom sifatida yuboradi."""
    if not attachments:
        return await send_audio_to_user(
            db,
            user_id=user_id,
            audio=audio,
            filename=audio_filename,
            mime_type=audio_mime_type,
            caption=caption,
            reply_markup=reply_markup,
            task=task,
        )
    if len(attachments) > 9:
        raise ValueError("Audio bilan bir guruhga ko'pi bilan 9 ta fayl sig'adi")
    if not settings.TELEGRAM_BOT_TOKEN:
        return {"skipped": True, "reason": "telegram_not_configured"}
    chat_id = await _chat_id_for(db, user_id)
    if chat_id is None:
        return {"skipped": True, "reason": "not_linked"}

    documents = [
        (audio, audio_filename, audio_mime_type),
        *attachments,
    ]
    try:
        message_ids = await _post_document_group(
            chat_id,
            documents,
            caption=caption,
            reply_markup=reply_markup,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("telegram audio document group failed user=%s: %s", user_id, exc)
        return {"skipped": False, "sent": False, "error": str(exc)}
    await _increment_task_delivery(db, task)
    return {
        "skipped": False,
        "sent": True,
        "message_id": message_ids[0],
        "message_ids": message_ids,
    }


async def send_attachment_to_user(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    content: bytes,
    filename: str,
    mime_type: str,
    force_document: bool = False,
) -> dict:
    """Topshiriq faylini bog'langan Telegram foydalanuvchisiga yuboradi."""
    if not settings.TELEGRAM_BOT_TOKEN:
        return {"skipped": True, "reason": "telegram_not_configured"}
    chat_id = await _chat_id_for(db, user_id)
    if chat_id is None:
        return {"skipped": True, "reason": "not_linked"}
    try:
        message_id = await _post_attachment(
            chat_id,
            content,
            filename=filename,
            mime_type=mime_type,
            force_document=force_document,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("telegram attachment send failed user=%s: %s", user_id, exc)
        return {"skipped": False, "sent": False, "error": str(exc)}
    return {"skipped": False, "sent": True, "message_id": message_id}


async def send_attachments_as_documents_to_user(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    attachments: list[tuple[bytes, str, str]],
    caption: str = "",
    reply_markup: dict | None = None,
) -> dict:
    """Ilovalarni preview qilmasdan document yoki document-albom yuboradi."""
    if not attachments:
        return {"skipped": False, "sent": True, "message_ids": []}
    if not settings.TELEGRAM_BOT_TOKEN:
        return {"skipped": True, "reason": "telegram_not_configured"}
    chat_id = await _chat_id_for(db, user_id)
    if chat_id is None:
        return {"skipped": True, "reason": "not_linked"}

    message_ids: list[int] = []
    try:
        for offset in range(0, len(attachments), 10):
            batch = attachments[offset : offset + 10]
            if len(batch) == 1:
                content, filename, mime_type = batch[0]
                message_ids.append(
                    await _post_attachment(
                        chat_id,
                        content,
                        filename=filename,
                        mime_type=mime_type,
                        force_document=True,
                        caption=caption if offset == 0 else "",
                        reply_markup=reply_markup if offset == 0 else None,
                    )
                )
            else:
                message_ids.extend(
                    await _post_document_group(
                        chat_id,
                        batch,
                        caption=caption if offset == 0 else "",
                        reply_markup=reply_markup if offset == 0 else None,
                    )
                )
    except Exception as exc:  # noqa: BLE001
        logger.warning("telegram document attachments failed user=%s: %s", user_id, exc)
        return {"skipped": False, "sent": False, "error": str(exc)}
    return {"skipped": False, "sent": True, "message_ids": message_ids}


async def _load_task_attachments(
    db: AsyncSession,
    *,
    task_id: uuid.UUID,
) -> list[tuple[bytes, str, str]]:
    """Task fayllarini Telegram multipart jo'natish uchun xotiraga oladi."""
    from app.domains.tasks.models import TaskFile
    from app.shared.storage import get_object_stream

    files = (
        await db.execute(
            select(TaskFile)
            .where(TaskFile.task_id == task_id)
            .order_by(TaskFile.created_at.asc(), TaskFile.id.asc())
        )
    ).scalars().all()
    attachments: list[tuple[bytes, str, str]] = []
    for task_file in files:
        stream = get_object_stream(task_file.minio_key)
        try:
            content = stream.read()
        finally:
            stream.close()
            stream.release_conn()
        attachments.append(
            (
                content,
                task_file.filename,
                task_file.content_type or "application/octet-stream",
            )
        )

    return attachments


async def edit_audio_caption_for_user(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    message_id: int,
    caption: str,
    reply_markup: dict | None = None,
) -> dict:
    """Oldin yuborilgan audio/document captionini transkript bilan yangilaydi."""
    if not settings.TELEGRAM_BOT_TOKEN:
        return {"skipped": True, "reason": "telegram_not_configured"}
    chat_id = await _chat_id_for(db, user_id)
    if chat_id is None:
        return {"skipped": True, "reason": "not_linked"}
    payload: dict[str, object] = {
        "chat_id": chat_id,
        "message_id": message_id,
        "caption": caption[:1024],
        "parse_mode": "HTML",
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{API_BASE}/bot{settings.TELEGRAM_BOT_TOKEN}/editMessageCaption",
                json=payload,
            )
            response.raise_for_status()
    except Exception as exc:  # noqa: BLE001
        logger.warning("telegram audio caption edit failed user=%s: %s", user_id, exc)
        return {"skipped": False, "sent": False, "error": str(exc)}
    return {"skipped": False, "sent": True}


async def send_followup_to_user(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    text: str,
    reply_markup: dict | None = None,
    task=None,
) -> dict:
    """Background transkripsiya tayyor bo'lgandagi bevosita Telegram xabari."""
    if not settings.TELEGRAM_BOT_TOKEN:
        return {"skipped": True, "reason": "telegram_not_configured"}
    chat_id = await _chat_id_for(db, user_id)
    if chat_id is None:
        return {"skipped": True, "reason": "not_linked"}
    try:
        await _post_message(chat_id, text[:MAX_MESSAGE_CHARS], reply_markup)
    except Exception as exc:  # noqa: BLE001
        logger.warning("telegram follow-up failed user=%s: %s", user_id, exc)
        return {"skipped": False, "sent": False, "error": str(exc)}
    await _increment_task_delivery(db, task)
    return {"skipped": False, "sent": True}


async def _increment_task_delivery(db: AsyncSession, task) -> None:
    task_id = getattr(task, "id", None)
    if task_id is None:
        return
    from app.domains.tasks.models import Task

    await db.execute(
        update(Task)
        .where(Task.id == task_id)
        .values(telegram_delivery_count=Task.telegram_delivery_count + 1)
    )
    await db.commit()


async def send_to_user(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    event_type: str,
    title: str,
    body: str,
    reply_markup: dict | None = None,
    skip_quiet_hours: bool = False,
    task=None,
) -> dict:
    """Deliver one notification to `user_id` over Telegram.

    `task`, when the event refers to one, is rendered into the card as a
    status/priority/deadline block — so the message answers "which task, how
    urgent" without the user tapping anything.

    Returns `{"skipped": bool, "reason"?: str, "sent"?: bool}` mirroring the
    FCM sender's shape so fan-out callers can treat both channels alike.
    """
    if not settings.TELEGRAM_BOT_TOKEN:
        return {"skipped": True, "reason": "telegram_not_configured"}

    policy = await load_policy(db, event_type) or default_policy(event_type)
    if not policy.enabled:
        return {"skipped": True, "reason": "policy_disabled"}

    prefs = await load_user_prefs(db, user_id)
    if prefs is not None and event_type in (prefs.muted_events or []):
        return {"skipped": True, "reason": "user_muted"}

    if not skip_quiet_hours:
        # Skip rather than defer — see module docstring.
        if collect_quiet_delays(datetime.now(timezone.utc), policy, prefs):
            return {"skipped": True, "reason": "quiet_hours"}

    chat_id = await _chat_id_for(db, user_id)
    if chat_id is None:
        return {"skipped": True, "reason": "not_linked"}

    text = fmt.notification_card(
        event_type=event_type, title=title, body=body, task=task
    )
    attachments: list[tuple[bytes, str, str]] = []
    if event_type == "task.assigned" and task is not None:
        try:
            attachments = await _load_task_attachments(db, task_id=task.id)
        except Exception as exc:  # noqa: BLE001
            # Storage vaqtincha ishlamasa ham asosiy topshiriq xabari yo'qolmasin.
            logger.warning(
                "telegram task attachments could not be loaded task=%s: %s",
                task.id,
                exc,
            )
    if attachments:
        media_result = await send_attachments_as_documents_to_user(
            db,
            user_id=user_id,
            attachments=attachments,
            caption=text,
            reply_markup=reply_markup,
        )
        if media_result.get("sent") is not True:
            # Media aniq rad etilganida hech bo'lmasa topshiriq kartasi
            # yetib borsin. (Timeout noaniqligi Telegram Bot API'da
            # idempotency kaliti bo'lmagani sabab to'liq bartaraf etilmaydi.)
            logger.warning(
                "telegram task media failed; falling back to text task=%s user=%s",
                task.id,
                user_id,
            )
            try:
                await _post_message(chat_id, text, reply_markup)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "telegram task media and text fallback failed user=%s: %s",
                    user_id,
                    exc,
                )
                return media_result
    else:
        try:
            await _post_message(chat_id, text, reply_markup)
        except Exception as exc:  # noqa: BLE001 — delivery must not break callers
            logger.warning(
                "telegram send failed user=%s event=%s: %s",
                user_id,
                event_type,
                exc,
            )
            return {"skipped": False, "sent": False, "error": str(exc)}

    # Bu hisoblagich faqat Task bilan bog'langan va Telegram API qabul qilgan
    # xabarlardan oshadi. Shuning uchun dashboarddagi son "jo'natishga
    # urinish" emas, amalda yetkazilgan xabarlar sonidir.
    await _increment_task_delivery(db, task)

    return {"skipped": False, "sent": True}
