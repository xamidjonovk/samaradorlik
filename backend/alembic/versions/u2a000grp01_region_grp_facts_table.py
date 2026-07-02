"""region_grp_facts jadvali — Ялпи ҳудудий маҳсулот (ЯҲМ) факт-блоклари.

Toshkent_region.pdf («ЯҲМ. Амалий қўлланма») dan olingan Toshkent viloyati
GRP ma'lumotlari uchun bitta JSONB-payload store. Har bir bo'lim (headline,
composition, contribution, investment, cpi, employment, agri_efficiency,
efficiency_scores, shadow, growth_targets) alohida `section` qatori.

Revision ID: u2a000grp01
Revises: x3a000review03
Create Date: 2026-07-02
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "u2a000grp01"
down_revision = "x3a000review03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "region_grp_facts",
        sa.Column("section", sa.String(length=64), primary_key=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("region_grp_facts")
