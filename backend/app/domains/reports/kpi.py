"""TZ §9 — per-employee KPI aggregation for HR export.

Metrics per user within window [from_dt, to_dt]:
  - completion_pct  : done / assigned (by TaskAssignee.assigned_at)
  - avg_delay_hours : mean (completed_at - deadline) over tasks finished late
  - blocker_freq    : blockers on their tasks / assigned   (0..∞ ratio)
  - score           : current User.score snapshot

YoY comparison runs the same aggregation on window shifted back by 1 year.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID

from sqlalchemy import select, func, and_, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.blockers.models import Blocker
from app.domains.tasks.models import Task, TaskAssignee, TaskStatus
from app.domains.users.models import User

# Seniority level 1 = RAHBAR. Leadership is excluded from employee ratings;
# mirrors _RATING_MIN_LEVEL in app.domains.users.api.
_RATING_MIN_LEVEL = 1


@dataclass
class KPIRow:
    user_id: UUID
    full_name: str
    email: str
    department_id: Optional[UUID]
    assigned: int
    done: int
    completion_pct: float
    avg_delay_hours: float
    blockers: int
    blocker_freq: float
    score: int

    def as_dict(self) -> dict:
        d = asdict(self)
        d["user_id"] = str(self.user_id)
        d["department_id"] = str(self.department_id) if self.department_id else None
        return d


@dataclass
class KPIReport:
    from_dt: datetime
    to_dt: datetime
    current: list[KPIRow]
    yoy: list[KPIRow]          # same window, -1 year

    def user_yoy(self, user_id: UUID) -> Optional[KPIRow]:
        for r in self.yoy:
            if r.user_id == user_id:
                return r
        return None


async def _aggregate_window(
    db: AsyncSession,
    from_dt: datetime,
    to_dt: datetime,
    department_id: Optional[UUID] = None,
) -> list[KPIRow]:
    # Base: per-user assignment counters
    assigned_col = func.count(TaskAssignee.id).label("assigned")
    done_col = func.sum(
        case((TaskAssignee.status == TaskStatus.COMPLETED, 1), else_=0)
    ).label("done")
    # delay in hours — only when completed_at > deadline
    delay_secs = func.extract("epoch", TaskAssignee.completed_at - Task.deadline)
    late_case = case(
        (
            and_(
                TaskAssignee.completed_at.is_not(None),
                Task.deadline.is_not(None),
                TaskAssignee.completed_at > Task.deadline,
            ),
            delay_secs / 3600.0,
        ),
        else_=None,
    )
    avg_delay_col = func.avg(late_case).label("avg_delay_hours")

    conditions = [
        TaskAssignee.assigned_at >= from_dt,
        TaskAssignee.assigned_at < to_dt,
        # Level 1 (RAHBAR) is leadership — never rated in employee KPI output.
        User.level > _RATING_MIN_LEVEL,
    ]
    if department_id is not None:
        conditions.append(User.department_id == department_id)

    q = (
        select(
            User.id.label("user_id"),
            User.full_name,
            User.email,
            User.department_id,
            User.score,
            assigned_col,
            done_col,
            avg_delay_col,
        )
        .select_from(User)
        .join(TaskAssignee, TaskAssignee.user_id == User.id)
        .join(Task, Task.id == TaskAssignee.task_id)
        .where(and_(*conditions))
        .group_by(User.id)
    )
    assign_rows = (await db.execute(q)).all()

    # Blocker counts per user on their assigned tasks in window (distinct blockers)
    blk_q = (
        select(User.id.label("user_id"), func.count(Blocker.id.distinct()).label("blockers"))
        .select_from(User)
        .join(TaskAssignee, TaskAssignee.user_id == User.id)
        .join(Blocker, Blocker.task_id == TaskAssignee.task_id)
        .where(
            and_(
                TaskAssignee.assigned_at >= from_dt,
                TaskAssignee.assigned_at < to_dt,
                Blocker.created_at >= from_dt,
                Blocker.created_at < to_dt,
                User.level > _RATING_MIN_LEVEL,
            )
        )
        .group_by(User.id)
    )
    blk_map = {row.user_id: int(row.blockers) for row in (await db.execute(blk_q)).all()}

    out: list[KPIRow] = []
    for r in assign_rows:
        assigned = int(r.assigned or 0)
        done = int(r.done or 0)
        blockers = blk_map.get(r.user_id, 0)
        comp_pct = (done / assigned * 100.0) if assigned else 0.0
        blk_freq = (blockers / assigned) if assigned else 0.0
        out.append(
            KPIRow(
                user_id=r.user_id,
                full_name=r.full_name,
                email=r.email,
                department_id=r.department_id,
                assigned=assigned,
                done=done,
                completion_pct=round(comp_pct, 2),
                avg_delay_hours=round(float(r.avg_delay_hours or 0.0), 2),
                blockers=blockers,
                blocker_freq=round(blk_freq, 3),
                score=int(r.score or 0),
            )
        )
    # Stable order: descending completion_pct, then score
    out.sort(key=lambda x: (-x.completion_pct, -x.score, x.full_name))
    return out


async def build_kpi_report(
    db: AsyncSession,
    from_dt: datetime,
    to_dt: datetime,
    department_id: Optional[UUID] = None,
) -> KPIReport:
    if to_dt <= from_dt:
        raise ValueError("`to` must be after `from`")
    current = await _aggregate_window(db, from_dt, to_dt, department_id)
    yoy_from = from_dt - timedelta(days=365)
    yoy_to = to_dt - timedelta(days=365)
    yoy = await _aggregate_window(db, yoy_from, yoy_to, department_id)
    return KPIReport(from_dt=from_dt, to_dt=to_dt, current=current, yoy=yoy)


def report_to_xlsx_bytes(report: KPIReport) -> bytes:
    """Render KPIReport as xlsx workbook (bytes)."""
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = Workbook()
    ws = wb.active
    ws.title = "KPI"

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="305496")
    center = Alignment(horizontal="center")

    meta = [
        ["From", report.from_dt.isoformat()],
        ["To", report.to_dt.isoformat()],
        ["YoY from", (report.from_dt - timedelta(days=365)).isoformat()],
        ["YoY to", (report.to_dt - timedelta(days=365)).isoformat()],
    ]
    for row in meta:
        ws.append(row)
    ws.append([])

    headers = [
        "User ID",
        "Full name",
        "Email",
        "Assigned",
        "Done",
        "Completion %",
        "Avg delay (h)",
        "Blockers",
        "Blocker freq",
        "Score",
        "YoY completion %",
        "YoY avg delay (h)",
        "YoY blocker freq",
        "Δ completion %",
        "Δ avg delay (h)",
    ]
    ws.append(headers)
    header_row = ws.max_row
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=header_row, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center

    for row in report.current:
        yoy = report.user_yoy(row.user_id)
        yoy_comp = yoy.completion_pct if yoy else 0.0
        yoy_delay = yoy.avg_delay_hours if yoy else 0.0
        yoy_freq = yoy.blocker_freq if yoy else 0.0
        ws.append(
            [
                str(row.user_id),
                row.full_name,
                row.email,
                row.assigned,
                row.done,
                row.completion_pct,
                row.avg_delay_hours,
                row.blockers,
                row.blocker_freq,
                row.score,
                yoy_comp,
                yoy_delay,
                yoy_freq,
                round(row.completion_pct - yoy_comp, 2),
                round(row.avg_delay_hours - yoy_delay, 2),
            ]
        )

    # column widths
    widths = [38, 28, 28, 10, 8, 14, 14, 10, 14, 8, 18, 18, 18, 16, 18]
    from openpyxl.utils import get_column_letter
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
