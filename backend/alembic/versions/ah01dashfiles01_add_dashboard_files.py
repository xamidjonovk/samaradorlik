"""add dashboard_item_categories + dashboard_items + dashboard_submissions

"Dashboardga fayllar": an admin registers a recurring data request aimed at one
employee (optional category, optional template Excel, a prompt and a period).
The employee answers with a filled sheet; the LLM writes a summary the employee
edits and approves, and approved summaries surface as dashboard tickets.

Revision ID: ah01dashfiles01
Revises: ag01merge_after_pull
Create Date: 2026-08-03 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "ah01dashfiles01"
down_revision: Union[str, None] = "ag01merge_after_pull"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Postgres has no "CREATE TYPE IF NOT EXISTS" — DO block + duplicate_object
    # catch is the standard idempotent idiom (same as y1a000recur01).
    op.execute(
        "DO $$ BEGIN "
        "CREATE TYPE dashboardperiod AS ENUM ('daily', 'weekly', 'monthly', 'quarterly'); "
        "EXCEPTION WHEN duplicate_object THEN null; "
        "END $$;"
    )
    op.execute(
        "DO $$ BEGIN "
        "CREATE TYPE dashboardsubmissionstatus AS ENUM ('analysed', 'approved'); "
        "EXCEPTION WHEN duplicate_object THEN null; "
        "END $$;"
    )

    op.create_table(
        "dashboard_item_categories",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_dashboard_item_categories_name"),
    )
    # Case-insensitive uniqueness — the plain constraint above is exact-case
    # only, so "Savdo" and "savdo" would otherwise both be storable.
    op.execute(
        "CREATE UNIQUE INDEX uq_dashboard_item_categories_lower_name "
        "ON dashboard_item_categories (lower(name))"
    )

    op.create_table(
        "dashboard_items",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("category_id", sa.UUID(), nullable=True),
        sa.Column("assignee_id", sa.UUID(), nullable=False),
        sa.Column(
            "period",
            postgresql.ENUM(
                "daily", "weekly", "monthly", "quarterly",
                name="dashboardperiod",
                create_type=False,  # already created above
            ),
            nullable=False,
        ),
        sa.Column("prompt_text", sa.Text(), nullable=False),
        sa.Column("template_minio_key", sa.String(length=512), nullable=True),
        sa.Column("template_filename", sa.String(length=255), nullable=True),
        sa.Column("template_size_bytes", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("next_notify_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["category_id"], ["dashboard_item_categories.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["assignee_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_dashboard_items_category_id"), "dashboard_items", ["category_id"])
    op.create_index(op.f("ix_dashboard_items_assignee_id"), "dashboard_items", ["assignee_id"])
    op.create_index(op.f("ix_dashboard_items_is_active"), "dashboard_items", ["is_active"])
    op.create_index(op.f("ix_dashboard_items_next_notify_at"), "dashboard_items", ["next_notify_at"])

    op.create_table(
        "dashboard_submissions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("item_id", sa.UUID(), nullable=False),
        sa.Column("author_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("minio_key", sa.String(length=512), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("user_prompt", sa.Text(), nullable=True),
        sa.Column("parsed", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("summary_text", sa.Text(), nullable=True),
        sa.Column("ai_error", sa.Text(), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(
                "analysed", "approved",
                name="dashboardsubmissionstatus",
                create_type=False,
            ),
            nullable=False,
            server_default="analysed",
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["item_id"], ["dashboard_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_dashboard_submissions_item_id"), "dashboard_submissions", ["item_id"])
    op.create_index(op.f("ix_dashboard_submissions_author_id"), "dashboard_submissions", ["author_id"])
    op.create_index(op.f("ix_dashboard_submissions_status"), "dashboard_submissions", ["status"])

    # The nag notification. `notificationtype` stores enum *names* (SAEnum with
    # no values_callable), hence the uppercase literal.
    op.execute("ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'DASHBOARD_ITEM_DUE'")


def downgrade() -> None:
    op.drop_index(op.f("ix_dashboard_submissions_status"), table_name="dashboard_submissions")
    op.drop_index(op.f("ix_dashboard_submissions_author_id"), table_name="dashboard_submissions")
    op.drop_index(op.f("ix_dashboard_submissions_item_id"), table_name="dashboard_submissions")
    op.drop_table("dashboard_submissions")

    op.drop_index(op.f("ix_dashboard_items_next_notify_at"), table_name="dashboard_items")
    op.drop_index(op.f("ix_dashboard_items_is_active"), table_name="dashboard_items")
    op.drop_index(op.f("ix_dashboard_items_assignee_id"), table_name="dashboard_items")
    op.drop_index(op.f("ix_dashboard_items_category_id"), table_name="dashboard_items")
    op.drop_table("dashboard_items")

    op.execute("DROP INDEX IF EXISTS uq_dashboard_item_categories_lower_name")
    op.drop_table("dashboard_item_categories")

    op.execute("DROP TYPE IF EXISTS dashboardsubmissionstatus")
    op.execute("DROP TYPE IF EXISTS dashboardperiod")
