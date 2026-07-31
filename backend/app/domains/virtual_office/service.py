# -*- coding: utf-8 -*-
"""Virtual office xizmat qatlami — seans pipeline + real Task yaratish.

Oqim: manba (audio/chat/hujjat) → transkripsiya → Gemini xulosa+belgilash →
har bir belgilangan a'zo uchun real core Task (assignee + bildirishnoma) →
agentogram xabarlari + seansni saqlash.
"""
from __future__ import annotations

import asyncio
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("app.domains.virtual_office")

from app.domains.tasks.models import Task, TaskAssignee, TaskPriority, TaskStatus, TaskType
from app.domains.users.models import User
from app.shared.core.config import settings
from app.shared.db.session import AsyncSessionLocal
from app.shared.notifications import NotificationEvent, publisher as notifier

from . import gemini, membership
from .models import VoSession

_PRIORITY_MAP = {
    "yuqori": TaskPriority.HIGH,
    "o'rta": TaskPriority.MEDIUM,
    "o‘rta": TaskPriority.MEDIUM,
    "past": TaskPriority.LOW,
}


# Uzbekcha nisbiy muddat: "3 kun", "3 kun ichida", "2 hafta" → kun soni.
# (Asosiy yo'l — Gemini ISO qaytaradi; bu faqat zaxira parser.)
_UZ_REL_RE = re.compile(r"(\d+)\s*(kun|hafta|oy)", re.IGNORECASE)
_UZ_UNIT_DAYS = {"kun": 1, "hafta": 7, "oy": 30}


def _parse_due(raw: str | None) -> datetime | None:
    """Muddat matnini datetime ga aylantiradi (ISO afzal; nisbiy — zaxira)."""
    if not raw or not raw.strip():
        return None
    raw = raw.strip()

    # 1. Standart parser (ISO YYYY-MM-DD / datetime / ingliz "N days")
    try:
        from app.celery.tasks.ai_task_agent_worker import _parse_deadline

        dt = _parse_deadline(raw)
        if dt is not None:
            return dt
    except Exception:  # noqa: BLE001
        pass

    # 2. Zaxira: to'liq ISO datetime (soat bilan)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    # 3. Zaxira: o'zbekcha nisbiy muddat ("3 kun ichida", "2 hafta")
    m = _UZ_REL_RE.search(raw.lower())
    if m:
        days = int(m.group(1)) * _UZ_UNIT_DAYS[m.group(2).lower()]
        return datetime.now(timezone.utc) + timedelta(days=days)

    return None


async def _create_task_for_member(
    db: AsyncSession, creator: User, member: User, t: dict
) -> Task:
    priority = _PRIORITY_MAP.get((t.get("priority") or "").lower(), TaskPriority.MEDIUM)
    deadline = _parse_due(t.get("due_date"))
    if deadline is None:
        deadline = datetime.now(timezone.utc) + timedelta(days=settings.DEFAULT_DEADLINE_DAYS)

    task = Task(
        title=(t.get("title") or "Topshiriq").strip()[:500],
        description=t.get("description"),
        type=TaskType.SIMPLE,
        priority=priority,
        creator_id=creator.id,
        department_id=member.department_id,
        deadline=deadline,
        status=TaskStatus.CREATED,
        tags=["voice_agent", "virtual_office"],
    )
    db.add(task)
    await db.flush()

    # task-flow gate: V-office lets Gemini pick a member, so the pick may fall
    # outside the creator's flow policy. Don't hard-fail the whole session —
    # if the member is allowed, assign; otherwise create unassigned + flag for
    # a reviewer to reassign to an allowed user.
    from app.domains.taskflow import service as flow_service

    allowed, rejected = await flow_service.split_assignees(db, creator, [member.id])
    if allowed:
        db.add(
            TaskAssignee(
                task_id=task.id,
                user_id=member.id,
                is_responsible=True,
                status=TaskStatus.ASSIGNED,
            )
        )
        task.status = TaskStatus.ASSIGNED
    if rejected:
        await flow_service.flag_task_for_review(
            db, task, creator=creator, rejected_ids=rejected, context="virtual_office"
        )
    return task


async def process_assignment(
    db: AsyncSession,
    sess: VoSession,
    creator: User,
    transcript: str,
    members: list[User],
    *,
    is_document: bool = False,
) -> VoSession:
    """Transkripsiyadan topshiriqlarni ajratib, real Tasklar yaratadi va seansni yangilaydi."""
    # Live status — poller "Tahlil" bosqichini ko'rsatadi
    sess.status = "summarizing"
    await db.commit()
    # Department nomlarini bir so'rovda olish — Gemini bo'lim bo'yicha to'g'ri belgilashi uchun
    dept_ids = {m.department_id for m in members if m.department_id}
    dept_names = await membership._dept_name_map(db, dept_ids)
    # Ofis turi (Raxbar / bo'lim boshlig'i) — belgilash qoidasini tanlaydi
    scope = "top" if membership._is_top(creator) else "department"

    member_payload = [
        {
            "id": str(m.id),
            "full_name": m.full_name,
            "role": m.role.value if hasattr(m.role, "value") else str(m.role),
            "level": m.level,
            "department_name": dept_names.get(m.department_id),
            # Must mirror membership._member_dict — both feed the same prompt.
            "role_description": m.role_description,
            "role_description_self": m.role_description_self,
        }
        for m in members
    ]
    member_by_id = {str(m.id): m for m in members}

    try:
        if is_document:
            result = await gemini.summarize_document_and_assign(transcript, member_payload, scope=scope)
        else:
            result = await gemini.summarize_and_assign(transcript, member_payload, scope=scope)
    except gemini.GeminiOutputTooLong:
        # Xom "Unterminated string ..." o'rniga sababni aytadigan xabar.
        logger.warning(
            "virtual_office: Gemini javobi MAX_TOKENS ga tiqildi, session %s", sess.id
        )
        sess.status = "failed"
        sess.error_message = (
            "Nutq juda uzun — topshiriqlarni ajratib bo'lmadi. "
            "Yozuvni qisqaroq qismlarga bo'lib qayta yuboring."
        )
        await db.commit()
        return sess
    except Exception as exc:  # noqa: BLE001
        logger.exception("virtual_office: Gemini assignment failed for session %s", sess.id)
        sess.status = "failed"
        sess.error_message = str(exc)[:1000]
        await db.commit()
        return sess

    summary = result.get("summary") or ""
    raw_tasks = result.get("tasks") or []

    messages: list[dict] = [
        {"role": "user", "name": creator.full_name, "text": transcript, "ts": _now()},
        {"role": "kotib", "name": "Kotib", "text": summary or "Topshiriqlar tahlil qilindi.", "ts": _now()},
    ]
    created_ids: list[str] = []

    for t in raw_tasks:
        member = member_by_id.get(str(t.get("member_id")))
        if member is None:
            # Gemini noto'g'ri id qaytarsa — birinchi a'zoga fallback
            member = members[0] if members else None
        if member is None:
            continue
        task = await _create_task_for_member(db, creator, member, t)
        created_ids.append(str(task.id))
        messages.append(
            {
                "role": "xodim",
                "name": member.full_name,
                "text": f"Qabul qilindi: {task.title}",
                "ts": _now(),
                "task_id": str(task.id),
            }
        )

    sess.transcript = transcript
    sess.summary = summary
    sess.messages = messages
    sess.created_task_ids = created_ids
    sess.status = "done"
    await db.flush()

    # Bildirishnomalar (commit dan oldin — bir tranzaksiyada)
    for t, tid in zip(raw_tasks, created_ids):
        member = member_by_id.get(str(t.get("member_id"))) or (members[0] if members else None)
        if member is None:
            continue
        await notifier.publish(
            db,
            NotificationEvent(
                user_id=member.id,
                notif_type="task_assigned",
                event_type="task.assigned",
                title=f"Ovozli topshiriq: {(t.get('title') or '')[:80]}",
                body=(t.get("description") or "")[:240],
                data={"task_id": tid, "source": "virtual_office"},
                sender_id=creator.id,
            ),
        )

    await db.commit()
    await db.refresh(sess)
    return sess


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Background processing — POST returns fast, frontend polls GET /sessions/{id}
# ---------------------------------------------------------------------------
async def _set_status(sess_id: uuid.UUID, status: str, error: str | None = None) -> None:
    """Seans holatini alohida (committed) tranzaksiyada yangilaydi — poller ko'radi."""
    async with AsyncSessionLocal() as db:
        vals: dict = {"status": status}
        if error is not None:
            vals["error_message"] = error[:1000]
        await db.execute(update(VoSession).where(VoSession.id == sess_id).values(**vals))
        await db.commit()


def spawn(coro) -> None:
    """Fon vazifasini event-loopda ishga tushiradi (xatolar log qilinadi)."""
    task = asyncio.create_task(coro)

    def _done(t: asyncio.Task) -> None:
        exc = t.exception()
        if exc:
            logger.exception("virtual_office background task crashed", exc_info=exc)

    task.add_done_callback(_done)


async def run_audio(sess_id: uuid.UUID, creator_id: uuid.UUID, audio: bytes, mime: str) -> None:
    """Audio seansini fonda qayta ishlaydi: STT → topshiriq ajratish."""
    try:
        await _set_status(sess_id, "transcribing")
        transcript = await gemini.transcribe(audio, mime_type=mime)
        if not transcript:
            await _set_status(sess_id, "failed", "Transkripsiya bo'sh")
            return
        await _finish(sess_id, creator_id, transcript, is_document=False)
    except Exception as exc:  # noqa: BLE001
        logger.exception("virtual_office: audio background failed for %s", sess_id)
        await _set_status(sess_id, "failed", str(exc))


async def run_document(sess_id: uuid.UUID, creator_id: uuid.UUID, data: bytes) -> None:
    """PDF seansini fonda qayta ishlaydi: matn ajratish → topshiriq ajratish."""
    try:
        await _set_status(sess_id, "transcribing")
        text = await asyncio.get_event_loop().run_in_executor(None, gemini.extract_pdf_text, data)
        if not text:
            await _set_status(sess_id, "failed", "Hujjatdan matn ajratib bo'lmadi")
            return
        await _finish(sess_id, creator_id, text, is_document=True)
    except Exception as exc:  # noqa: BLE001
        logger.exception("virtual_office: document background failed for %s", sess_id)
        await _set_status(sess_id, "failed", str(exc))


async def run_chat(sess_id: uuid.UUID, creator_id: uuid.UUID, text: str) -> None:
    """Chat seansini fonda qayta ishlaydi: to'g'ridan-to'g'ri topshiriq ajratish."""
    try:
        await _finish(sess_id, creator_id, text, is_document=False)
    except Exception as exc:  # noqa: BLE001
        logger.exception("virtual_office: chat background failed for %s", sess_id)
        await _set_status(sess_id, "failed", str(exc))


async def _finish(sess_id: uuid.UUID, creator_id: uuid.UUID, transcript: str, *, is_document: bool) -> None:
    """Yangi sessiyada seans + a'zolarni qayta yuklab, topshiriqlarni yaratadi."""
    async with AsyncSessionLocal() as db:
        sess = (
            await db.execute(select(VoSession).where(VoSession.id == sess_id))
        ).scalar_one_or_none()
        if sess is None:
            return
        creator = (
            await db.execute(select(User).where(User.id == creator_id))
        ).scalar_one_or_none()
        if creator is None:
            await _set_status(sess_id, "failed", "Creator topilmadi")
            return
        members = await membership.assignable_members(db, creator)
        if not members:
            await _set_status(sess_id, "failed", "Ofisda a'zo yo'q")
            return
        await process_assignment(db, sess, creator, transcript, members, is_document=is_document)


async def session_tasks(db: AsyncSession, sess: VoSession) -> list[dict]:
    """Seansga bog'langan core Tasklarni assignee bilan qaytaradi."""
    ids = [uuid.UUID(x) for x in (sess.created_task_ids or [])]
    if not ids:
        return []
    rows = (await db.execute(select(Task).where(Task.id.in_(ids)))).scalars().all()
    out = []
    for task in rows:
        assignee = (
            await db.execute(select(TaskAssignee).where(TaskAssignee.task_id == task.id))
        ).scalars().first()
        a_user = None
        if assignee:
            a_user = (await db.execute(select(User).where(User.id == assignee.user_id))).scalar_one_or_none()
        out.append(
            {
                "id": str(task.id),
                "title": task.title,
                "description": task.description,
                "priority": task.priority.value if hasattr(task.priority, "value") else str(task.priority),
                "assignee_id": str(a_user.id) if a_user else None,
                "assignee_name": a_user.full_name if a_user else None,
                "deadline": task.deadline,
            }
        )
    return out
