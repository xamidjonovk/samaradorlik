"""region_grp_facts ma'lumotlarini yuklash (grp_seed.json -> Postgres).

Toshkent viloyati ЯҲМ факт-блоклари domen ichida bundle qilingan JSON dan.
Idempotent (ON CONFLICT DO UPDATE — payload/source yangilanadi).

Revision ID: u3a000grp02
Revises: u2a000grp01
Create Date: 2026-07-02
"""
import json
import os

from alembic import op
from sqlalchemy import text

revision = "u3a000grp02"
down_revision = "u2a000grp01"
branch_labels = None
depends_on = None

SEED_PATH = os.path.normpath(os.path.join(
    os.path.dirname(__file__), "..", "..",
    "app", "domains", "region_analytics", "seed_data", "grp_seed.json"))


def upgrade() -> None:
    conn = op.get_bind()
    with open(SEED_PATH, encoding="utf-8") as f:
        data = json.load(f)

    source = (data.get("_meta") or {}).get("source")
    sql = text(
        "INSERT INTO region_grp_facts (section, payload, source)"
        " VALUES (:section, CAST(:payload AS jsonb), :source)"
        " ON CONFLICT (section) DO UPDATE"
        " SET payload = EXCLUDED.payload, source = EXCLUDED.source")

    for section, payload in data.items():
        if section == "_meta":
            continue
        conn.execute(sql, {
            "section": section,
            "payload": json.dumps(payload, ensure_ascii=False),
            "source": source,
        })


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(text("DELETE FROM region_grp_facts"))
