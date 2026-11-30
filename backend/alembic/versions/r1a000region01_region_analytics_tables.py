"""region_analytics jadvallari — Toshkent viloyati hududiy analitika.

region_analyzer SQLite sxemasi yadro Postgres bazasiga region_* prefiksi bilan.

Revision ID: r1a000region01
Revises: k5l6m7n8o9p0
Create Date: 2026-06-25
"""
import sqlalchemy as sa
from alembic import op

revision = "r1a000region01"
down_revision = "k5l6m7n8o9p0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "region_territories",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("code", sa.Integer(), nullable=True),
        sa.Column("name_cyr", sa.String(length=255), nullable=False),
        sa.Column("name_lat", sa.String(length=255), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("source_file", sa.Text(), nullable=True),
        sa.UniqueConstraint("code", name="uq_region_territory_code"),
        sa.CheckConstraint("kind IN ('city','district')", name="ck_region_territory_kind"),
    )
    op.create_table(
        "region_indicators",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("name_cyr", sa.String(length=512), nullable=False),
        sa.Column("name_lat", sa.String(length=512), nullable=False),
        sa.Column("unit", sa.String(length=64), nullable=True),
        sa.Column("block_num", sa.Integer(), nullable=True),
        sa.Column("block_name", sa.String(length=255), nullable=True),
        sa.Column("section_code", sa.String(length=64), nullable=True),
        sa.Column("section_name", sa.String(length=255), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=True),
        sa.Column("parent_hint", sa.Text(), nullable=True),
        sa.UniqueConstraint("name_cyr", name="uq_region_indicator_name_cyr"),
    )
    op.create_table(
        "region_ind_values",
        sa.Column("territory_id", sa.Integer(), nullable=False),
        sa.Column("indicator_id", sa.Integer(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("value_src", sa.Float(), nullable=True),
        sa.Column("scale", sa.Float(), nullable=True),
        sa.Column("raw", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["territory_id"], ["region_territories.id"]),
        sa.ForeignKeyConstraint(["indicator_id"], ["region_indicators.id"]),
        sa.PrimaryKeyConstraint("territory_id", "indicator_id", "year"),
    )
    op.create_index("ix_region_ind_values_indicator_year", "region_ind_values",
                    ["indicator_id", "year"])
    op.create_table(
        "region_anomaly_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("territory_id", sa.Integer(), nullable=False),
        sa.Column("indicator_id", sa.Integer(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("factor", sa.Float(), nullable=True),
        sa.Column("before_value", sa.Float(), nullable=True),
        sa.Column("after_value", sa.Float(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("region_anomaly_log")
    op.drop_index("ix_region_ind_values_indicator_year", table_name="region_ind_values")
    op.drop_table("region_ind_values")
    op.drop_table("region_indicators")
    op.drop_table("region_territories")
