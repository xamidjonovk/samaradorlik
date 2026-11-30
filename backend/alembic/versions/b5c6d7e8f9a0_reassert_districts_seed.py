"""Re-assert the 14 Toshkent viloyati tumanlar seed in districts.

Root cause (samaradorlik-dn9): `ff06aa07bb08` creates the `districts` table
and seeds it via `ON CONFLICT DO NOTHING` INSERTs in the SAME migration. That
migration is correct and idempotent on its own. However this repo went
through a period of divergent alembic heads (see `a8d1e2f3c4b5`'s docstring:
"the repo had accumulated 6 divergent alembic heads"). At least one dev DB
was brought to a head revision (via `alembic stamp head` or an out-of-band
`metadata.create_all()`) without ever replaying `ff06aa07bb08.upgrade()`, so
the table existed with 0 rows even though `alembic_version` showed the DB at
or past that revision — `alembic upgrade head` alone will never re-run an
already-applied revision to backfill it.

This migration is a safety-net reseed: same dataset, same idempotent
ON CONFLICT DO NOTHING pattern, but it always runs on any DB that upgrades
through the true head, regardless of whether `ff06aa07bb08` itself actually
executed on that environment. Safe/no-op if districts already has 14 rows.

Revision ID: b5c6d7e8f9a0
Revises: a8d1e2f3c4b5
Create Date: 2026-07-28
"""
import uuid

from alembic import op
from sqlalchemy import text

revision = "b5c6d7e8f9a0"
down_revision = "a8d1e2f3c4b5"
branch_labels = None
depends_on = None

# Exact same 14 Toshkent viloyati tumanlar as ff06aa07bb08.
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

    # districts table must already exist (created in ff06aa07bb08). Guard
    # anyway so this migration never fails on an unexpected environment.
    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS districts (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            name_uz VARCHAR(255) NOT NULL,
            name_ru VARCHAR(255) NOT NULL,
            name_en VARCHAR(255) NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 0,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """))

    # Idempotent reseed: skip a name_uz that already exists (case-sensitive
    # exact match against the known dataset), insert only what's missing.
    # NOTE: :name_uz is referenced twice (SELECT list + WHERE). Without explicit
    # casts asyncpg deduces conflicting types for the one bind param — `text` in
    # the SELECT position, `varchar` in the `name_uz = :name_uz` comparison —
    # and raises AmbiguousParameterError. Cast every text bind to varchar so both
    # uses agree with the column type.
    upsert = text("""
        INSERT INTO districts (id, name_uz, name_ru, name_en, sort_order, is_active)
        SELECT
            CAST(:id AS uuid),
            CAST(:name_uz AS varchar),
            CAST(:name_ru AS varchar),
            CAST(:name_en AS varchar),
            CAST(:sort_order AS integer),
            TRUE
        WHERE NOT EXISTS (
            SELECT 1 FROM districts WHERE name_uz = CAST(:name_uz AS varchar)
        )
    """)
    for name_uz, name_ru, name_en, sort_order in DISTRICTS:
        conn.execute(upsert, {
            "id": str(uuid.uuid4()),
            "name_uz": name_uz,
            "name_ru": name_ru,
            "name_en": name_en,
            "sort_order": sort_order,
        })


def downgrade() -> None:
    # No-op: this is a data safety-net migration layered on top of
    # ff06aa07bb08's table/columns, which own the actual downgrade.
    pass
