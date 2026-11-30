"""region_analytics ma'lumotlarini yuklash (region_seed.json -> Postgres).

18 hudud, 205 ko'rsatkich, ~14600 qiymat, 61 anomaliya yozuvi.
Manba: region_analyzer/db/region.db dan eksport qilingan, domen ichida
bundle qilingan JSON. Idempotent (ON CONFLICT DO NOTHING).

Revision ID: r3a000region03
Revises: r2a000region02
Create Date: 2026-06-25
"""
import json
import os

from alembic import op
from sqlalchemy import text

revision = "r3a000region03"
down_revision = "r2a000region02"
branch_labels = None
depends_on = None

SEED_PATH = os.path.normpath(os.path.join(
    os.path.dirname(__file__), "..", "..",
    "app", "domains", "region_analytics", "seed_data", "region_seed.json"))


def _chunks(rows, n=500):
    for i in range(0, len(rows), n):
        yield rows[i:i + n]


def upgrade() -> None:
    conn = op.get_bind()
    with open(SEED_PATH, encoding="utf-8") as f:
        data = json.load(f)

    terr_sql = text(
        "INSERT INTO region_territories (id, code, name_cyr, name_lat, kind, source_file)"
        " VALUES (:id, :code, :name_cyr, :name_lat, :kind, :source_file)"
        " ON CONFLICT (id) DO NOTHING")
    for batch in _chunks(data["territories"]):
        conn.execute(terr_sql, batch)

    ind_sql = text(
        "INSERT INTO region_indicators (id, name_cyr, name_lat, unit, block_num, block_name,"
        " section_code, section_name, sort_order, parent_hint)"
        " VALUES (:id, :name_cyr, :name_lat, :unit, :block_num, :block_name,"
        " :section_code, :section_name, :sort_order, :parent_hint)"
        " ON CONFLICT (id) DO NOTHING")
    for batch in _chunks(data["indicators"]):
        conn.execute(ind_sql, batch)

    val_sql = text(
        "INSERT INTO region_ind_values (territory_id, indicator_id, year, value, value_src, scale, raw)"
        " VALUES (:territory_id, :indicator_id, :year, :value, :value_src, :scale, :raw)"
        " ON CONFLICT (territory_id, indicator_id, year) DO NOTHING")
    for batch in _chunks(data["ind_values"]):
        conn.execute(val_sql, batch)

    anom_sql = text(
        "INSERT INTO region_anomaly_log (id, territory_id, indicator_id, year, kind, factor,"
        " before_value, after_value, reason)"
        " VALUES (:id, :territory_id, :indicator_id, :year, :kind, :factor,"
        " :before_value, :after_value, :reason)"
        " ON CONFLICT (id) DO NOTHING")
    for batch in _chunks(data["anomaly_log"]):
        conn.execute(anom_sql, batch)


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(text("DELETE FROM region_anomaly_log"))
    conn.execute(text("DELETE FROM region_ind_values"))
    conn.execute(text("DELETE FROM region_indicators"))
    conn.execute(text("DELETE FROM region_territories"))
