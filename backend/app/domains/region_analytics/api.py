# -*- coding: utf-8 -*-
"""Toshkent viloyati hududiy analitik platforma — yadro FastAPI routeri.

region_analyzer/backend/app.py endpointlari /region/* ostiga ko'chirildi.
Barcha endpointlar `region:view` ruxsati bilan himoyalangan. Ma'lumotlarga
kirish service.py (async Postgres) orqali; narxtahlil.uz so'rovlari (sync
urllib) thread-poolda bajariladi.
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import require_permission
from app.domains.users.models import User
from app.shared.core.rbac import Permission
from app.shared.db.session import get_db

from . import insights, narx, nlu, service
from .forecast import forecast as make_forecast
from .service import YEARS, use_avg

router = APIRouter(prefix="/region", tags=["region-analytics"])

_REGION_VIEW = require_permission(Permission.REGION_VIEW)

# id=0 — virtual "Toshkent viloyati (umumiy)" hududi: barcha tuman/shaharlar agregati
REGION_TID = 0
REGION_TERRITORY = {"id": 0, "code": 0, "name_cyr": "Тошкент вилояти (жами)",
                    "name_lat": "Toshkent viloyati (umumiy)", "kind": "region"}

# bosh sahifa KPI kartalari uchun asosiy ko'rsatkichlar
KPI_INDICATORS = [
    ("Жами аҳоли сони (минг киши)", "Aholi", "ming kishi", "demography"),
    ("Иш билан бандлар сони (минг киши)", "Bandlar", "ming kishi", "employment"),
    ("Расмий ишсизлик даражаси (%)", "Ishsizlik", "%", "employment"),
    ("Камбағаллик даражаси (%)", "Kambag'allik", "%", "poverty"),
    ("Ўртача ойлик маош (минг сўм)", "O'rtacha maosh", "ming so'm", "employment"),
    ("Саноат ишлаб чиқариш ҳажми (млрд сўм)", "Sanoat", "mlrd so'm", "industry"),
    ("Қ/х ялпи маҳсулоти (млрд сўм)", "Qishloq xo'jaligi", "mlrd so'm", "agriculture"),
    ("Инвестициялар жами (млрд сўм)", "Investitsiyalar", "mlrd so'm", "investment"),
    ("Маҳсулот ва хизматлар экспорти (млн АҚШ $)", "Eksport", "mln $", "investment"),
    ("Маҳаллий бюджет даромади (млрд сўм)", "Byudjet daromadi", "mlrd so'm", "budget"),
]


# ---------------------------------------------------------------------------
# Meta
# ---------------------------------------------------------------------------
@router.get("/meta")
async def meta(db: AsyncSession = Depends(get_db), _: User = Depends(_REGION_VIEW)):
    terrs = await service.territories(db)
    inds = await service.indicators(db)
    blocks: dict = {}
    for i in inds:
        b = i["block_num"] or 0
        blocks.setdefault(b, {"num": b, "name": i["block_name"], "sections": {}})
        sec = i["section_name"] or "Boshqa"
        blocks[b]["sections"].setdefault(sec, []).append(i["id"])
    return {"territories": terrs, "indicators": inds,
            "blocks": [{"num": b["num"], "name": b["name"],
                        "sections": [{"name": k, "indicator_ids": v}
                                     for k, v in b["sections"].items()]}
                       for b in blocks.values()], "years": YEARS}


# ---------------------------------------------------------------------------
# Overview (territory passport)
# ---------------------------------------------------------------------------
@router.get("/overview/{tid}")
async def overview(tid: int, db: AsyncSession = Depends(get_db),
                   _: User = Depends(_REGION_VIEW)):
    if tid == REGION_TID:
        t = REGION_TERRITORY
    else:
        t = await service.get_territory(db, tid)
        if not t:
            raise HTTPException(404)
    kpis = []
    for name, label, unit, topic in KPI_INDICATORS:
        ind = await service.get_indicator_by_cyr(db, name)
        if not ind:
            continue
        lib = insights.lower_is_better(name)
        if tid == REGION_TID:
            pts = await service.agg_series(db, ind)
            rank, total = None, None
        else:
            pts = await service.series(db, tid, ind["id"])
            rank, total = await service.rank_of(db, ind["id"], tid, lib=lib)
        vals = [v for _, v in pts if v is not None]
        yoy = None
        if len(vals) >= 2 and vals[-2]:
            yoy = round((vals[-1] - vals[-2]) / abs(vals[-2]) * 100, 1)
        kpis.append({
            "indicator_id": ind["id"], "label": label, "unit": unit, "topic": topic,
            "name_cyr": name, "lower_is_better": lib,
            "value": vals[-1] if vals else None, "yoy_pct": yoy,
            "rank": rank, "rank_total": total,
            "series": [{"year": y, "value": v} for y, v in pts],
        })
    return {"territory": t, "kpis": kpis}


# ---------------------------------------------------------------------------
# Single indicator series + forecast + insights
# ---------------------------------------------------------------------------
@router.get("/series")
async def series(territory_id: int, indicator_id: int, fc: int = 1,
                 db: AsyncSession = Depends(get_db), _: User = Depends(_REGION_VIEW)):
    ind = await service.get_indicator(db, indicator_id)
    if not ind:
        raise HTTPException(404)
    lib = insights.lower_is_better(ind["name_cyr"])
    if territory_id == REGION_TID:
        t = REGION_TERRITORY
        pts = await service.agg_series(db, ind)
        rank, total = None, None
    else:
        t = await service.get_territory(db, territory_id)
        if not t:
            raise HTTPException(404)
        pts = await service.series(db, territory_id, indicator_id)
        rank, total = await service.rank_of(db, indicator_id, territory_id, lib=lib)
    result = {
        "territory": dict(t), "indicator": dict(ind),
        "points": [{"year": y, "value": v} for y, v in pts],
        "rank": rank, "rank_total": total, "lower_is_better": lib,
        "insights": insights.analyze_series(ind["name_lat"], ind["unit"], pts, rank, total, lib),
    }
    if fc:
        result["forecast"] = make_forecast(pts, unit=ind["unit"])
    return result


# ---------------------------------------------------------------------------
# Rank
# ---------------------------------------------------------------------------
@router.get("/rank")
async def rank(indicator_id: int, year: int = 2025,
               db: AsyncSession = Depends(get_db), _: User = Depends(_REGION_VIEW)):
    ind = await service.get_indicator(db, indicator_id)
    if not ind:
        raise HTTPException(404)
    lib = insights.lower_is_better(ind["name_cyr"])
    items = await service.rank_items(db, indicator_id, year)
    return {"indicator": dict(ind), "year": year, "lower_is_better": lib, "items": items}


# ---------------------------------------------------------------------------
# Matrix (heatmap)
# ---------------------------------------------------------------------------
@router.get("/matrix")
async def matrix(indicator_id: int, db: AsyncSession = Depends(get_db),
                 _: User = Depends(_REGION_VIEW)):
    ind = await service.get_indicator(db, indicator_id)
    if not ind:
        raise HTTPException(404)
    data = await service.matrix(db, indicator_id)
    return {"indicator": dict(ind), "years": YEARS, "data": data}


# ---------------------------------------------------------------------------
# Section (one block of indicators for a territory)
# ---------------------------------------------------------------------------
@router.get("/section")
async def section(territory_id: int, block_num: int,
                  db: AsyncSession = Depends(get_db), _: User = Depends(_REGION_VIEW)):
    inds = await service.section_indicators(db, block_num)
    result = []
    for ind in inds:
        if territory_id == REGION_TID:
            pts = await service.agg_series(db, ind)
        else:
            pts = await service.series(db, territory_id, ind["id"])
        if not any(v is not None for _, v in pts):
            continue
        result.append({"indicator": dict(ind),
                       "points": [{"year": y, "value": v} for y, v in pts]})
    return {"items": result}


# ---------------------------------------------------------------------------
# ЯҲМ (GRP) fakt-bloklari — Toshkent_region.pdf asosidagi statik ma'lumot
# ---------------------------------------------------------------------------
@router.get("/grp")
async def grp(db: AsyncSession = Depends(get_db), _: User = Depends(_REGION_VIEW)):
    data = await service.grp_facts(db)
    if not data["sections"]:
        raise HTTPException(404, "ЯҲМ ma'lumotlari yuklanmagan")
    return data


# ---------------------------------------------------------------------------
# Data quality journal
# ---------------------------------------------------------------------------
@router.get("/quality")
async def quality(db: AsyncSession = Depends(get_db), _: User = Depends(_REGION_VIEW)):
    items = await service.quality(db)
    return {
        "summary": {
            "series_fix": sum(1 for i in items if i["kind"] == "series_fix"),
            "point_fix": sum(1 for i in items if i["kind"] == "point_fix"),
            "suspect": sum(1 for i in items if i["kind"] == "suspect"),
        },
        "items": items,
    }


# ---------------------------------------------------------------------------
# narxtahlil.uz price monitoring (sync urllib -> threadpool)
# ---------------------------------------------------------------------------
@router.get("/narx/overview")
async def narx_overview(_: User = Depends(_REGION_VIEW)):
    try:
        return await asyncio.to_thread(narx.get_overview)
    except Exception as e:
        raise HTTPException(503, f"narxtahlil.uz bilan aloqa yo'q: {e}")


@router.get("/narx/product/{product_id}")
async def narx_product(product_id: int, fc: int = 1, _: User = Depends(_REGION_VIEW)):
    try:
        return await asyncio.to_thread(narx.get_product, product_id, bool(fc))
    except Exception as e:
        raise HTTPException(503, f"narxtahlil.uz bilan aloqa yo'q: {e}")


def _price_ai_response(query: str, q_simple: str) -> dict:
    """Narx so'rovi uchun AI javobi: trend + tumanlar kesimi + prognoz + tavsiya.

    Sync — to_thread ichida chaqiriladi (narx.* bloklovchi urllib so'rovlari)."""
    pids = narx.detect_products(q_simple)
    ov = narx.get_overview()
    widgets, notes = [], []

    movers = sorted(ov["products"], key=lambda p: p["change_pct"])
    falling = [p for p in movers if p["change_pct"] <= -1][:3]
    rising = [p for p in movers if p["change_pct"] >= 1][-3:][::-1]

    if not pids:
        widgets.append({"type": "price_movers", "products": ov["products"],
                        "date_visual": ov["date_visual"]})
        if rising:
            notes.append("Haftada qimmatlashganlar: " + ", ".join(
                f"{p['name']} {p['change_pct']:+.1f}% ({insights.fmt(p['price'])} so'm)" for p in rising))
        if falling:
            notes.append("Haftada arzonlashganlar: " + ", ".join(
                f"{p['name']} {p['change_pct']:+.1f}% ({insights.fmt(p['price'])} so'm)" for p in falling))
        if ov.get("cpi"):
            notes.append(f"Toshkent viloyati oylik inflyatsiya hissasi: {ov['cpi']['current']}% "
                         f"(o'tgan oy {ov['cpi']['previous']}%)")
    else:
        for pid in pids[:2]:
            pd = narx.get_product(pid)
            widgets.append({"type": "price_trend", "product": pd["name"],
                            "series": pd["region_series"], "forecast": pd["forecast"],
                            "date_visual": pd["date_visual"]})
            widgets.append({"type": "price_districts", "product": pd["name"],
                            "items": pd["districts"]})
            st = pd["stats"]
            if st:
                notes.append(
                    f"{pd['name']}: joriy narx {insights.fmt(st['current'])} so'm; "
                    f"yillik o'zgarish {st.get('year_change_pct', 0):+.1f}%, "
                    f"oylik {st.get('month_change_pct', 0):+.1f}%")
                if st.get("cheapest"):
                    notes.append(
                        f"Eng arzon — {st['cheapest']['name']} ({insights.fmt(st['cheapest']['price'])} so'm), "
                        f"eng qimmat — {st['dearest']['name']} ({insights.fmt(st['dearest']['price'])} so'm); "
                        f"tumanlararo farq {st.get('district_spread_pct', 0)}%")
            if pd["forecast"]:
                f4 = pd["forecast"]["points"][3] if len(pd["forecast"]["points"]) > 3 else pd["forecast"]["points"][-1]
                notes.append(
                    f"{pd['name']} prognozi ({pd['forecast']['method_label']}): "
                    f"1 oydan keyin ≈ {insights.fmt(f4['value'])} so'm "
                    f"({insights.fmt(f4['low'])}–{insights.fmt(f4['high'])} oralig'i)")

    status = "high" if rising and rising[0]["change_pct"] > 5 else "any"
    recs = insights.recommendations_for("prices", status, limit=2)
    summary = notes[0] if notes else "Narx ma'lumotlari dashboardda ko'rsatildi."
    return {
        "query": query, "intent": "price", "topic": "prices",
        "territories": [], "indicators": [],
        "widgets": widgets, "notes": notes, "summary": summary,
        "recommendations": recs,
        "source": f"narxtahlil.uz · {ov['date_visual']}",
    }


async def _grp_ai_response(db: AsyncSession, query: str, section: str | None) -> dict:
    """ЯҲМ so'rovi uchun AI javobi — region_grp_facts asosida.

    section=None bo'lsa umumiy ЯҲМ ko'rinishi (headline + tarkib) qaytariladi."""
    data = await service.grp_facts(db)
    s = data["sections"]
    if not s:
        raise HTTPException(404, "ЯҲМ ma'lumotlari yuklanmagan")
    h = s.get("headline", {})
    widgets, notes = [], []

    def fmt(v):
        return insights.fmt(v) if v is not None else "—"

    # umumiy so'rov yoki headline: nominal vs real ajrating
    if section in (None, "headline"):
        notes.append(
            f"Toshkent viloyati ЯҲМ ({h.get('period_label')}): {fmt(h.get('grp_2026_bln_soum'))} mlrd so'm. "
            f"Nominal o'sish {h.get('nominal_growth_pct')}%, lekin real o'sish {h.get('real_index_2026_pct')}% "
            f"(deflyator {h.get('deflator_2026_pct')}% — narx ta'siri tozalangan).")
        notes.append(
            f"ЯИМдаги ulush {h.get('gdp_share_2025_pct')}% → {h.get('gdp_share_2026_pct')}%; "
            f"yalpi qo'shilgan qiymat {h.get('gva_share_pct')}%, sof soliqlar {h.get('net_taxes_share_pct')}%.")
        if s.get("composition"):
            widgets.append({"type": "grp_composition", "rows": s["composition"]})

    if section == "composition" and s.get("composition"):
        widgets.append({"type": "grp_composition", "rows": s["composition"]})
        top = max((r for r in s["composition"] if not r.get("child")),
                  key=lambda r: r.get("share_2026_pct") or 0)
        notes.append(f"Eng katta ulush — {top['sector_lat']}: {top['share_2026_pct']}% "
                     f"({fmt(top['v2026_bln'])} mlrd so'm).")

    if section == "contribution" and s.get("contribution"):
        widgets.append({"type": "grp_contribution", "rows": s["contribution"]})
        ct = s.get("contribution_total", {})
        notes.append(f"Jami real o'sishga hissa: {ct.get('fp_2025')} → {ct.get('fp_2026')} f.p.")
        for r in s["contribution"]:
            notes.append(f"{r['sector_lat']}: {r['fp_2025']} → {r['fp_2026']} f.p. — {r['note']}")

    if section == "investment" and s.get("investment"):
        inv = s["investment"]
        widgets.append({"type": "grp_investment", "series": inv["series"]})
        tot = inv.get("total", {})
        notes.append(f"2021–2025: {fmt(tot.get('invest_mln_usd'))} mln $ investitsiya → "
                     f"{fmt(tot.get('grp_change_mln_usd'))} mln $ ЯҲМ o'sishi "
                     f"(1 $ → {tot.get('invest_to_grp_ratio')} $).")
        best = max(inv["series"], key=lambda r: r["invest_to_grp_ratio"])
        notes.append(f"Eng yuqori qaytim — {best['year']} yil: 1 $ → {best['invest_to_grp_ratio']} $.")

    if section == "cpi" and s.get("cpi"):
        cpi = s["cpi"]["series"]
        widgets.append({"type": "grp_line", "title": "Inflyatsiya (ИНИ)", "unit": "%",
                        "color": "#ef4444",
                        "years": [r["year"] for r in cpi], "values": [r["cpi_pct"] for r in cpi]})
        notes.append(f"Istе'mol narxlari indeksi: {cpi[0]['year']} yil {cpi[0]['cpi_pct']}% → "
                     f"{cpi[-1]['year']} yil {cpi[-1]['cpi_pct']}% (pasaygan — ijobiy).")

    if section == "employment" and s.get("employment"):
        e = s["employment"]
        widgets.append({"type": "grp_donut", "items": [
            {"name": f"Rasmiy ({e['formal_pct']}%)", "value": e["formal_k"]},
            {"name": f"Norasmiy ({e['informal_pct']}%)", "value": e["informal_k"]},
            {"name": f"Tashqi migratsiya ({e['migration_pct']}%)", "value": e["migration_k"]},
        ]})
        notes.append(f"Banд aholi {fmt(e['total_k'])} ming: rasmiy {e['formal_pct']}%, "
                     f"norasmiy {e['informal_pct']}% ({fmt(e['informal_k'])} ming), migratsiya {e['migration_pct']}%.")
        notes.append(f"Norasmiy bandlikdan foydalanilmagan daromad solig'i ≈ "
                     f"{fmt(e['unused_income_tax_bln_soum'])} mlrd so'm.")

    if section == "agri_efficiency" and s.get("agri_efficiency"):
        ag = s["agri_efficiency"]
        widgets.append({"type": "grp_agri", "series": ag["series"]})
        if ag.get("insight"):
            notes.append(ag["insight"])

    if section == "efficiency_scores" and s.get("efficiency_scores"):
        eff = s["efficiency_scores"]
        notes.append(eff.get("position", ""))
        for it in eff.get("items", []):
            rk = f" ({it['rank']}/{it['of']}-o'rin)" if it.get("rank") else ""
            notes.append(f"{it['metric_lat']}: {it['value']}{rk} — {it['hint']}.")

    if section == "shadow" and s.get("shadow"):
        sh = s["shadow"]
        widgets.append({"type": "grp_hbar", "unit": "mlrd so'm", "color": "#7c3aed",
                        "items": [{"name": r["sector_lat"], "value": r["hidden_bln_soum"]}
                                  for r in sh["by_sector"]]})
        notes.append(f"Kuzatilmaydigan iqtisodiyot {fmt(sh['nonobserved_bln_soum'])} mlrd so'm "
                     f"({sh['nonobserved_share_pct']}%); yashirin qism {fmt(sh['hidden_bln_soum'])} mlrd "
                     f"({sh['hidden_share_pct']}%), o'tgan yildan +{fmt(sh['hidden_delta_bln_soum'])} mlrd.")
        rl = sh.get("realty", {})
        notes.append(f"Ko'chmas mulk: rasmiy {fmt(rl.get('official_mln_soum_sqm'))} mln vs bozor "
                     f"{fmt(rl.get('market_mln_soum_sqm'))} mln so'm/kv.m ({rl.get('gap_x')}× farq) — "
                     f"{fmt(rl.get('hidden_tax_base_bln_soum'))} mlrd so'm yashirin baza.")

    if section == "growth_targets" and s.get("growth_targets"):
        gt = s["growth_targets"]
        widgets.append({"type": "grp_hbar", "unit": "mln $", "color": "#0ea5e9",
                        "items": [{"name": r["sector_lat"], "value": r["delta_mln_usd"]}
                                  for r in gt["items"]]})
        notes.append(f"{gt['note']} — jami {fmt(gt['target_total_mln_usd'])} mln $.")

    recs = insights.recommendations_for("investment", "any", limit=2)
    summary = notes[0] if notes else "ЯҲМ ma'lumotlari dashboardda ko'rsatildi."
    return {
        "query": query, "intent": "grp", "topic": "grp",
        "territories": ["Toshkent viloyati"], "indicators": [],
        "widgets": widgets, "notes": notes, "summary": summary,
        "recommendations": recs, "source": data.get("source"),
    }


class AiQuery(BaseModel):
    text: str


@router.post("/ai/query")
async def ai_query(q: AiQuery, db: AsyncSession = Depends(get_db),
                   _: User = Depends(_REGION_VIEW)):
    # avval narx so'rovimi tekshiramiz (narxtahlil.uz ma'lumotlari)
    q_simple = nlu.simplify(q.text)
    if narx.is_price_query(q_simple):
        try:
            return await asyncio.to_thread(_price_ai_response, q.text, q_simple)
        except Exception:
            pass  # sayt ishlamasa — ichki ma'lumotlarga qaytamiz

    # ЯҲМ (GRP) so'rovi — region_grp_facts jadvalidan
    if nlu.is_grp_query(q_simple):
        return await _grp_ai_response(db, q.text, nlu.detect_grp_section(q_simple))

    terrs = await service.territories(db)
    inds = await service.indicators(db)
    det = nlu.detect(q.text, terrs, inds)
    intent = det["intent"]
    topic = det["topic"]
    tids = det["territory_ids"]
    iids = det["indicator_ids"]

    ind_by_id = {i["id"]: i for i in inds}
    t_by_id = {t["id"]: t for t in terrs}

    widgets, notes = [], []

    # standart: agar ko'rsatkich yo'q bo'lsa — umumiy KPI lar
    if not iids and (intent in ("overview", "trend") or not topic):
        iids = []
        for name, *_ in KPI_INDICATORS[:6]:
            row = await service.get_indicator_by_cyr(db, name)
            if row:
                iids.append(row["id"])

    if intent == "map":
        if not iids:
            row = await service.get_indicator_by_cyr(db, "Жами аҳоли сони (минг киши)")
            if row:
                iids = [row["id"]]
        for iid in iids[:2]:
            ind = ind_by_id[iid]
            lib = insights.lower_is_better(ind["name_cyr"])
            rows = await service.map_items(db, iid, 2025)
            if not rows:
                continue
            best = rows[-1] if lib else rows[0]
            worst = rows[0] if lib else rows[-1]
            widgets.append({"type": "map", "indicator": dict(ind), "year": 2025,
                            "lower_is_better": lib, "items": rows})
            notes.append(
                f"{ind['name_lat']} xaritada: eng yaxshi — {best['name']} "
                f"({insights.fmt(best['value'])}), eng zaif — {worst['name']} "
                f"({insights.fmt(worst['value'])})")
    elif intent == "rank" or (not tids and intent not in ("forecast",)):
        for iid in iids[:4]:
            ind = ind_by_id[iid]
            lib = insights.lower_is_better(ind["name_cyr"])
            rows = await service.map_items(db, iid, 2025)
            if not rows:
                continue
            vals = [r["value"] for r in rows]
            best = rows[-1] if lib else rows[0]
            worst = rows[0] if lib else rows[-1]
            widgets.append({"type": "rank", "indicator": dict(ind),
                            "lower_is_better": lib, "items": rows})
            notes.append(
                f"{ind['name_lat']}: eng yaxshi — {best['name']} ({insights.fmt(best['value'])}), "
                f"eng zaif — {worst['name']} ({insights.fmt(worst['value'])}); "
                f"viloyat o'rtachasi {insights.fmt(sum(vals)/len(vals))}")

    if intent == "forecast" and not tids:
        # hudud aytilmagan prognoz: viloyat jami + yetakchi hududlar
        for iid in iids[:2]:
            ind = ind_by_id[iid]
            ind_row = await service.get_indicator(db, iid)
            agg_pts = await service.agg_series(db, ind_row)
            agg_label = "Viloyat (o'rtacha)" if use_avg(ind_row) else "Viloyat (jami)"
            sers = []
            if len(agg_pts) >= 3:
                agg_fc = make_forecast(agg_pts, unit=ind["unit"])
                sers.append({"territory": agg_label,
                             "points": [{"year": y, "value": round(v, 2)} for y, v in agg_pts],
                             "forecast": agg_fc})
                if agg_fc:
                    notes.append(
                        f"{ind['name_lat']}, {agg_label.lower()} prognozi: "
                        f"2026 ≈ {insights.fmt(agg_fc['points'][0]['value'])}, "
                        f"2027 ≈ {insights.fmt(agg_fc['points'][1]['value'])} "
                        f"({agg_fc['method_label']}, CAGR {agg_fc['cagr_pct']}%)")
            if sers:
                widgets.append({"type": "trend", "indicator": dict(ind),
                                "series": sers, "with_forecast": True})
            # yetakchi 5 hudud alohida grafikda
            top = await service.top_territory_ids(db, iid, 5)
            top_sers = []
            for ttid in top:
                pts = await service.series(db, ttid, iid)
                fc = make_forecast(pts, unit=ind["unit"])
                top_sers.append({"territory": t_by_id[ttid]["name_lat"],
                                 "points": [{"year": y, "value": v} for y, v in pts],
                                 "forecast": fc})
                if fc and len(notes) < 6:
                    notes.append(
                        f"{t_by_id[ttid]['name_lat']}: 2026 ≈ "
                        f"{insights.fmt(fc['points'][0]['value'])}, 2027 ≈ "
                        f"{insights.fmt(fc['points'][1]['value'])}")
            if top_sers:
                widgets.append({"type": "trend", "indicator": dict(ind),
                                "series": top_sers, "with_forecast": True,
                                "subtitle": "Yetakchi 5 hudud"})

    if intent in ("trend", "overview", "compare", "forecast") and tids:
        for iid in iids[:4]:
            ind = ind_by_id[iid]
            sers = []
            for tid in (tids[:5] or [t["id"] for t in terrs[:1]]):
                pts = await service.series(db, tid, iid)
                fc = make_forecast(pts, unit=ind["unit"]) if intent == "forecast" else None
                sers.append({"territory": t_by_id[tid]["name_lat"],
                             "points": [{"year": y, "value": v} for y, v in pts],
                             "forecast": fc})
                if len(tids) == 1:
                    lib = insights.lower_is_better(ind["name_cyr"])
                    rk, tot = await service.rank_of(db, iid, tid, lib=lib)
                    notes.extend(
                        f"{t_by_id[tid]['name_lat']}, {ind['name_lat']}: {n}"
                        for n in insights.analyze_series(ind["name_lat"], ind["unit"], pts, rk, tot, lib))
                if fc and fc["points"]:
                    notes.append(
                        f"{t_by_id[tid]['name_lat']}, {ind['name_lat']} prognozi: "
                        f"2026 ≈ {insights.fmt(fc['points'][0]['value'])}, "
                        f"2027 ≈ {insights.fmt(fc['points'][1]['value'])} "
                        f"({fc['method_label']}, CAGR {fc['cagr_pct']}%)")
            if len(sers) >= 2:
                latest = [(s["territory"], next((p["value"] for p in reversed(s["points"])
                                                 if p["value"] is not None), None))
                          for s in sers]
                latest = [(n, v) for n, v in latest if v is not None]
                if len(latest) >= 2:
                    latest.sort(key=lambda x: x[1], reverse=True)
                    notes.append(
                        f"{ind['name_lat']} (2025): " + " — ".join(
                            f"{n}: {insights.fmt(v)}" for n, v in latest))
            widgets.append({"type": "trend", "indicator": dict(ind), "series": sers,
                            "with_forecast": intent == "forecast"})

    # tavsiyalar
    recs = []
    if topic:
        status = "any"
        if tids and iids:
            ind = ind_by_id[iids[0]]
            lib = insights.lower_is_better(ind["name_cyr"])
            rk, tot = await service.rank_of(db, iids[0], tids[0], lib=lib)
            if rk and tot:
                bad = rk >= tot - 4 if not lib else rk <= 5
                status = "low" if bad else "high"
                if "kambag" in (topic or "") or topic == "poverty":
                    status = "high" if bad else "low"
        recs = insights.recommendations_for(topic, status, limit=2)
    if not recs and topic is None and tids:
        recs = insights.recommendations_for("investment", "any", 1)

    summary = " ".join(notes[:3]) if notes else "So'rov bo'yicha ma'lumot dashboardda ko'rsatildi."
    return {
        "query": q.text, "intent": intent, "topic": topic,
        "territories": [t_by_id[t]["name_lat"] for t in tids],
        "indicators": [ind_by_id[i]["name_lat"] for i in iids],
        "widgets": widgets, "notes": notes, "summary": summary,
        "recommendations": recs,
    }
