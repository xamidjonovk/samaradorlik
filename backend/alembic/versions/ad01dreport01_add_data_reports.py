"""add data_reports + data_report_versions

AI-analysed Excel reports shown on the dashboard. Each upload is a new
version so the daily refresh keeps history; charts live in JSONB with their
series already aggregated.

Revision ID: ad01dreport01
Revises: ac01source01
Create Date: 2026-07-31 17:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "ad01dreport01"
down_revision: Union[str, None] = "ac01source01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "data_reports",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=True),
        sa.Column("owner_id", sa.UUID(), nullable=False),
        sa.Column("department_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_data_reports_owner_id"), "data_reports", ["owner_id"])
    op.create_index(op.f("ix_data_reports_department_id"), "data_reports", ["department_id"])

    op.create_table(
        "data_report_versions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("report_id", sa.UUID(), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("minio_key", sa.String(length=512), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sheet_name", sa.String(length=255), nullable=True),
        sa.Column("columns", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("row_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("charts", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("insights", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("ai_error", sa.Text(), nullable=True),
        sa.Column("uploaded_by", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["report_id"], ["data_reports.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("report_id", "version_no", name="uq_data_report_versions_no"),
    )
    op.create_index(
        op.f("ix_data_report_versions_report_id"), "data_report_versions", ["report_id"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_data_report_versions_report_id"), table_name="data_report_versions")
    op.drop_table("data_report_versions")
    op.drop_index(op.f("ix_data_reports_department_id"), table_name="data_reports")
    op.drop_index(op.f("ix_data_reports_owner_id"), table_name="data_reports")
    op.drop_table("data_reports")
