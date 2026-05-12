"""Add districts table, seed 14 Toshkent viloyati tumanlar, add district_id to startups.

Revision ID: ff06aa07bb08
Revises: ee05ff06aa07
Create Date: 2026-05-12
"""
import uuid

from alembic import op
from sqlalchemy import text

revision = "ff06aa07bb08"
down_revision = "ee05ff06aa07"
branch_labels = None
depends_on = None

# 14 Toshkent viloyati tumanlar: (name_uz, name_ru, name_en, sort_order)
DISTRICTS = [
    ("Bekobod",         "Бекабад",         "Bekabad",         1),
    ("Bo'ka",           "Бука",            "Buka",            2),
    ("Bo'stonliq",      "Бостанлык",       "Bostanliq",       3),
    ("Chinoz",          "Чиноз",           "Chinoz",          4),
    ("Ohangaron",       "Ахангаран",       "Ohangaron",       5),
    ("Oqqo'rg'on",      "Аккурган",        "Oqqurgon",        6),
    ("Parkent",         "Паркент",         "Parkent",         7),
    ("Piskent",         "Пискент",         "Piskent",         8),
    ("Quyi Chirchiq",   "Куйичирчик",      "Quyi Chirchiq",   9),
    ("O'rta Chirchiq",  "Уртачирчик",      "Orta Chirchiq",   10),
    ("Toshkent",        "Ташкент",         "Tashkent",        11),
    ("Yangiyo'l",       "Янгиюль",         "Yangiyol",        12),
    ("Yuqori Chirchiq", "Юкоричирчик",     "Yuqori Chirchiq", 13),
    ("Zangiota",        "Зангиата",        "Zangiota",        14),
]


def upgrade() -> None:
    conn = op.get_bind()

    # Create districts table
    conn.execute(text("""
        CREATE TABLE districts (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            name_uz VARCHAR(255) NOT NULL,
            name_ru VARCHAR(255) NOT NULL,
            name_en VARCHAR(255) NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 0,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """))

    conn.execute(text("CREATE INDEX ix_districts_sort_order ON districts (sort_order)"))
    conn.execute(text("CREATE INDEX ix_districts_is_active ON districts (is_active)"))

    # Seed districts
    insert_district = text("""
        INSERT INTO districts (id, name_uz, name_ru, name_en, sort_order, is_active)
        VALUES (:id, :name_uz, :name_ru, :name_en, :sort_order, TRUE)
        ON CONFLICT DO NOTHING
    """)
    for name_uz, name_ru, name_en, sort_order in DISTRICTS:
        conn.execute(insert_district, {
            "id": str(uuid.uuid4()),
            "name_uz": name_uz,
            "name_ru": name_ru,
            "name_en": name_en,
            "sort_order": sort_order,
        })

    # Add district_id FK column to startups (nullable — required enforced in API schema)
    conn.execute(text("""
        ALTER TABLE startups
        ADD COLUMN district_id UUID NULL
        REFERENCES districts(id) ON DELETE SET NULL
    """))

    conn.execute(text("CREATE INDEX ix_startups_district_id ON startups (district_id)"))


def downgrade() -> None:
    conn = op.get_bind()

    conn.execute(text("DROP INDEX IF EXISTS ix_startups_district_id"))
    conn.execute(text("ALTER TABLE startups DROP COLUMN IF EXISTS district_id"))
    conn.execute(text("DROP INDEX IF EXISTS ix_districts_is_active"))
    conn.execute(text("DROP INDEX IF EXISTS ix_districts_sort_order"))
    conn.execute(text("DROP TABLE IF EXISTS districts"))
