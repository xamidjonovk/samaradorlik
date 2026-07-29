"""task_assignees effort estimate/ack columns + AT_RISK_UNSTARTED flag

samaradorlik-hpj.1 (EW-1). Review wizard captures a per-executor effort
estimate plus priority/deadline acknowledgements at assignment; the
estimate_watchdog beat task reads them to raise AT_RISK_UNSTARTED.

  - task_assignees.effort_estimate  enum effortrange, null
  - task_assignees.reviewed_at      datetime, null
  - task_assignees.priority_ack     bool, default false
  - task_assignees.deadline_ack     bool, default false
  - taskflagtype   += at_risk_unstarted
  - notificationtype += task_review_requested, task_at_risk_unstarted,
                        task_estimate_exceeds_deadline

Chained off e9f0a1b2c3d4 — the single head at time of writing.

Revision ID: f1a2b3c4d5e6
Revises: e9f0a1b2c3d4
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f1a2b3c4d5e6"
down_revision: Union[str, None] = "e9f0a1b2c3d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Values mirror EffortRange in app.domains.tasks.models — the enum stores the
# human-facing labels ("<1h", "2-3 days") because values_callable on the ORM
# side emits .value, not .name.
effort_range = sa.Enum(
    "<1h",
    "1-4h",
    "1 day",
    "2-3 days",
    "4-7 days",
    ">1 week",
    name="effortrange",
)


def upgrade() -> None:
    bind = op.get_bind()
    effort_range.create(bind, checkfirst=True)

    op.add_column(
        "task_assignees",
        sa.Column(
            "effort_estimate",
            sa.Enum(
                "<1h",
                "1-4h",
                "1 day",
                "2-3 days",
                "4-7 days",
                ">1 week",
                name="effortrange",
                create_type=False,
            ),
            nullable=True,
        ),
    )
    op.add_column(
        "task_assignees",
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "task_assignees",
        sa.Column(
            "priority_ack", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.add_column(
        "task_assignees",
        sa.Column(
            "deadline_ack", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )

    # Watchdog scans "assignees with an estimate that have not started" every
    # tick; the partial index keeps that scan off a full table walk.
    op.create_index(
        "ix_task_assignees_unreviewed",
        "task_assignees",
        ["task_id"],
        unique=False,
        postgresql_where=sa.text("reviewed_at IS NULL"),
    )

    # taskflagtype uses values_callable on the ORM side, so it stores the
    # lower-case .value.
    op.execute(
        "ALTER TYPE taskflagtype ADD VALUE IF NOT EXISTS 'at_risk_unstarted'"
    )
    # notificationtype does NOT use values_callable — SQLAlchemy persists the
    # member NAME, so the labels must be upper-case. (The stray lower-case
    # 'response_irrelevant' label added by d8e9f0a1b2c3 is unreachable for the
    # same reason; RESPONSE_IRRELEVANT is added here so that path works too.)
    for value in (
        "RESPONSE_IRRELEVANT",
        "TASK_REVIEW_REQUESTED",
        "TASK_AT_RISK_UNSTARTED",
        "TASK_ESTIMATE_EXCEEDS_DEADLINE",
    ):
        op.execute(
            f"ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS '{value}'"
        )


def downgrade() -> None:
    op.drop_index("ix_task_assignees_unreviewed", table_name="task_assignees")
    op.drop_column("task_assignees", "deadline_ack")
    op.drop_column("task_assignees", "priority_ack")
    op.drop_column("task_assignees", "reviewed_at")
    op.drop_column("task_assignees", "effort_estimate")
    effort_range.drop(op.get_bind(), checkfirst=True)
    # taskflagtype / notificationtype values left in place — Postgres cannot
    # drop enum values.
