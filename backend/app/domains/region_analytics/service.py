# -*- coding: utf-8 -*-
"""region_analytics ma'lumotlarga kirish qatlami.

region_analyzer/backend/app.py dagi sqlite3 yordamchilari async SQLAlchemy
(Postgres) so'rovlariga ko'chirildi. Qaytadigan struktura aynan o'sha — shu
sabab endpoint mantig'i o'zgarmadi.
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

YEARS = [2021, 2022, 2023, 2024, 2025]

# qo'shib bo'lmaydigan ko'rsatkichlar — yig'indi o'rniga o'rtacha olinadi
NON_ADDITIVE = ("ўртача", "даража", "коэффициент", "улуши", "қамрови",
                "1000 кишига", "масофа", "баландлик", "ҳарорат", "сменность")


def use_avg(ind: dict) -> bool:
    return bool(ind.get("unit") and "%" in ind["unit"]) or \
        any(w in ind["name_cyr"].lower() for w in NON_ADDITIVE)


async def territories(db: AsyncSession) -> list[dict]:
    rows = await db.execute(text(
        "SELECT id, code, name_cyr, name_lat, kind FROM region_territories ORDER BY name_lat"))
    return [dict(r) for r in rows.mappings().all()]


async def indicators(db: AsyncSession) -> list[dict]:
    rows = await db.execute(text(
        "SELECT id, name_cyr, name_lat, unit, block_num, block_name,"
        " section_code, section_name, sort_order FROM region_indicators ORDER BY sort_order"))
    return [dict(r) for r in rows.mappings().all()]


async def get_indicator(db: AsyncSession, iid: int) -> dict | None:
    row = await db.execute(text("SELECT * FROM region_indicators WHERE id=:iid"), {"iid": iid})
    r = row.mappings().first()
    return dict(r) if r else None


async def get_indicator_by_cyr(db: AsyncSession, name_cyr: str) -> dict | None:
    row = await db.execute(
        text("SELECT * FROM region_indicators WHERE name_cyr=:n"), {"n": name_cyr})
    r = row.mappings().first()
    return dict(r) if r else None


async def get_territory(db: AsyncSession, tid: int) -> dict | None:
    row = await db.execute(text("SELECT * FROM region_territories WHERE id=:tid"), {"tid": tid})
    r = row.mappings().first()
    return dict(r) if r else None


async def series(db: AsyncSession, tid: int, iid: int) -> list[tuple]:
    rows = await db.execute(text(
        "SELECT year, value FROM region_ind_values"
        " WHERE territory_id=:tid AND indicator_id=:iid ORDER BY year"),
        {"tid": tid, "iid": iid})
    return [(r["year"], r["value"]) for r in rows.mappings().all()]


async def agg_series(db: AsyncSession, ind: dict) -> list[tuple]:
    """Viloyat bo'yicha agregat seriya: SUM (yoki o'rtacha turdagilar uchun AVG)."""
    rows = await db.execute(text(
        "SELECT year, SUM(value) s, AVG(value) a, COUNT(*) c FROM region_ind_values"
        " WHERE indicator_id=:iid AND value IS NOT NULL GROUP BY year ORDER BY year"),
        {"iid": ind["id"]})
    avg = use_avg(ind)
    return [(r["year"], round(r["a"] if avg else r["s"], 4))
            for r in rows.mappings().all() if r["c"] >= 5]


async def rank_of(db: AsyncSession, iid: int, tid: int, year: int = 2025, lib: bool = False):
    order = "ASC" if lib else "DESC"
    rows = await db.execute(text(
        "SELECT territory_id, value FROM region_ind_values"
        " WHERE indicator_id=:iid AND year=:year AND value IS NOT NULL"
        f" ORDER BY value {order}"), {"iid": iid, "year": year})
    items = rows.mappings().all()
    for i, r in enumerate(items, 1):
        if r["territory_id"] == tid:
            return i, len(items)
    return None, len(items)


async def rank_items(db: AsyncSession, iid: int, year: int) -> list[dict]:
    rows = await db.execute(text(
        "SELECT v.territory_id, v.value, t.name_lat, t.kind FROM region_ind_values v"
        " JOIN region_territories t ON t.id=v.territory_id"
        " WHERE v.indicator_id=:iid AND v.year=:year AND v.value IS NOT NULL"
        " ORDER BY v.value DESC"), {"iid": iid, "year": year})
    return [dict(r) for r in rows.mappings().all()]


async def map_items(db: AsyncSession, iid: int, year: int = 2025) -> list[dict]:
    """Xarita/reyting uchun: {name, value} 2025 yil bo'yicha DESC."""
    rows = await db.execute(text(
        "SELECT t.name_lat AS name, v.value FROM region_ind_values v"
        " JOIN region_territories t ON t.id=v.territory_id"
        " WHERE v.indicator_id=:iid AND v.year=:year AND v.value IS NOT NULL"
        " ORDER BY v.value DESC"), {"iid": iid, "year": year})
    return [dict(r) for r in rows.mappings().all()]


async def matrix(db: AsyncSession, iid: int) -> dict:
    rows = await db.execute(text(
        "SELECT v.territory_id, t.name_lat, v.year, v.value FROM region_ind_values v"
        " JOIN region_territories t ON t.id=v.territory_id"
        " WHERE v.indicator_id=:iid ORDER BY t.name_lat, v.year"), {"iid": iid})
    out: dict = {}
    for r in rows.mappings().all():
        out.setdefault(r["name_lat"], {})[r["year"]] = r["value"]
    return out


async def section_indicators(db: AsyncSession, block_num: int) -> list[dict]:
    rows = await db.execute(text(
        "SELECT * FROM region_indicators WHERE block_num=:b ORDER BY sort_order"),
        {"b": block_num})
    return [dict(r) for r in rows.mappings().all()]


async def top_territory_ids(db: AsyncSession, iid: int, limit: int = 5) -> list[int]:
    rows = await db.execute(text(
        "SELECT territory_id FROM region_ind_values"
        " WHERE indicator_id=:iid AND year=2025 AND value IS NOT NULL"
        " ORDER BY value DESC LIMIT :lim"), {"iid": iid, "lim": limit})
    return [r["territory_id"] for r in rows.mappings().all()]


async def quality(db: AsyncSession) -> list[dict]:
    rows = await db.execute(text(
        "SELECT a.kind, a.year, a.factor, a.before_value, a.after_value, a.reason,"
        " t.name_lat AS territory, i.name_lat AS indicator, i.unit"
        " FROM region_anomaly_log a"
        " JOIN region_territories t ON t.id=a.territory_id"
        " JOIN region_indicators i ON i.id=a.indicator_id"
        " ORDER BY CASE a.kind WHEN 'series_fix' THEN 0 WHEN 'point_fix' THEN 1 ELSE 2 END,"
        " i.sort_order"))
    return [dict(r) for r in rows.mappings().all()]


async def grp_facts(db: AsyncSession) -> dict:
    """region_grp_facts barcha bo'limlarini {section: payload} sifatida qaytaradi."""
    rows = await db.execute(text(
        "SELECT section, payload, source FROM region_grp_facts"))
    out: dict = {}
    source = None
    for r in rows.mappings().all():
        out[r["section"]] = r["payload"]
        source = source or r["source"]
    return {"source": source, "sections": out}
