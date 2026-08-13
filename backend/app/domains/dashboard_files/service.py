"""Dashboard files — business rules.

Two rules carry the feature:

* **Cycle window.** An item is "done for now" when an approved submission
  exists inside the current period window. `cycle_start` computes that window's
  opening instant, so the nag loop and the UI agree on what "this month" means
  without storing a cycle id on every row.
* **Ownership.** Only the item's assignee may submit, and only the submission's
  author may edit or approve it. Admins manage the catalogue, not the answers.
"""
from __future__ import annotations

import uuid
import calendar
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from dateutil.relativedelta import relativedelta
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.dashboard_files.models import (
    DashboardItem,
    DashboardItemCategory,
    DashboardPeriod,
    DashboardSubmission,
    SubmissionStatus,
)
from app.domains.departments.models import Department
from app.domains.users.models import User
from app.shared.core.rbac import Role


class DashboardFilesError(Exception):
    """Rule violation — carries the Uzbek message shown to the caller."""


async def visible_assignee_ids(db: AsyncSession, viewer: User) -> set[uuid.UUID] | None:
    """Viewerning dashboard doirasi: o'zi + bo'limining barcha quyi bo'limlari.

    Bir bo'limdagi hamkasblar bir-birining dashboardini ko'rmaydi: A1 A2 ni
    ko'rmaydi. Ammo A bo'limidan pastdagi AA bo'limi xodimlari ko'rinadi.
    """
    if viewer.role is Role.SUPER_ADMIN:
        return None
    visible = {viewer.id}
    if viewer.department_id is None:
        dept_ids = []
    else:
        # L2 rahbar shu bo'limdagi L3/L4... xodimlarni ham ko'radi. Teng
        # darajadagi A1/A2 xodimlar esa bir-biriga ochilmaydi.
        same_department_lower = (
            await db.execute(
                select(User.id).where(
                    User.department_id == viewer.department_id,
                    User.level > viewer.level,
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                )
            )
        ).scalars().all()
        visible.update(same_department_lower)
        anchor = (
            select(Department.id.label("id"))
            .where(Department.parent_id == viewer.department_id)
            .cte("dashboard_dept_tree", recursive=True)
        )
        child = Department.__table__.alias("child")
        tree = anchor.union(select(child.c.id).where(child.c.parent_id == anchor.c.id))
        dept_ids = (await db.execute(select(tree.c.id))).scalars().all()
    if dept_ids:
        department_users = (
            await db.execute(
                select(User.id).where(
                    User.department_id.in_(dept_ids),
                    User.level > viewer.level,
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                )
            )
        ).scalars().all()
        visible.update(department_users)

    # Bo'limi bir xil bo'lsa ham, bevosita rahbar ostiga biriktirilgan xodim
    # uning haqiqiy bo'ysunuvchisi hisoblanadi. Oddiy A1/A2 hamkasblari esa
    # manager_id bilan bog'lanmagan bo'lsa bu CTEga tushmaydi.
    reports = (
        select(User.id.label("id"))
        .where(User.manager_id == viewer.id)
        .cte("dashboard_user_tree", recursive=True)
    )
    subordinate = User.__table__.alias("subordinate")
    reports = reports.union(select(subordinate.c.id).where(subordinate.c.manager_id == reports.c.id))
    report_ids = (await db.execute(
        select(User.id).where(User.id.in_(select(reports.c.id)), User.is_active.is_(True), User.deleted_at.is_(None))
    )).scalars().all()
    visible.update(report_ids)
    return visible


# ── period maths ────────────────────────────────────────────────────────────


def cycle_start(period: DashboardPeriod, now: datetime | None = None) -> datetime:
    """Opening instant of the period the given moment falls in (UTC).

    Deliberately calendar-aligned rather than "now minus N days": a monthly
    item asked for on the 30th must not stay satisfied into the next month.
    """
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period is DashboardPeriod.DAILY:
        return midnight
    if period is DashboardPeriod.WEEKLY:
        return midnight - timedelta(days=midnight.weekday())
    if period is DashboardPeriod.MONTHLY:
        return midnight.replace(day=1)
    # Quarterly — 1 Jan / 1 Apr / 1 Jul / 1 Oct.
    first_month = 3 * ((midnight.month - 1) // 3) + 1
    return midnight.replace(month=first_month, day=1)


def next_cycle_start(period: DashboardPeriod, now: datetime | None = None) -> datetime:
    """Opening instant of the *following* period."""
    start = cycle_start(period, now)
    if period is DashboardPeriod.DAILY:
        return start + timedelta(days=1)
    if period is DashboardPeriod.WEEKLY:
        return start + timedelta(days=7)
    if period is DashboardPeriod.MONTHLY:
        return start + relativedelta(months=1)
    return start + relativedelta(months=3)


#: How long before the cycle closes the assignee is warned. One reminder, not a
#: drip: the employee is told at assignment time and again right before the
#: deadline, which is what the spec asks for.
PRE_DEADLINE_LEAD = timedelta(hours=2)
TASHKENT = ZoneInfo("Asia/Tashkent")

DEFAULT_DEADLINE_SCHEDULE = {
    "use_default": True,
    "time": "20:00",
    "weekday": 4,
    "month_day": 10,
    "quarterly_dates": ["03-31", "06-30", "09-30", "12-31"],
}


def normalized_deadline_schedule(schedule: dict | None = None) -> dict:
    """Return a complete schedule; legacy/explicit-default rows stay stable."""
    if not schedule or schedule.get("use_default", True):
        return dict(DEFAULT_DEADLINE_SCHEDULE)
    result = dict(DEFAULT_DEADLINE_SCHEDULE)
    result.update(schedule)
    result["use_default"] = False
    return result


def _schedule_time(schedule: dict) -> tuple[int, int]:
    hour, minute = str(schedule["time"]).split(":", 1)
    return int(hour), int(minute)


def _local_due(year: int, month: int, day: int, schedule: dict) -> datetime:
    hour, minute = _schedule_time(schedule)
    safe_day = min(day, calendar.monthrange(year, month)[1])
    return datetime(year, month, safe_day, hour, minute, tzinfo=TASHKENT)


def _quarter_due(cycle_year: int, index: int, value: str, schedule: dict) -> datetime:
    """Date for one reporting quarter; Q4 January belongs to next year."""
    month, day = (int(part) for part in value.split("-", 1))
    year = cycle_year + 1 if index == 3 and month == 1 else cycle_year
    return _local_due(year, month, day, schedule)


def next_due_at(
    period: DashboardPeriod,
    now: datetime | None = None,
    schedule: dict | None = None,
) -> datetime:
    """Next configured Asia/Tashkent deadline, returned as UTC."""
    local = (now or datetime.now(timezone.utc)).astimezone(TASHKENT)
    config = normalized_deadline_schedule(schedule)
    hour, minute = _schedule_time(config)
    candidate = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if period is DashboardPeriod.DAILY:
        if candidate <= local:
            candidate += timedelta(days=1)
    elif period is DashboardPeriod.WEEKLY:
        candidate += timedelta(days=(int(config["weekday"]) - candidate.weekday()) % 7)
        if candidate <= local:
            candidate += timedelta(days=7)
    elif period is DashboardPeriod.MONTHLY:
        candidate = _local_due(local.year, local.month, int(config["month_day"]), config)
        if candidate <= local:
            following = local + relativedelta(months=1)
            candidate = _local_due(
                following.year, following.month, int(config["month_day"]), config
            )
    else:
        candidates: list[datetime] = []
        for year in (local.year - 1, local.year, local.year + 1):
            for index, value in enumerate(config["quarterly_dates"]):
                candidates.append(_quarter_due(year, index, value, config))
        candidate = min(value for value in candidates if value > local)
    return candidate.astimezone(timezone.utc)


def previous_due_at(
    period: DashboardPeriod,
    due_at: datetime,
    schedule: dict | None = None,
) -> datetime:
    """Deadline immediately preceding ``due_at`` for the same cadence."""
    local = due_at.astimezone(TASHKENT)
    config = normalized_deadline_schedule(schedule)
    if period is DashboardPeriod.DAILY:
        previous = local - timedelta(days=1)
    elif period is DashboardPeriod.WEEKLY:
        previous = local - timedelta(days=7)
    elif period is DashboardPeriod.MONTHLY:
        prior = local - relativedelta(months=1)
        previous = _local_due(
            prior.year, prior.month, int(config["month_day"]), config
        )
    else:
        candidates: list[datetime] = []
        for year in (local.year - 2, local.year - 1, local.year):
            for index, value in enumerate(config["quarterly_dates"]):
                candidates.append(_quarter_due(year, index, value, config))
        previous = max(value for value in candidates if value < local)
    return previous.astimezone(timezone.utc)


def occurrence_schedule(
    period: DashboardPeriod,
    now: datetime | None = None,
    schedule: dict | None = None,
) -> tuple[datetime, datetime, datetime]:
    """Deadline and its Telegram-only 19:00/21:00 reminder windows."""
    due = next_due_at(period, now, schedule)
    return due, due - timedelta(hours=1), due + timedelta(hours=1)


def first_notify_at(due_at: datetime, now: datetime | None = None) -> datetime:
    """Schedule 19:00 when still upcoming, otherwise the 21:00 follow-up."""
    current = now or datetime.now(timezone.utc)
    pre = due_at - timedelta(hours=1)
    return pre if current < pre else due_at + timedelta(hours=1)


def pre_deadline_notify_at(
    period: DashboardPeriod, now: datetime | None = None
) -> datetime:
    """The moment 2h before the current cycle closes.

    If that instant has already passed (item created in the last two hours of a
    cycle, or the cycle was just answered), the warning rolls to the same point
    in the following cycle — never into the past, where the beat task would
    fire it immediately.
    """
    now = now or datetime.now(timezone.utc)
    warn = next_cycle_start(period, now) - PRE_DEADLINE_LEAD
    if warn > now:
        return warn
    following = next_cycle_start(period, now)
    return next_cycle_start(period, following) - PRE_DEADLINE_LEAD


# ── categories ──────────────────────────────────────────────────────────────


async def list_categories(db: AsyncSession) -> list[DashboardItemCategory]:
    result = await db.execute(
        select(DashboardItemCategory).order_by(DashboardItemCategory.name)
    )
    return list(result.scalars().all())


async def category_name_taken(
    db: AsyncSession, name: str, *, exclude_id: uuid.UUID | None = None
) -> bool:
    conditions = [func.lower(DashboardItemCategory.name) == name.lower()]
    if exclude_id is not None:
        conditions.append(DashboardItemCategory.id != exclude_id)
    found = await db.scalar(select(DashboardItemCategory.id).where(*conditions).limit(1))
    return found is not None


async def create_category(
    db: AsyncSession, name: str, created_by: uuid.UUID
) -> DashboardItemCategory:
    if await category_name_taken(db, name):
        raise DashboardFilesError("Bu nomdagi kategoriya allaqachon mavjud")
    category = DashboardItemCategory(name=name, created_by=created_by)
    db.add(category)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise DashboardFilesError("Bu nomdagi kategoriya allaqachon mavjud") from None
    await db.refresh(category)
    return category


async def get_category(
    db: AsyncSession, category_id: uuid.UUID
) -> DashboardItemCategory | None:
    result = await db.execute(
        select(DashboardItemCategory).where(DashboardItemCategory.id == category_id)
    )
    return result.scalar_one_or_none()


# ── items ───────────────────────────────────────────────────────────────────


def _item_query():
    return select(DashboardItem).options(selectinload(DashboardItem.submissions))


async def get_item(
    db: AsyncSession, item_id: uuid.UUID, *, for_update: bool = False
) -> DashboardItem | None:
    query = _item_query().where(DashboardItem.id == item_id)
    if for_update:
        # DashboardItem.category nullable va `lazy="joined"`: PostgreSQL
        # oddiy `FOR UPDATE`ni LEFT OUTER JOINning nullable tomoniga ham
        # qo'llab, "cannot be applied to the nullable side" bilan yiqiladi.
        # Occurrence/submission race uchun faqat item qatorini lock qilish
        # yetarli; category/assignee joinlarini lock qilish shart emas.
        query = query.with_for_update(of=DashboardItem)
    result = await db.execute(
        query.execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


async def list_items(
    db: AsyncSession,
    *,
    assignee_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    is_active: bool | None = None,
) -> list[DashboardItem]:
    query = _item_query()
    if assignee_id is not None:
        query = query.where(DashboardItem.assignee_id == assignee_id)
    if category_id is not None:
        query = query.where(DashboardItem.category_id == category_id)
    if is_active is not None:
        query = query.where(DashboardItem.is_active.is_(is_active))
    result = await db.execute(query.order_by(DashboardItem.created_at.desc()))
    return list(result.scalars().unique().all())


def current_submission(item: DashboardItem) -> DashboardSubmission | None:
    """Newest submission inside the current cycle. The relationship is ordered
    created_at DESC, so the first hit is the newest."""
    due = getattr(item, "cycle_due_at", None) or next_due_at(
        item.period, schedule=getattr(item, "deadline_schedule", None)
    )
    start = previous_due_at(
        item.period, due, getattr(item, "deadline_schedule", None)
    )
    for submission in item.submissions:
        created = submission.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if created >= start:
            return submission
    return None


def is_satisfied(item: DashboardItem) -> bool:
    """True when the current cycle already has an approved answer."""
    current = current_submission(item)
    return current is not None and current.status is SubmissionStatus.APPROVED


def has_upload_for_occurrence(item: DashboardItem, due_at: datetime) -> bool:
    """Whether a new Excel submission belongs to the concrete deadline.

    Reminders stop as soon as the file is uploaded; approval is deliberately
    not required.  The half-open window also lets migrated rows work without
    adding a cycle id to historical submissions.
    """
    start = previous_due_at(
        item.period, due_at, getattr(item, "deadline_schedule", None)
    )
    end = due_at + timedelta(hours=1)
    for submission in item.submissions:
        created = submission.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if start < created <= end:
            return True
    return False


def occurrence_start(item: DashboardItem, now: datetime | None = None) -> datetime:
    """Opening deadline boundary for the item's current configured occurrence."""
    due = getattr(item, "cycle_due_at", None) or next_due_at(
        item.period, now, getattr(item, "deadline_schedule", None)
    )
    return previous_due_at(
        item.period, due, getattr(item, "deadline_schedule", None)
    )


async def pending_items_for(
    db: AsyncSession, assignee_id: uuid.UUID
) -> list[DashboardItem]:
    """Active items this user still owes an approved answer for this cycle.

    The nag task and the bot's task list both mean "what is still open for
    me", so both read it from here rather than re-deriving the cycle rule.
    """
    items = await list_items(db, assignee_id=assignee_id, is_active=True)
    return [item for item in items if not is_satisfied(item)]


# ── submissions ─────────────────────────────────────────────────────────────


async def get_submission(
    db: AsyncSession, submission_id: uuid.UUID
) -> DashboardSubmission | None:
    result = await db.execute(
        select(DashboardSubmission).where(DashboardSubmission.id == submission_id)
    )
    return result.scalar_one_or_none()


def _latest_approved_ids():
    """Har topshiriqning ENG SO'NGGI tasdiqlangan yuklamasi (id lar).

    Dashboardda bitta topshiriq — bitta hisobot. Kunlik topshiriq har kuni
    yangi yuklama beradi, lekin ular alohida kartochka bo'lib qatorlashmasligi
    kerak: eskisi yangisi bilan almashadi. Eski yuklamalar bazada qoladi
    (fayl va tarix yo'qolmaydi), shunchaki ro'yxatga chiqmaydi.
    """
    return (
        select(DashboardSubmission.id)
        .distinct(DashboardSubmission.item_id)
        .where(DashboardSubmission.status == SubmissionStatus.APPROVED)
        .order_by(
            DashboardSubmission.item_id,
            DashboardSubmission.approved_at.desc(),
            DashboardSubmission.created_at.desc(),
        )
    )


async def ticket_category_counts(
    db: AsyncSession, *, assignee_ids: set[uuid.UUID] | None = None
) -> list[tuple[uuid.UUID | None, str, int]]:
    """(category_id, name, hisobot soni), ko'pi birinchi.

    Sanaladigan narsa — tasdiqlangan yuklama emas, TOPSHIRIQ: bitta topshiriq
    necha marta to'ldirilgan bo'lsa ham tilecha bitta hisobot beradi.

    Categories with no approved summary are left out — an empty tile on the
    dashboard is a dead end. The uncategorised bucket is included under a
    null id whenever it holds anything.
    """
    count = func.count(func.distinct(DashboardItem.id))
    query = (
        select(DashboardItem.category_id, DashboardItemCategory.name, count)
        .select_from(DashboardSubmission)
        .join(DashboardItem, DashboardSubmission.item_id == DashboardItem.id)
        .outerjoin(
            DashboardItemCategory,
            DashboardItem.category_id == DashboardItemCategory.id,
        )
        .where(DashboardSubmission.status == SubmissionStatus.APPROVED)
        .group_by(DashboardItem.category_id, DashboardItemCategory.name)
        .order_by(count.desc())
    )
    if assignee_ids is not None:
        query = query.where(DashboardItem.assignee_id.in_(assignee_ids))
    rows = await db.execute(query)
    return [
        (category_id, name or "Kategoriyasiz", value)
        for category_id, name, value in rows.all()
    ]


async def approved_tickets(
    db: AsyncSession,
    *,
    category_id: uuid.UUID | None = None,
    uncategorized: bool = True,
    limit: int = 50,
    assignee_ids: set[uuid.UUID] | None = None,
) -> list[tuple[DashboardSubmission, DashboardItem]]:
    """Approved summaries, newest first, joined to their item.

    Har topshiriqdan FAQAT bittasi — eng so'nggi tasdiqlangani. Aks holda
    kunlik topshiriq har kuni yangi kartochka qo'shib, dashboard bir xil
    hisobotning nusxalari bilan to'lib ketardi.

    `uncategorized=True` (the dashboard default) narrows to items with no
    category; passing a `category_id` overrides it.
    """
    query = (
        select(DashboardSubmission, DashboardItem)
        .join(DashboardItem, DashboardSubmission.item_id == DashboardItem.id)
        .where(DashboardSubmission.id.in_(_latest_approved_ids()))
    )
    if category_id is not None:
        query = query.where(DashboardItem.category_id == category_id)
    elif uncategorized:
        query = query.where(DashboardItem.category_id.is_(None))
    if assignee_ids is not None:
        query = query.where(DashboardItem.assignee_id.in_(assignee_ids))

    query = query.order_by(
        DashboardItem.sort_order.asc(),
        DashboardSubmission.approved_at.desc(),
    ).limit(limit)
    result = await db.execute(query)
    return [(row[0], row[1]) for row in result.all()]


async def reorder_tickets(
    db: AsyncSession,
    *,
    item_ids: list[uuid.UUID],
    category_id: uuid.UUID | None,
    uncategorized: bool,
) -> None:
    """Faqat shu kategoriya dashboardlari uchun saqlanadigan tartib."""
    rows = (await db.execute(select(DashboardItem).where(DashboardItem.id.in_(item_ids)))).scalars().all()
    if len(rows) != len(item_ids):
        raise DashboardFilesError("Dashboard topilmadi")
    for item in rows:
        if (category_id is not None and item.category_id != category_id) or (
            category_id is None and uncategorized and item.category_id is not None
        ):
            raise DashboardFilesError("Dashboard boshqa kategoriyaga tegishli")
    by_id = {item.id: item for item in rows}
    for order, item_id in enumerate(item_ids):
        by_id[item_id].sort_order = order
    await db.commit()
