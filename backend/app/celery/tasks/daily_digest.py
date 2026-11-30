"""Kunlik yig'ma xabar — ish kunlari ertalab 09:00 (Asia/Tashkent).

NEGA BU BOR: ilgari Telegramga har bir topshiriq uchun beshta alohida eslatma
ketardi (48s / 24s / 2s / 1s / 30daq). Uchta topshiriqli xodim kuniga
o'n beshtagacha xabar olardi, natijada hammasini o'qimay qo'yardi — ya'ni
eslatmalar ko'payib, ogohlantirish kuchini yo'qotgandi.

Endi Telegramda kuniga BITTA xabar: bugungi muddatlar + kechikkanlar, bitta
ro'yxat bo'lib. Ish 09:00 da boshlanadi, shuning uchun xabar ham o'shanda.

QOIDALAR:
  • ish kuni bo'lmasa (dam olish / bayram) — umuman yuborilmaydi
  • ko'rsatadigan narsa bo'lmasa — xabar yuborilmaydi. «Bugun ishingiz yo'q»
    degan kundalik xabar — o'sha shovqinning boshqa ko'rinishi
  • bir kunda ikki marta ishga tushsa ham ikki marta yubormaydi (idempotent)

Ilova ichidagi bildirishnoma va push tegilmagan: batafsil kuzatmoqchi bo'lgan
xodim uchun 48s/24s/... eslatmalari o'sha yerda qolgan.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from celery import shared_task
from sqlalchemy import select

logger = logging.getLogger(__name__)

TASHKENT = ZoneInfo("Asia/Tashkent")

#: Telegram `event_type`. `telegram.consumer.TELEGRAM_EVENTS` ro'yxatida bor.
DIGEST_EVENT = "task.daily_digest"

#: Redis kaliti — kuniga bir marta yuborishni kafolatlaydi. Ikki sutkalik TTL
#: yetarli: kalit faqat o'sha kun uchun ma'noli.
_DEDUPE_TTL_SECONDS = 2 * 24 * 3600

#: Xabarda sanab o'tiladigan eng ko'p topshiriq. Undan keyingisi «va yana N ta»
#: bo'lib yig'iladi — Telegram xabari 4096 belgidan oshsa umuman ketmaydi.
MAX_LISTED = 10


def _run_async(coro):
    from app.shared.celery.loop import run_async

    return run_async(coro)


@shared_task(
    name="app.celery.tasks.daily_digest.send_daily_digest",
    bind=True,
    max_retries=2,
)
def send_daily_digest(self):
    try:
        return _run_async(_do_digest())
    except Exception as exc:  # noqa: BLE001
        logger.error("send_daily_digest failed: %s", exc)
        raise self.retry(exc=exc, countdown=300)


async def _is_working_day(db, day) -> bool:
    """Mavjud ish taqvimidan foydalanadi — yangi qoida o'ylab topilmaydi.

    `calendar` domeni ish kunlari va bayramlarni allaqachon biladi
    (`SystemConfig.work_days`, `Holiday`). Shu yerda ikkinchi ta'rif yozilsa,
    bayram kuni birida ishlab, ikkinchisida ishlamaydigan holat chiqardi.
    """
    from app.domains.calendar.models import Holiday, SystemConfig

    cfg = (await db.execute(select(SystemConfig))).scalars().first()
    work_days = list(cfg.work_days) if cfg and cfg.work_days else [0, 1, 2, 3, 4]
    if day.weekday() not in work_days:
        return False

    holidays = (await db.execute(select(Holiday))).scalars().all()
    for h in holidays:
        if h.holiday_date == day:
            return False
        # Har yili takrorlanadigan bayram — oy/kun bo'yicha solishtiriladi.
        if h.is_recurring and (h.holiday_date.month, h.holiday_date.day) == (
            day.month,
            day.day,
        ):
            return False
    return True


def _compose(today_rows: list, overdue_rows: list, day_label: str) -> tuple[str, str]:
    """Bitta odam uchun sarlavha va matn."""
    title = "🌅 Bugungi topshiriqlar"
    lines: list[str] = [day_label, ""]

    if today_rows:
        lines.append(f"📌 Bugun muddati tugaydi — {len(today_rows)} ta:")
        for t, when in today_rows[:MAX_LISTED]:
            lines.append(f"  • {when} — {t}")
        if len(today_rows) > MAX_LISTED:
            lines.append(f"  • va yana {len(today_rows) - MAX_LISTED} ta")
        lines.append("")

    if overdue_rows:
        lines.append(f"🔴 Kechikkan — {len(overdue_rows)} ta:")
        for t, when in overdue_rows[:MAX_LISTED]:
            lines.append(f"  • {when} — {t}")
        if len(overdue_rows) > MAX_LISTED:
            lines.append(f"  • va yana {len(overdue_rows) - MAX_LISTED} ta")

    return title, "\n".join(lines).strip()


async def _do_digest() -> dict:
    from app.domains.tasks.models import Task, TaskAssignee, TaskStatus
    from app.domains.telegram import sender as tg_sender
    from app.shared.core.config import settings
    from app.shared.db.session import AsyncSessionLocal

    import redis.asyncio as aioredis

    now_local = datetime.now(TASHKENT)
    today = now_local.date()

    open_statuses = (
        TaskStatus.ASSIGNED,
        TaskStatus.IN_PROGRESS,
        TaskStatus.IN_REVIEW,
        TaskStatus.LOCKED,
    )

    day_start = datetime(today.year, today.month, today.day, tzinfo=TASHKENT)
    day_end = day_start + timedelta(days=1)

    sent = 0
    skipped = 0

    redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)

    async with AsyncSessionLocal() as db:
        if not await _is_working_day(db, today):
            logger.info("daily digest: %s ish kuni emas — o'tkazib yuborildi", today)
            return {"sent": 0, "reason": "not_a_working_day"}

        rows = (
            await db.execute(
                select(
                    TaskAssignee.user_id,
                    Task.title,
                    Task.deadline,
                )
                .join(Task, Task.id == TaskAssignee.task_id)
                .where(
                    Task.status.in_(open_statuses),
                    TaskAssignee.status.in_(open_statuses),
                    Task.deadline.is_not(None),
                    Task.deadline < day_end,
                )
                .order_by(Task.deadline.asc())
            )
        ).all()

        by_user: dict = {}
        for user_id, title, deadline in rows:
            local = deadline.astimezone(TASHKENT)
            bucket = by_user.setdefault(user_id, {"today": [], "overdue": []})
            label = f"{local.hour:02d}:{local.minute:02d}"
            if local >= day_start:
                bucket["today"].append((title, label))
            else:
                bucket["overdue"].append(
                    (title, f"{local.day:02d}.{local.month:02d} {label}")
                )

        day_label = f"{today.day:02d}.{today.month:02d}.{today.year}"

        for user_id, buckets in by_user.items():
            if not buckets["today"] and not buckets["overdue"]:
                continue

            # Kuniga bir marta — qayta ishga tushirish ikkinchi xabar yubormasin.
            key = f"digest:{today.isoformat()}:{user_id}"
            if not await redis.set(key, "1", ex=_DEDUPE_TTL_SECONDS, nx=True):
                skipped += 1
                continue

            title, body = _compose(buckets["today"], buckets["overdue"], day_label)
            try:
                result = await tg_sender.send_to_user(
                    db,
                    user_id=user_id,
                    event_type=DIGEST_EVENT,
                    title=title,
                    body=body,
                    # Ish kunining boshlanishi — bu vaqt tinch soatga tushmaydi,
                    # lekin sozlama noto'g'ri bo'lsa ham kunlik yagona xabar
                    # yo'qolmasligi kerak.
                    skip_quiet_hours=True,
                )
                if result.get("sent"):
                    sent += 1
            except Exception:  # noqa: BLE001 — bitta odam butun ishni to'xtatmasin
                logger.exception("daily digest: %s uchun yuborilmadi", user_id)

    logger.info(
        "daily digest: %s xodimga yuborildi, %s takror o'tkazib yuborildi",
        sent,
        skipped,
    )
    return {"sent": sent, "skipped": skipped, "users": len(by_user)}
