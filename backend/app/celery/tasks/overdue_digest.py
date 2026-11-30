"""Muddati o'tgan topshiriqlar — kuniga BITTA yig'ma xabar (ertalab 08:00).

NEGA BU BOR: ilgari har bir eskalatsiya alohida «📢 Eskalatsiya: <topshiriq>»
xabari bo'lib Telegramga ketardi. Skaner har necha daqiqada bir ishlaydi va
tranzaksiya yakunlanmagan holatlarda o'sha xabar qayta-qayta yuborilib,
rahbarga tinimsiz bitta xabar kelaverardi. «Eskalatsiya» so'zi ham amalda
tushunarli emas edi.

Endi: kuniga bir marta, ish kunlari ertalab 08:00 (Toshkent) — muddati
o'tgan topshiriqlar NOMI bilan bitta ro'yxat bo'lib keladi, tagida bitta
«Ilovani ochish» tugmasi.

KIMGA: eskalatsiya xabari ilgari kimga ketgan bo'lsa — o'shalarga. Ya'ni
topshiriqni bergan odam (va ota-topshiriqlar zanjiridagi yaratuvchilar)
hamda topshiriq bo'limining boshlig'i. Qarang:
`escalation_check._escalation_recipients` — kim-kimni ko'rishi shu yerda
bir marta ta'riflangan, bu modul o'shani qayta ishlatadi.

Ijrochining o'zi 09:00 dagi `daily_digest.py` xabarida o'z kechikkanlarini
oladi — bu modul rahbariyat tomonini yopadi.

Ilova ichidagi bildirishnoma va push tegilmagan: eskalatsiya bayrog'i,
audit yozuvi va blok qilish mantig'i `escalation_check.py` da o'z holicha
qoldi.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from celery import shared_task
from sqlalchemy import and_, select

logger = logging.getLogger(__name__)

TASHKENT = ZoneInfo("Asia/Tashkent")

#: Telegram `event_type`. Sarlavhasi `telegram/format.EVENT_HEADLINES` da.
DIGEST_EVENT = "task.overdue_digest"

#: Redis kaliti — kuniga bir marta. Ikki sutkalik TTL yetarli.
_DEDUPE_TTL_SECONDS = 2 * 24 * 3600

#: Xabarda nechta topshiriq nomma-nom sanaladi. Qolganlari «va yana N ta».
#: Telegram kartochkasining matn qismi 700 belgigacha qirqiladi
#: (`format.notification_card`), shuning uchun ro'yxat qisqa tutiladi.
MAX_LISTED = 8

#: Bitta qatordagi topshiriq nomi shuncha belgidan uzun bo'lsa qisqartiriladi.
_TITLE_CHARS = 70


def _run_async(coro):
    from app.shared.celery.loop import run_async

    return run_async(coro)


@shared_task(
    name="app.celery.tasks.overdue_digest.send_overdue_digest",
    bind=True,
    max_retries=2,
)
def send_overdue_digest(self):
    try:
        return _run_async(_do_overdue_digest())
    except Exception as exc:  # noqa: BLE001
        logger.error("send_overdue_digest failed: %s", exc)
        raise self.retry(exc=exc, countdown=300)


def _overdue_label(deadline: datetime, now: datetime) -> str:
    """«02.08 18:00 · 3 kun» — qachon edi va qancha kechikdi."""
    local = deadline.astimezone(TASHKENT)
    late = now - deadline
    days = late.days
    if days >= 1:
        late_text = f"{days} kun"
    else:
        hours = max(1, int(late.total_seconds() // 3600))
        late_text = f"{hours} soat"
    return (
        f"{local.day:02d}.{local.month:02d} "
        f"{local.hour:02d}:{local.minute:02d} · {late_text}"
    )


def _compose(rows: list[tuple[str, str]], day_label: str) -> tuple[str, str]:
    """Bitta odam uchun sarlavha va matn.

    `rows` — (topshiriq nomi, kechikish yorlig'i), eng ko'p kechikkani birinchi.
    """
    title = f"{day_label} · {len(rows)} ta"
    lines: list[str] = []
    for i, (task_title, when) in enumerate(rows[:MAX_LISTED], start=1):
        name = task_title if len(task_title) <= _TITLE_CHARS else (
            task_title[: _TITLE_CHARS - 1].rstrip() + "…"
        )
        lines.append(f"{i}. {name}\n    ⏱ {when}")
    if len(rows) > MAX_LISTED:
        lines.append(f"… va yana {len(rows) - MAX_LISTED} ta")
    return title, "\n".join(lines)


async def _do_overdue_digest() -> dict:
    import redis.asyncio as aioredis

    from app.celery.tasks.daily_digest import _is_working_day
    from app.celery.tasks.escalation_check import _escalation_recipients
    from app.domains.tasks.models import Task, TaskStatus
    from app.domains.telegram import keyboards
    from app.domains.telegram import sender as tg_sender
    from app.shared.core.config import settings
    from app.shared.db.session import AsyncSessionLocal

    now = datetime.now(timezone.utc)
    today = now.astimezone(TASHKENT).date()

    # `escalation_check` bilan bir xil istisnolar: yakuniy holatdagi va
    # soati to'xtatilgan (BLOCKED) topshiriq kechikkan hisoblanmaydi.
    terminal = (
        TaskStatus.COMPLETED,
        TaskStatus.CANCELLED,
        TaskStatus.ARCHIVED,
        TaskStatus.LOCKED,
    )

    sent = 0
    skipped = 0

    redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)

    async with AsyncSessionLocal() as db:
        # Dam olish va bayram kunlari yuborilmaydi — ish taqvimi `daily_digest`
        # bilan bitta joyda ta'riflangan, ikkinchi qoida o'ylab topilmaydi.
        if not await _is_working_day(db, today):
            logger.info("overdue digest: %s ish kuni emas", today)
            return {"sent": 0, "reason": "not_a_working_day"}

        tasks = (
            await db.execute(
                select(Task)
                .where(
                    and_(
                        Task.deadline.is_not(None),
                        Task.deadline < now,
                        Task.deadline_paused_at.is_(None),
                        Task.status.notin_(terminal),
                    )
                )
                .order_by(Task.deadline.asc())
            )
        ).scalars().all()

        if not tasks:
            logger.info("overdue digest: muddati o'tgan topshiriq yo'q")
            return {"sent": 0, "tasks": 0}

        # deadline bo'yicha o'sish tartibida yurilgani uchun har bir odamning
        # ro'yxati o'zidan-o'zi «eng ko'p kechikkani birinchi» bo'lib chiqadi.
        by_user: dict[uuid.UUID, list[tuple[str, str]]] = {}
        for task in tasks:
            recipients = await _escalation_recipients(db, task)
            if not recipients:
                continue
            row = (task.title, _overdue_label(task.deadline, now))
            for uid in recipients:
                by_user.setdefault(uid, []).append(row)

        day_label = f"{today.day:02d}.{today.month:02d}.{today.year}"
        app_button = keyboards.miniapp_button("📱 Ilovani ochish", "/tasks")
        markup = {"inline_keyboard": [[app_button]]} if app_button else None

        for user_id, rows in by_user.items():
            # Kuniga bir marta — beat ikki marta ishga tushsa ham ikkinchi
            # xabar ketmaydi.
            key = f"overdue-digest:{today.isoformat()}:{user_id}"
            if not await redis.set(key, "1", ex=_DEDUPE_TTL_SECONDS, nx=True):
                skipped += 1
                continue

            title, body = _compose(rows, day_label)
            try:
                result = await tg_sender.send_to_user(
                    db,
                    user_id=user_id,
                    event_type=DIGEST_EVENT,
                    title=title,
                    body=body,
                    reply_markup=markup,
                    # Ish kunining boshlanishi — sozlama noto'g'ri bo'lsa ham
                    # kunlik yagona xabar yo'qolmasligi kerak.
                    skip_quiet_hours=True,
                )
                if result.get("sent"):
                    sent += 1
            except Exception:  # noqa: BLE001 — bittasi butun ishni to'xtatmasin
                logger.exception("overdue digest: %s uchun yuborilmadi", user_id)

    logger.info(
        "overdue digest: tasks=%s recipients=%s sent=%s skipped=%s",
        len(tasks),
        len(by_user),
        sent,
        skipped,
    )
    return {"sent": sent, "skipped": skipped, "tasks": len(tasks)}
