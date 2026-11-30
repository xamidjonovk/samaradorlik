"""persist dashboard-file recurrence deadlines

Revision ID: au01dashdeadline
Revises: at02dashsort
Create Date: 2026-08-12

This historical revision has already been applied in production.  Keep it in
the tree permanently so Alembic can resolve databases stamped at this id.
"""
import calendar
from datetime import datetime, timedelta, timezone
from typing import Sequence, Union
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from alembic import op

revision: str = "au01dashdeadline"
down_revision: Union[str, None] = "at02dashsort"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TASHKENT = ZoneInfo("Asia/Tashkent")


def _local_deadline(year: int, month: int, day: int) -> datetime:
    return datetime(year, month, day, 20, tzinfo=TASHKENT).astimezone(timezone.utc)


def _next_deadline(period: str, moment: datetime) -> datetime:
    local = moment.astimezone(TASHKENT)
    if period == "daily":
        candidate = _local_deadline(local.year, local.month, local.day)
        if candidate <= moment:
            tomorrow = local.date() + timedelta(days=1)
            candidate = _local_deadline(tomorrow.year, tomorrow.month, tomorrow.day)
        return candidate

    if period == "weekly":
        friday = local.date() + timedelta(days=(4 - local.weekday()) % 7)
        candidate = _local_deadline(friday.year, friday.month, friday.day)
        if candidate <= moment:
            friday += timedelta(days=7)
            candidate = _local_deadline(friday.year, friday.month, friday.day)
        return candidate

    if period == "monthly":
        candidate = _local_deadline(local.year, local.month, 10)
        if candidate <= moment:
            year = local.year + int(local.month == 12)
            month = 1 if local.month == 12 else local.month + 1
            candidate = _local_deadline(year, month, 10)
        return candidate

    end_month = 3 * ((local.month - 1) // 3) + 3
    end_day = calendar.monthrange(local.year, end_month)[1]
    candidate = _local_deadline(local.year, end_month, end_day)
    if candidate <= moment:
        end_month += 3
        year = local.year
        if end_month > 12:
            end_month -= 12
            year += 1
        end_day = calendar.monthrange(year, end_month)[1]
        candidate = _local_deadline(year, end_month, end_day)
    return candidate


def upgrade() -> None:
    op.add_column(
        "dashboard_items",
        sa.Column("cycle_due_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "dashboard_items",
        sa.Column(
            "notify_phase", sa.String(length=16), nullable=False, server_default="pre"
        ),
    )
    op.create_index(
        "ix_dashboard_items_cycle_due_at", "dashboard_items", ["cycle_due_at"]
    )
    op.add_column(
        "dashboard_submissions",
        sa.Column("cycle_due_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_dashboard_submissions_cycle_due_at",
        "dashboard_submissions",
        ["cycle_due_at"],
    )

    moment = datetime.now(timezone.utc)
    bind = op.get_bind()
    for period in ("daily", "weekly", "monthly", "quarterly"):
        due = _next_deadline(period, moment)
        phase = "pre" if moment < due - timedelta(hours=1) else "post"
        next_notify = due - timedelta(hours=1) if phase == "pre" else due + timedelta(hours=1)
        bind.execute(
            sa.text(
                """
                UPDATE dashboard_items
                SET cycle_due_at = :due,
                    notify_phase = :phase,
                    next_notify_at = :next_notify
                WHERE period = CAST(:period AS dashboardperiod)
                """
            ),
            {
                "due": due,
                "phase": phase,
                "next_notify": next_notify,
                "period": period,
            },
        )


def downgrade() -> None:
    op.drop_index(
        "ix_dashboard_submissions_cycle_due_at", table_name="dashboard_submissions"
    )
    op.drop_column("dashboard_submissions", "cycle_due_at")
    op.drop_index("ix_dashboard_items_cycle_due_at", table_name="dashboard_items")
    op.drop_column("dashboard_items", "notify_phase")
    op.drop_column("dashboard_items", "cycle_due_at")
