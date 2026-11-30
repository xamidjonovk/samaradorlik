"""Celery task: TASK_FLOW.md §10 escalation engine.

Scans tasks whose deadline elapsed > ESCALATION_THRESHOLD_HOURS ago, sets
the ESCALATED sub-state flag (idempotent — flag service de-dupes), and
notifies THIS TASK's own chain. After flag-set, evaluates each affected
assignee for the repeat-offender threshold and locks `assignment_locked`
if hit.

KIMGA XABAR KETADI (o'zgartirildi): ilgari har bir eskalatsiya tizimdagi
BARCHA rahbar va super-adminga ketardi — o'zi ko'rmagan, bermagan va
bo'limiga aloqasi yo'q topshiriq haqida ham. Bir kunda o'nlab shunday xabar
kelsa, hammasi o'qilmay qoladi va eskalatsiya ogohlantirish kuchini
yo'qotadi. Endi faqat aloqador odamlar: topshiriqni bergan (va uni yuqoriga
bergan zanjir), hamda topshiriq bo'limining boshlig'i. Qarang:
`_escalation_recipients`.

TELEGRAM: bu yerdagi xabar endi Telegramga ketmaydi — faqat ilova ichidagi
bildirishnoma va push. Telegramda uning o'rniga kuniga BITTA yig'ma ro'yxat
bor: `overdue_digest.py` (ish kunlari 08:00), u ham aynan shu moduldagi
`_escalation_recipients` ta'rifidan foydalanadi.

LOCKED / terminal tasks and BLOCKED-paused tasks are skipped — same logic
as deadline_check (they aren't the executor's fault). Already-ESCALATED
tasks are skipped to avoid re-notifying.

Runs every ESCALATION_SCAN_INTERVAL_MIN minutes via Celery Beat.
"""
import logging
import uuid
from datetime import datetime, timedelta, timezone

from celery import shared_task
from sqlalchemy import and_, select
from sqlalchemy.orm import selectinload

logger = logging.getLogger(__name__)


def _run_async(coro):
    """Run on the worker's persistent loop — see app.shared.celery.loop."""
    from app.shared.celery.loop import run_async

    return run_async(coro)


@shared_task(
    name="app.celery.tasks.escalation_check.check_escalations",
    bind=True,
    max_retries=3,
)
def check_escalations(self):
    try:
        _run_async(_do_check_escalations())
    except Exception as exc:
        logger.error(f"check_escalations failed: {exc}")
        raise self.retry(exc=exc, countdown=60)


async def _do_check_escalations():
    from app.domains.audit.models import AuditLog
    from app.domains.tasks import escalation as esc_svc
    from app.domains.tasks import flags as flag_svc
    from app.domains.tasks.models import Task, TaskFlagType, TaskStatus
    from app.domains.users.models import User
    from app.shared.core.config import settings
    from app.shared.db.session import AsyncSessionLocal

    now = datetime.now(timezone.utc)
    threshold = now - timedelta(hours=settings.ESCALATION_THRESHOLD_HOURS)
    terminal = (
        TaskStatus.COMPLETED,
        TaskStatus.CANCELLED,
        TaskStatus.ARCHIVED,
        TaskStatus.LOCKED,
    )

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Task)
            .options(selectinload(Task.assignees))
            .where(
                and_(
                    Task.deadline.is_not(None),
                    Task.deadline < threshold,
                    Task.deadline_paused_at.is_(None),
                    Task.status.notin_(terminal),
                )
            )
        )
        tasks = result.scalars().all()

        escalated = 0
        affected_user_ids: set[uuid.UUID] = set()

        for task in tasks:
            if await flag_svc.has_flag(db, task.id, TaskFlagType.ESCALATED):
                continue

            await flag_svc.set_flag(
                db,
                task_id=task.id,
                flag_type=TaskFlagType.ESCALATED,
                reason=(
                    f"Auto-escalated: deadline passed > "
                    f"{settings.ESCALATION_THRESHOLD_HOURS}h ago"
                ),
            )
            db.add(AuditLog(
                entity_type="task",
                entity_id=str(task.id),
                action="flag_escalated_auto",
                new_data={
                    "flag": TaskFlagType.ESCALATED.value,
                    "trigger": "deadline_threshold_exceeded",
                    "threshold_hours": settings.ESCALATION_THRESHOLD_HOURS,
                },
                user_id=None,
            ))
            escalated += 1
            for a in task.assignees:
                affected_user_ids.add(a.user_id)

            await _notify_hierarchy(db=db, task=task, now=now)

        # Repeat-offender pass — must run AFTER flag insertion above so the
        # newly-set ESCALATED flags are counted in the active total.
        if affected_user_ids:
            await db.flush()
            for uid in affected_user_ids:
                user = await db.get(User, uid)
                if user is None or user.assignment_locked:
                    continue
                count = await esc_svc.count_active_escalations(db, uid)
                if count < settings.ESCALATION_REPEAT_LIMIT:
                    continue
                changed = await esc_svc.lock_user_assignments(
                    db,
                    user,
                    reason=(
                        f"Auto-locked: {count} active escalated tasks "
                        f"(limit {settings.ESCALATION_REPEAT_LIMIT})"
                    ),
                    now=now,
                )
                if changed:
                    db.add(AuditLog(
                        entity_type="user",
                        entity_id=str(user.id),
                        action="assignment_locked",
                        new_data={
                            "trigger": "repeat_escalations",
                            "active_escalated_count": count,
                            "limit": settings.ESCALATION_REPEAT_LIMIT,
                        },
                        user_id=None,
                    ))
                    await _notify_user_locked(
                        db=db,
                        user=user,
                        active_count=count,
                    )

        await db.commit()
        logger.info(
            "Escalation pass: flagged=%s users_evaluated=%s",
            escalated,
            len(affected_user_ids),
        )


#: Ota-topshiriqlar zanjirida ko'pi bilan shuncha pog'ona yuqoriga chiqiladi.
#: Ma'lumotda halqa paydo bo'lsa (bo'lmasligi kerak, lekin) sikl cheksiz
#: aylanmasin.
MAX_CHAIN_DEPTH = 10


async def _department_heads(db, department_id) -> list:
    """Berilgan bo'limning faol boshliqlari."""
    from app.domains.users.models import User
    from app.shared.core.rbac import Role

    if department_id is None:
        return []
    rows = await db.execute(
        select(User).where(
            User.role == Role.BOLIM_BOSHLIGHI,
            User.department_id == department_id,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
    )
    return list(rows.scalars().all())


async def _escalation_recipients(db, task) -> dict:
    """Eskalatsiya xabari kimga ketishi — SHU topshiriqning o'z zanjiri.

    Uch manba, `user_id` bo'yicha takrorlanmaydi:
      1. topshiriqni bergan odam — javob u bilan boshlanadi;
      2. ota-topshiriqlar zanjiridagi yaratuvchilar — hokim bo'lim boshlig'iga,
         u o'z xodimiga bergan bo'lsa, hokim ham bilishi kerak;
      3. topshiriq bo'limining boshlig'i — o'z bo'limi kechikkanini biladi.

    Tizimdagi barcha rahbar/super-adminga ATAYLAB yuborilmaydi: aloqasi yo'q
    odamga kelgan xabar keyingi safar o'qilmay qoladi.
    """
    from app.domains.tasks.models import Task
    from app.domains.users.models import User

    user_ids: set[uuid.UUID] = set()

    node = task
    for _ in range(MAX_CHAIN_DEPTH):
        if node is None:
            break
        if node.creator_id is not None:
            user_ids.add(node.creator_id)
        if node.parent_task_id is None:
            break
        node = await db.get(Task, node.parent_task_id)

    for head in await _department_heads(db, task.department_id):
        user_ids.add(head.id)

    if not user_ids:
        return {}

    rows = await db.execute(
        select(User).where(
            User.id.in_(user_ids),
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
    )
    return {u.id: u for u in rows.scalars().all()}


async def _notify_hierarchy(*, db, task, now: datetime) -> None:
    """Send TASK_ESCALATED to this task's own chain — see `_escalation_recipients`."""
    from app.domains.notifications.models import (
        Notification,
        NotificationChannel,
        NotificationSendSource,
        NotificationType,
    )
    from app.domains.notifications.service import enqueue_push
    from app.shared.kafka.producer import publish_notification

    recipients = await _escalation_recipients(db, task)
    if not recipients:
        return

    title = f"Eskalatsiya: {task.title}"
    body = "Topshiriq muddati o'tib ketdi va eskalatsiya qilindi."[:240]
    data = {
        "task_id": str(task.id),
        "deadline": task.deadline.isoformat() if task.deadline else None,
        "flag": "escalated",
    }
    for uid in recipients:
        nid = uuid.uuid4()
        db.add(
            Notification(
                id=nid,
                user_id=uid,
                type=NotificationType.TASK_ESCALATED,
                title=title,
                body=body,
                data=data,
                channel=NotificationChannel.IN_APP,
            )
        )
        await publish_notification(
            user_id=str(uid),
            notif_type=NotificationType.TASK_ESCALATED.value,
            title=title,
            body=body,
            data=data,
            channels=["push", "in_app"],
        )
        enqueue_push(
            user_id=uid,
            event_type="task.escalated",
            title=title,
            body=body,
            data={**data, "id": str(nid)},
            source=NotificationSendSource.SYSTEM,
        )


async def _notify_user_locked(*, db, user, active_count: int) -> None:
    """Bloklangan xodimning o'ziga va uning bo'lim boshlig'iga xabar.

    Ilgari bu ham butun rahbariyatga ketardi. Amalda bu xabar ikki odamga
    kerak: xodimning o'ziga (nega yangi topshiriq kelmayotganini bilsin) va
    unga topshiriq beradigan bo'lim boshlig'iga.
    """
    from app.domains.notifications.models import (
        Notification,
        NotificationChannel,
        NotificationSendSource,
        NotificationType,
    )
    from app.domains.notifications.service import enqueue_push
    from app.shared.kafka.producer import publish_notification

    recipients: dict[uuid.UUID, object] = {user.id: user}
    for head in await _department_heads(db, user.department_id):
        recipients.setdefault(head.id, head)

    title = "Yangi topshiriqlar bloklandi"
    body = (
        f"{user.full_name} foydalanuvchisida {active_count} ta eskalatsiya "
        f"qilingan topshiriq bor. Yangi topshiriq berish bloklangan."
    )[:240]
    data = {
        "user_id": str(user.id),
        "active_escalated": active_count,
    }
    for uid in recipients:
        nid = uuid.uuid4()
        db.add(
            Notification(
                id=nid,
                user_id=uid,
                type=NotificationType.TASK_REASSIGNMENT_LOCKED,
                title=title,
                body=body,
                data=data,
                channel=NotificationChannel.IN_APP,
            )
        )
        await publish_notification(
            user_id=str(uid),
            notif_type=NotificationType.TASK_REASSIGNMENT_LOCKED.value,
            title=title,
            body=body,
            data=data,
            channels=["push", "in_app"],
        )
        enqueue_push(
            user_id=uid,
            event_type="task.reassignment_locked",
            title=title,
            body=body,
            data={**data, "id": str(nid)},
            source=NotificationSendSource.SYSTEM,
        )
