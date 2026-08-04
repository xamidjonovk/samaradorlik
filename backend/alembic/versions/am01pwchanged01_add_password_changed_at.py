"""add users.password_changed_at

Xodim hisoblari hammaga bir xil dastlabki parol bilan yaratiladi
(`users/api.create_user` — u yerda `must_change_password` yoqilmaydi, chunki
bu admin qilgan «reset» emas). Natijada tizimda dastlabki parol bilan yurgan
hisoblar qoladi va buni aniqlashning yo'li yo'q edi.

Shu ustun o'sha yo'lni beradi: NULL = parol hech qachon o'zgartirilmagan.
Mavjud bazada qiymat audit izidan tiklanadi: `audit_logs` da
`action = 'password_changed'` yozuvi bor xodim parolini o'zgartirgan
hisoblanadi, shuning uchun unga qaytadan «parolni o'zgartiring» deb turilmaydi.
`password_reset` ATAYLAB hisobga olinmaydi — u admin qo'ygan vaqtinchalik
parol, ya'ni xodim hali o'zining parolini qo'ymagan.

Revision ID: am01pwchanged01
Revises: al01mergemajlisdash01
Create Date: 2026-08-04 09:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "am01pwchanged01"
down_revision: Union[str, None] = "al01mergemajlisdash01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_BACKFILL = """
UPDATE users AS u
SET password_changed_at = src.changed_at
FROM (
    SELECT entity_id, MAX(created_at) AS changed_at
    FROM audit_logs
    WHERE entity_type = 'user'
      AND action = 'password_changed'
    GROUP BY entity_id
) AS src
WHERE src.entity_id = u.id::text
"""


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True),
    )
    # `audit_logs.entity_id` matn ustun, `users.id` esa uuid — solishtirish
    # uchun uuid matnga keltiriladi.
    op.execute(_BACKFILL)


def downgrade() -> None:
    op.drop_column("users", "password_changed_at")
