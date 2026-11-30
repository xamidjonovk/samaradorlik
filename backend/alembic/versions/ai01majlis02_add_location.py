"""majlis: add nullable `location` column

Majlis joyi — xona nomi, manzil yoki onlayn havola (Zoom va h.k.). Bitta erkin
matn maydoni, majburiy emas: hokimlikda majlis goh zalda, goh onlayn, ba'zan
ikkalasi ham bo'ladi ("Katta zal + Zoom"), shuning uchun alohida "xona" va
"havola" maydonlari bu holatni ifodalay olmasdi.

Nullable va server_default'siz — mavjud qatorlar NULL bo'lib qoladi, hech
qanday ma'lumot ko'chirish talab qilinmaydi.

Revision ID: ai01majlis02
Revises: ah01majlis01
Create Date: 2026-08-03
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "ai01majlis02"
down_revision = "ah01majlis01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("majlis", sa.Column("location", sa.String(500), nullable=True))


def downgrade() -> None:
    op.drop_column("majlis", "location")
