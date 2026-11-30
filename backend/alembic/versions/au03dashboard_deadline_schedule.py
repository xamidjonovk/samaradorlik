"""add configurable dashboard deadline schedule

Revision ID: au03dashschedule
Revises: au02dashboarddue
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "au03dashschedule"
down_revision = "au02dashboarddue"
branch_labels = None
depends_on = None


DEFAULT_SCHEDULE = {
    "use_default": True,
    "time": "20:00",
    "weekday": 4,
    "month_day": 10,
    "quarterly_dates": ["03-31", "06-30", "09-30", "12-31"],
}


def upgrade() -> None:
    op.add_column(
        "dashboard_items",
        sa.Column("deadline_schedule", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    dashboard_items = sa.table(
        "dashboard_items", sa.column("deadline_schedule", postgresql.JSONB())
    )
    op.execute(
        dashboard_items.update()
        .where(dashboard_items.c.deadline_schedule.is_(None))
        .values(deadline_schedule=DEFAULT_SCHEDULE)
    )


def downgrade() -> None:
    op.drop_column("dashboard_items", "deadline_schedule")
