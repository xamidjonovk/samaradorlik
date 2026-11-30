"""finalise dashboard occurrence deadlines

Revision ID: au02dashboarddue
Revises: au01dashdeadline
"""
from alembic import op
import sqlalchemy as sa
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from dateutil.relativedelta import relativedelta

revision = "au02dashboarddue"
down_revision = "au01dashdeadline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # au01 persisted phase/submission occurrence columns. The final scheduler
    # only needs the item deadline plus next_notify_at; remove the superseded
    # state while preserving the already-populated item deadline column.
    op.drop_index(
        "ix_dashboard_submissions_cycle_due_at",
        table_name="dashboard_submissions",
    )
    op.drop_column("dashboard_submissions", "cycle_due_at")
    op.drop_column("dashboard_items", "notify_phase")
    bind = op.get_bind()
    now = datetime.now(timezone.utc)
    tashkent = ZoneInfo("Asia/Tashkent")

    def next_due(period: str) -> datetime:
        local = now.astimezone(tashkent)
        due = local.replace(hour=20, minute=0, second=0, microsecond=0)
        if period == "daily":
            if due <= local:
                due += timedelta(days=1)
        elif period == "weekly":
            due += timedelta(days=(4 - due.weekday()) % 7)
            if due <= local:
                due += timedelta(days=7)
        elif period == "monthly":
            due = due.replace(day=10)
            if due <= local:
                due = (due + relativedelta(months=1)).replace(day=10)
        else:
            end_month = ((due.month - 1) // 3 + 1) * 3
            due = due.replace(month=end_month, day=1) + relativedelta(months=1) - timedelta(days=1)
            if due <= local:
                due = (due + relativedelta(months=3)).replace(day=1) + relativedelta(months=1) - timedelta(days=1)
        return due.astimezone(timezone.utc)

    rows = bind.execute(sa.text("SELECT id, period FROM dashboard_items")).mappings()
    for row in rows:
        due = next_due(str(row["period"]))
        bind.execute(
            sa.text(
                "UPDATE dashboard_items "
                "SET cycle_due_at = :due, next_notify_at = :notify "
                "WHERE id = :id"
            ),
            {
                "due": due,
                "notify": (
                    due - timedelta(hours=1)
                    if now < due - timedelta(hours=1)
                    else due + timedelta(hours=1)
                ),
                "id": row["id"],
            },
        )


def downgrade() -> None:
    op.add_column(
        "dashboard_items",
        sa.Column(
            "notify_phase",
            sa.String(length=16),
            nullable=False,
            server_default="pre",
        ),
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
