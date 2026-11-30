"""Majlis — business logic.

Everything that is not HTTP plumbing lives here: the timezone boundary maths,
the visibility scope, the capability seam, the Telegram fan-out and the
reminder re-arming rule. `api.py` only validates, calls in, and serialises.

Three rules this module exists to keep in one place:

1. **UTC in the database, Asia/Tashkent at the edges.** A "day" is a Tashkent
   day. Computing it in UTC would flip the calendar and the sidebar badge at
   05:00 local every morning.
2. **A failed Telegram send never fails the meeting.** The row is committed
   before any message is attempted; delivery outcomes are recorded afterwards.
3. **Reminder idempotency is per participant.** See models.MajlisParticipant.
"""
from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.majlis.models import (
    REMINDER_LEAD_HOURS,
    Majlis,
    MajlisFile,
    MajlisParticipant,
    MajlisStatus,
    NoticeStatus,
)
from app.domains.majlis.schemas import (
    MajlisFileOut,
    MajlisListItemOut,
    MajlisOut,
    MajlisParticipantOut,
)
from app.domains.users.models import User

logger = logging.getLogger(__name__)

TASHKENT = ZoneInfo("Asia/Tashkent")

#: Telegram event types. Neither is in `telegram.format.EVENT_HEADLINES`, which
#: is deliberate — that table documents the fallback ("an event missing from
#: this table falls back to its own title"), so a good Uzbek title renders a
#: correct card with no change to the shared formatter.
EVENT_CREATED = "majlis.created"
EVENT_REMINDER = "majlis.reminder"

#: WebSocket nudges — payload carries no count, exactly like the assistant
#: badge events: "something changed, refetch now".
WS_CREATED = "majlis.created"
WS_UPDATED = "majlis.updated"
WS_CANCELLED = "majlis.cancelled"

UZ_MONTHS = [
    "yanvar", "fevral", "mart", "aprel", "may", "iyun",
    "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr",
]


# ---------------------------------------------------------------------------
# Timezone helpers
# ---------------------------------------------------------------------------

def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def to_tashkent(dt: datetime) -> datetime:
    """UTC (or naive-assumed-UTC) → Asia/Tashkent."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(TASHKENT)


def tashkent_today() -> date:
    return now_utc().astimezone(TASHKENT).date()


def day_bounds_utc(day: date) -> tuple[datetime, datetime]:
    """UTC half-open range [start, end) covering one Asia/Tashkent day."""
    start_local = datetime(day.year, day.month, day.day, tzinfo=TASHKENT)
    end_local = start_local + timedelta(days=1)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def month_bounds_utc(year: int, month: int) -> tuple[datetime, datetime]:
    """UTC half-open range covering one Asia/Tashkent calendar month."""
    start_local = datetime(year, month, 1, tzinfo=TASHKENT)
    if month == 12:
        end_local = datetime(year + 1, 1, 1, tzinfo=TASHKENT)
    else:
        end_local = datetime(year, month + 1, 1, tzinfo=TASHKENT)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def format_uz(dt_utc: datetime) -> str:
    """`3-avgust 2026, 15:30` — Tashkent wall time, for Telegram."""
    local = to_tashkent(dt_utc)
    return (
        f"{local.day}-{UZ_MONTHS[local.month - 1]} {local.year}, "
        f"{local.hour:02d}:{local.minute:02d}"
    )


# ---------------------------------------------------------------------------
# Capability seam — §1.3 "build the seam now, open it by default"
# ---------------------------------------------------------------------------

async def assert_can_include(
    db: AsyncSession, creator: User, participant_ids: list[uuid.UUID]
) -> None:
    """May `creator` invite exactly these people?

    TODAY: open to everyone — nobody is rejected, so current behaviour is
    unchanged. The admin rule ("who can create, and for whom") lands inside
    this one function later; no endpoint has to move, because every write path
    already routes through here.

    The data needed by that future rule is already recorded: `Majlis.creator_id`
    plus the participant rows.
    """
    return


def can_manage(majlis: Majlis, user: User, has_manage_permission: bool) -> bool:
    """Creator always; anyone holding `majlis:manage` otherwise."""
    return majlis.creator_id == user.id or has_manage_permission


# ---------------------------------------------------------------------------
# Visibility scope
# ---------------------------------------------------------------------------

def visible_query(user: User, can_view_all: bool) -> Select:
    """Base SELECT over `Majlis` limited to what `user` may see.

    Participants + creator, plus holders of `majlis:view_all`.
    """
    stmt = select(Majlis).where(Majlis.deleted_at.is_(None))
    if can_view_all:
        return stmt
    return stmt.where(
        or_(
            Majlis.creator_id == user.id,
            Majlis.id.in_(
                select(MajlisParticipant.majlis_id).where(
                    MajlisParticipant.user_id == user.id
                )
            ),
        )
    )


async def load_visible(
    db: AsyncSession, majlis_id: uuid.UUID, user: User, can_view_all: bool
) -> Majlis | None:
    stmt = visible_query(user, can_view_all).where(Majlis.id == majlis_id)
    return (await db.execute(stmt)).scalar_one_or_none()


# ---------------------------------------------------------------------------
# Finished vs upcoming
# ---------------------------------------------------------------------------

def _end_expr():
    """SQL expression for when a meeting ends: starts_at + duration."""
    # make_interval(years, months, weeks, days, hours, mins, secs)
    return Majlis.starts_at + func.make_interval(
        0, 0, 0, 0, 0, Majlis.duration_minutes
    )


def not_finished_condition(now: datetime | None = None):
    """Still ahead, not cancelled — belongs on the calendar.

    "Closed" means one of two things, and both leave the day's agenda:
      • the slot has passed (`starts_at + duration <= now`), or
      • it was cancelled — cancelling ends a meeting immediately, there is
        nothing left to attend, so it should not sit on a future day pretending
        to be an appointment.
    """
    return and_(
        _end_expr() > (now or now_utc()),
        Majlis.status != MajlisStatus.CANCELLED,
    )


def finished_condition(now: datetime | None = None):
    """Over or called off — belongs in the history list."""
    return or_(
        _end_expr() <= (now or now_utc()),
        Majlis.status == MajlisStatus.CANCELLED,
    )


def is_finished(majlis: Majlis, now: datetime | None = None) -> bool:
    """Python-dagi aynan `finished_condition` bilan bir xil qoida.

    Kalendar belgisining rangi va kun ro'yxatidagi guruh shu bitta funksiyadan
    keladi — ikkalasi hech qachon bir-biriga zid javob bermasin.
    """
    now = now or now_utc()
    if majlis.status == MajlisStatus.CANCELLED:
        return True
    starts = majlis.starts_at
    if starts.tzinfo is None:
        starts = starts.replace(tzinfo=timezone.utc)
    return starts + timedelta(minutes=majlis.duration_minutes) <= now


# ---------------------------------------------------------------------------
# Reminder arming
# ---------------------------------------------------------------------------

def should_skip_reminder(starts_at_utc: datetime, *, at: datetime | None = None) -> bool:
    """True when the meeting starts inside the reminder lead window.

    The creation notice reached everyone moments ago; a near-identical reminder
    minutes later is noise, so it is suppressed rather than sent.
    """
    at = at or now_utc()
    return starts_at_utc <= at + timedelta(hours=REMINDER_LEAD_HOURS)


async def rearm_reminder_if_needed(
    db: AsyncSession, majlis: Majlis, old_starts_at: datetime
) -> bool:
    """Recompute reminder state after the meeting time moved.

    Rule (Phase 2 decision):
      • moved so the meeting is now MORE than the lead window away
        → clear every `reminder_sent_at`, so a fresh reminder fires against the
          new time;
      • moved but still inside the lead window
        → leave it. Anyone already reminded stays reminded (no duplicate);
          anyone not yet reminded is still picked up by the next sweep tick.

    Returns True when the reminder was re-armed.
    """
    if majlis.starts_at == old_starts_at:
        return False

    majlis.reminder_armed_for = majlis.starts_at
    majlis.skip_reminder = should_skip_reminder(majlis.starts_at)

    if majlis.skip_reminder:
        return False

    rows = (
        await db.execute(
            select(MajlisParticipant).where(
                MajlisParticipant.majlis_id == majlis.id,
                MajlisParticipant.reminder_sent_at.is_not(None),
            )
        )
    ).scalars().all()
    for p in rows:
        p.reminder_sent_at = None
        p.reminder_status = None
    return True


# ---------------------------------------------------------------------------
# Telegram fan-out
# ---------------------------------------------------------------------------

def _status_from_result(result: dict) -> tuple[str, str | None]:
    """Map `telegram.sender.send_to_user`'s dict onto (status, error)."""
    if result.get("sent"):
        return NoticeStatus.SENT.value, None
    if result.get("skipped"):
        reason = str(result.get("reason") or "failed")
        known = {s.value for s in NoticeStatus}
        return (reason if reason in known else NoticeStatus.FAILED.value), None
    return NoticeStatus.FAILED.value, str(result.get("error") or "")[:500]


def creation_message(majlis: Majlis, creator_name: str) -> tuple[str, str]:
    title = "📅 Yangi majlis"
    lines = [
        f"Nomi: {majlis.title}",
        f"Sana va vaqt: {format_uz(majlis.starts_at)}",
    ]
    # Joy — xabardagi eng amaliy qator: odam qayerga borishini yoki qaysi
    # havolani bosishini shundan biladi.
    if majlis.location:
        lines.append(f"Joyi: {majlis.location}")
    lines.append(f"Tashkilotchi: {creator_name}")
    if majlis.description:
        brief = majlis.description.strip().replace("\n", " ")
        if len(brief) > 200:
            brief = brief[:197] + "..."
        lines.append(f"Izoh: {brief}")
    return title, "\n".join(lines)


def reminder_message(majlis: Majlis, creator_name: str) -> tuple[str, str]:
    title = "⏰ Majlisga 2 soat qoldi"
    lines = [
        f"Nomi: {majlis.title}",
        f"Boshlanish: {format_uz(majlis.starts_at)}",
    ]
    if majlis.location:
        lines.append(f"Joyi: {majlis.location}")
    lines.append(f"Tashkilotchi: {creator_name}")
    if majlis.description:
        brief = majlis.description.strip().replace("\n", " ")
        if len(brief) > 200:
            brief = brief[:197] + "..."
        lines.append(f"Izoh: {brief}")
    return title, "\n".join(lines)


async def send_creation_notices(
    db: AsyncSession,
    majlis: Majlis,
    creator_name: str,
    *,
    only_user_ids: list[uuid.UUID] | None = None,
) -> None:
    """Deliver the creation notice to participants that have not had it.

    Idempotent: a row whose `notice_sent_at` is set is never touched again, so
    a retried request cannot double-send.

    Sequential rather than gathered: `send_to_user` reads policy and prefs on
    the session it is handed, and one AsyncSession must not be driven
    concurrently.

    Never raises — the meeting already exists and must survive a dead bot.
    """
    from app.domains.telegram import sender as tg_sender

    title, body = creation_message(majlis, creator_name)

    rows = (
        await db.execute(
            select(MajlisParticipant).where(
                MajlisParticipant.majlis_id == majlis.id,
                MajlisParticipant.notice_sent_at.is_(None),
            )
        )
    ).scalars().all()

    for p in rows:
        if only_user_ids is not None and p.user_id not in only_user_ids:
            continue
        try:
            result = await tg_sender.send_to_user(
                db,
                user_id=p.user_id,
                event_type=EVENT_CREATED,
                title=title,
                body=body,
            )
            status, error = _status_from_result(result)
        except Exception as exc:  # noqa: BLE001 — delivery must never break creation
            logger.warning("majlis: creation notice failed for %s: %s", p.user_id, exc)
            status, error = NoticeStatus.FAILED.value, str(exc)[:500]

        p.notice_sent_at = now_utc()
        p.notice_status = status
        p.notice_error = error


async def send_reminders(db: AsyncSession, majlis: Majlis, creator_name: str) -> int:
    """Deliver the 2-hour reminder to participants that have not had it.

    `skip_quiet_hours=True`: a meeting reminder is time-critical. Losing the
    08:00 reminder to a quiet-hours window would defeat the feature — unlike a
    task notification, it cannot usefully arrive later.

    Returns how many messages were actually delivered.
    """
    from app.domains.telegram import sender as tg_sender

    title, body = reminder_message(majlis, creator_name)

    rows = (
        await db.execute(
            select(MajlisParticipant).where(
                MajlisParticipant.majlis_id == majlis.id,
                MajlisParticipant.reminder_sent_at.is_(None),
            )
        )
    ).scalars().all()

    delivered = 0
    for p in rows:
        try:
            result = await tg_sender.send_to_user(
                db,
                user_id=p.user_id,
                event_type=EVENT_REMINDER,
                title=title,
                body=body,
                skip_quiet_hours=True,
            )
            status, _ = _status_from_result(result)
        except Exception as exc:  # noqa: BLE001
            logger.warning("majlis: reminder failed for %s: %s", p.user_id, exc)
            status = NoticeStatus.FAILED.value

        p.reminder_sent_at = now_utc()
        p.reminder_status = status
        if status == NoticeStatus.SENT.value:
            delivered += 1

    return delivered


# ---------------------------------------------------------------------------
# WebSocket nudges
# ---------------------------------------------------------------------------

async def notify_watchers(db: AsyncSession, majlis: Majlis, event: str) -> None:
    """Tell everyone involved that this meeting changed.

    Reuses the shared registry; carries no count, so two open tabs both refetch
    the authoritative number instead of trusting a pushed integer. A missed
    nudge costs seconds of staleness and must never break the request.
    """
    from app.shared.kafka.ws_client import broadcast_to_user

    try:
        user_ids = {str(majlis.creator_id)}
        rows = (
            await db.execute(
                select(MajlisParticipant.user_id).where(
                    MajlisParticipant.majlis_id == majlis.id
                )
            )
        ).all()
        user_ids.update(str(uid) for (uid,) in rows)

        message = {"event": event, "data": {"majlis_id": str(majlis.id)}}
        for uid in user_ids:
            await broadcast_to_user(uid, message)
    except Exception:  # noqa: BLE001
        logger.exception("majlis: ws notify failed for %s", event)


# ---------------------------------------------------------------------------
# Counting
# ---------------------------------------------------------------------------

async def today_count(db: AsyncSession, user: User) -> int:
    """Meetings today (Asia/Tashkent) that have NOT finished yet.

    Phase 2 decision: unfinished rather than all-of-today, so the number drains
    through the day and still means something at 16:00.

    Scoped to the caller — participant or creator. `majlis:view_all` is
    deliberately NOT honoured here: a global count on a personal badge would
    show a rahbar a number that has nothing to do with their own day.
    """
    start_utc, end_utc = day_bounds_utc(tashkent_today())
    now = now_utc()

    stmt = (
        select(func.count())
        .select_from(Majlis)
        .where(
            Majlis.deleted_at.is_(None),
            Majlis.starts_at >= start_utc,
            Majlis.starts_at < end_utc,
            # Same rule the calendar uses: not over, not cancelled.
            not_finished_condition(now),
            or_(
                Majlis.creator_id == user.id,
                Majlis.id.in_(
                    select(MajlisParticipant.majlis_id).where(
                        MajlisParticipant.user_id == user.id
                    )
                ),
            ),
        )
    )
    return int((await db.execute(stmt)).scalar_one() or 0)


# ---------------------------------------------------------------------------
# Serialisation
# ---------------------------------------------------------------------------

def _creator_name(majlis: Majlis) -> str | None:
    creator = getattr(majlis, "creator", None)
    return getattr(creator, "full_name", None) if creator else None


def to_list_item(majlis: Majlis, *, now: datetime | None = None) -> MajlisListItemOut:
    return MajlisListItemOut(
        id=majlis.id,
        title=majlis.title,
        location=majlis.location,
        starts_at=majlis.starts_at,
        duration_minutes=majlis.duration_minutes,
        status=majlis.status,
        creator_id=majlis.creator_id,
        creator_name=_creator_name(majlis),
        participant_count=len(majlis.participants or []),
        file_count=len(majlis.files or []),
        closed=is_finished(majlis, now),
    )


def to_detail(majlis: Majlis, *, can_manage_flag: bool) -> MajlisOut:
    participants: list[MajlisParticipantOut] = []
    for p in sorted(majlis.participants or [], key=lambda x: x.added_at):
        u = getattr(p, "user", None)
        participants.append(
            MajlisParticipantOut(
                user_id=p.user_id,
                full_name=getattr(u, "full_name", None) or "—",
                department_id=getattr(u, "department_id", None),
                job_title=getattr(u, "job_title", None),
                telegram_linked=bool(getattr(u, "telegram_user_id", None)),
                notice_status=p.notice_status,
                notice_sent_at=p.notice_sent_at,
                reminder_sent_at=p.reminder_sent_at,
            )
        )

    return MajlisOut(
        id=majlis.id,
        title=majlis.title,
        description=majlis.description,
        location=majlis.location,
        starts_at=majlis.starts_at,
        duration_minutes=majlis.duration_minutes,
        status=majlis.status,
        skip_reminder=majlis.skip_reminder,
        creator_id=majlis.creator_id,
        creator_name=_creator_name(majlis),
        created_at=majlis.created_at,
        cancelled_at=majlis.cancelled_at,
        participants=participants,
        files=[MajlisFileOut.model_validate(f) for f in (majlis.files or [])],
        can_manage=can_manage_flag,
    )


__all__ = [
    "EVENT_CREATED",
    "EVENT_REMINDER",
    "TASHKENT",
    "WS_CANCELLED",
    "WS_CREATED",
    "WS_UPDATED",
    "assert_can_include",
    "can_manage",
    "day_bounds_utc",
    "finished_condition",
    "format_uz",
    "is_finished",
    "load_visible",
    "month_bounds_utc",
    "not_finished_condition",
    "notify_watchers",
    "now_utc",
    "rearm_reminder_if_needed",
    "send_creation_notices",
    "send_reminders",
    "should_skip_reminder",
    "tashkent_today",
    "to_detail",
    "to_list_item",
    "to_tashkent",
    "today_count",
    "visible_query",
]
