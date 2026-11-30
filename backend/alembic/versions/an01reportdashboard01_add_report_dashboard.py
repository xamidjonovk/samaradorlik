"""add report dashboard columns to dashboard files

«Hisobotlar» bo'limida xulosa matnining o'rniga asosiy blokda raqamli
dashboard turadi. Uning ikki qismi bor va ikkalasi ham JSONB:

  dashboard_items.dashboard_spec       — admin tasdiqlagan TA'RIF: qaysi
      ustundan qanday blok chiqadi. Topshiriq yaratishda shablon fayl bo'yicha
      AI taklif qiladi, admin tahrirlab saqlaydi. Bo'sh bo'lsa har yuklamada
      AI o'sha faylning o'zidan tuzadi.
  dashboard_submissions.dashboard      — HISOBLANGAN raqamlar: yuklangan
      faylga spec qo'llangandagi natija. Har yangi fayl bilan qayta hisoblanadi.
  dashboard_submissions.dashboard_spec — o'sha yuklamada aslida ishlatilgan
      spec (item'niki yoki AI tuzgani), shunda keyin qayta hisoblash mumkin.

Uchalasi ham nullable: mavjud yuklamalarda dashboard yo'q va bu normal holat —
ular eski matnli xulosasi bilan ko'rinaveradi.

Revision ID: an01reportdashboard01
Revises: am01pwchanged01
Create Date: 2026-08-04 19:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "an01reportdashboard01"
down_revision: Union[str, None] = "am01pwchanged01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "dashboard_items",
        sa.Column("dashboard_spec", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "dashboard_submissions",
        sa.Column("dashboard", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "dashboard_submissions",
        sa.Column("dashboard_spec", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("dashboard_submissions", "dashboard_spec")
    op.drop_column("dashboard_submissions", "dashboard")
    op.drop_column("dashboard_items", "dashboard_spec")
