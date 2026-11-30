# -*- coding: utf-8 -*-
"""narxtahlil.uz integratsiyasi — Toshkent viloyati narx monitoringi.

Sayt /api/dashboard endpointidan haftalik narx ma'lumotlarini oladi:
29 mahsulot, 16 tuman/shahar, 52 haftalik seriyalar, regional CPI.
Javoblar diskda keshlanadi (TTL 1 soat), sayt ishlamasa eski kesh ishlatiladi.

region_analyzer dan ko'chirilgan. Yagona o'zgarish — kesh fayli yo'li:
yozib bo'ladigan vaqtinchalik katalogda saqlanadi; ilk yuklash uchun
domen ichidagi `seed_data/narx_cache.json` zaxira sifatida ishlatiladi.
"""
import json
import os
import shutil
import ssl
import tempfile
import time
import urllib.parse
import urllib.request

from datetime import datetime, timedelta

try:
    import certifi
    _SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:  # pragma: no cover
    _SSL_CTX = ssl.create_default_context()

from .forecast import forecast as make_forecast

BASE = "https://narxtahlil.uz/api/dashboard"
REGION_ID = 11  # Toshkent viloyati

# Yozib bo'ladigan runtime kesh (konteynerda /tmp yoziladi).
CACHE_PATH = os.environ.get(
    "REGION_NARX_CACHE_PATH",
    os.path.join(tempfile.gettempdir(), "region_narx_cache.json"),
)
# Domen bilan birga keladigan ilk kesh (offline rejimda ham ishlashi uchun).
SEED_CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "seed_data", "narx_cache.json")
TTL = 3600  # 1 soat

_cache = None


def _load_cache():
    global _cache
    if _cache is None:
        # 1) runtime kesh; 2) bo'lmasa — bundle qilingan seed; 3) bo'sh
        for path in (CACHE_PATH, SEED_CACHE_PATH):
            try:
                with open(path) as f:
                    _cache = json.load(f)
                    break
            except Exception:
                continue
        if _cache is None:
            _cache = {}
    return _cache


def _save_cache():
    try:
        tmp = CACHE_PATH + ".tmp"
        with open(tmp, "w") as f:
            json.dump(_cache, f)
        shutil.move(tmp, CACHE_PATH)
    except Exception:
        pass


def _fetch(params: dict) -> dict:
    """Keshli so'rov. Sayt javob bermasa muddati o'tgan kesh qaytariladi."""
    cache = _load_cache()
    key = urllib.parse.urlencode(sorted(params.items()))
    entry = cache.get(key)
    now = time.time()
    if entry and now - entry["ts"] < TTL:
        return entry["data"]
    url = f"{BASE}?{key}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (region-analyzer)"})
        with urllib.request.urlopen(req, timeout=20, context=_SSL_CTX) as r:
            data = json.loads(r.read().decode())
        cache[key] = {"ts": now, "data": data}
        _save_cache()
        return data
    except Exception:
        if entry:  # eski kesh — yo'qdan ko'ra yaxshi
            return entry["data"]
        raise


def _parse_dmy(s: str) -> str:
    d, m, y = s.split(".")
    return f"{y}-{m}-{d}"


def _series_forecast(points, horizon=8):
    """Haftalik seriya [[dd.mm.yyyy, narx],...] -> prognoz keyingi `horizon` hafta."""
    vals = [(i, v) for i, (_, v) in enumerate(points) if v is not None]
    if len(vals) < 6:
        return None
    fc = make_forecast(vals, horizon_years=tuple(range(len(points), len(points) + horizon)))
    if not fc:
        return None
    last_date = datetime.strptime(points[-1][0], "%d.%m.%Y")
    out = []
    for j, p in enumerate(fc["points"], 1):
        d = last_date + timedelta(weeks=j)
        out.append({"date": d.strftime("%d.%m.%Y"), "value": round(p["value"]),
                    "low": round(p["low"]), "high": round(p["high"])})
    return {"method": fc["method"], "method_label": fc["method_label"],
            "backtest_mape": fc["backtest_mape"], "points": out}


def get_overview() -> dict:
    """Barcha mahsulotlar: joriy narx, haftalik o'zgarish, qisqa tarix + CPI."""
    d = _fetch({"region_id": REGION_ID})
    meta = d["global_metadata"]
    products = []
    for p in d["charts"]["product_chart"]["data"]:
        products.append({
            "product_id": p["product_id"], "name": p["name"],
            "price": p["actual"], "prev": p["prev"],
            "change_pct": p["change_pct"],
            "history": [{"date": h["date"], "value": h.get("value") or h.get("price")}
                        for h in (p.get("history") or [])],
        })
    cpi = None
    for r in d["charts"].get("cpi_region_summary_chart", {}).get("data", []):
        if r.get("region_id") == REGION_ID:
            cpi = {"current": r["current"], "previous": r["previous"],
                   "change": r["change"],
                   "history": r.get("history", [])[-24:]}
    return {"date": meta["filters"]["date"], "date_visual": meta["interface_text"]["date_visual"],
            "region": "Toshkent viloyati", "products": products, "cpi": cpi}


def get_product(product_id: int, with_forecast: bool = True) -> dict:
    """Bitta mahsulot: viloyat trendi (52 hafta), tumanlar kesimi, prognoz."""
    d = _fetch({"region_id": REGION_ID, "product_id": product_id})
    meta = d["global_metadata"]
    name = meta["interface_text"]["product_name"]

    region_series = []
    rs = d["charts"]["linegraph_region_chart"]["data"]["series"]
    if rs:
        region_series = rs[0]["data"]

    districts = []
    for x in d["charts"]["district_chart"]["data"]:
        districts.append({"district_id": x["district_id"], "name": x["district_name"],
                          "price": x["actual"], "prev": x["prev"],
                          "change_pct": x["change_pct"]})
    district_series = [
        {"name": s["name"], "data": s["data"]}
        for s in d["charts"]["linegraph_district_chart"]["data"]["series"]
    ]

    fc = _series_forecast(region_series) if (with_forecast and region_series) else None

    # trend statistikasi
    stats = {}
    vals = [v for _, v in region_series if v is not None]
    if vals:
        cur, first = vals[-1], vals[0]
        mn, mx = min(vals), max(vals)
        stats = {
            "current": cur, "year_change_pct": round((cur - first) / first * 100, 1) if first else None,
            "min": mn, "max": mx,
            "volatility_pct": round((mx - mn) / (sum(vals) / len(vals)) * 100, 1),
        }
        if len(vals) >= 5:
            stats["month_change_pct"] = round((cur - vals[-5]) / vals[-5] * 100, 1) if vals[-5] else None
    if districts:
        ds = sorted(districts, key=lambda x: x["price"])
        stats["cheapest"] = {"name": ds[0]["name"], "price": ds[0]["price"]}
        stats["dearest"] = {"name": ds[-1]["name"], "price": ds[-1]["price"]}
        if ds[0]["price"]:
            stats["district_spread_pct"] = round((ds[-1]["price"] - ds[0]["price"]) / ds[0]["price"] * 100, 1)

    return {"product_id": product_id, "name": name,
            "date": meta["filters"]["date"], "date_visual": meta["interface_text"]["date_visual"],
            "region_series": region_series, "districts": districts,
            "district_series": district_series, "forecast": fc, "stats": stats}


# ---- NLU uchun mahsulot aliaslari (simplify qilingan lotin) ----
PRODUCT_ALIASES = {
    34: ["mol goshti", "mol gusht", "govyadina", "goshti", "gosht"],
    22: ["qoy goshti", "qoy gusht", "baranina"],
    35: ["tovuq goshti", "tovuq", "kurica", "parranda goshti"],
    36: ["baliq", "riba"],
    10: ["tuhum", "tuxum", "yayco"],
    23: ["sut", "moloko"],
    41: ["sariyog", "maslo", "sliv yog"],
    37: ["pahta yogi", "paxta yogi"],
    38: ["kungaboqar yogi", "osimlik yogi", "kungaboqar"],
    21: ["non", "hleb", "1 navli undan non"],
    39: ["un oliy", "oliy nav un", "muka"],
    40: ["un 1 nav", "birinchi nav un", "un"],
    19: ["guruch", "ris"],
    33: ["shakar", "sahar", "qand"],
    31: ["piyoz", "luk"],
    32: ["kartoshka", "kartofel"],
    29: ["sabzi", "morkov"],
    26: ["karam", "kapusta"],
    3:  ["pomidor", "tomat"],
    27: ["bodring", "ogurec"],
    28: ["baqlajon", "baklajan"],
    9:  ["bulgor qalampiri", "qalampir", "perec"],
    30: ["sarimsoq", "chesnok"],
    1:  ["olma", "yabloko"],
    25: ["nok", "grusha"],
    24: ["limon"],
    5:  ["loviya", "fasol"],
    6:  ["nohat", "noxat"],
    7:  ["mosh"],
}

PRICE_KEYWORDS = ["narh", "narx", "qimmat", "arzon", "qancha turadi", "bozor", "narhlar",
                  "inflyaciya", "inflyatsiya", "cpi", "qimmatlash", "arzonlash", "cena"]


def detect_products(query_simplified: str) -> list:
    """Simplify qilingan so'rovdan mahsulot id larini topadi."""
    import difflib
    found = []
    qtok = query_simplified.split()
    for pid, aliases in PRODUCT_ALIASES.items():
        for a in aliases:
            if " " in a:
                if a in query_simplified:
                    found.append((len(a.split()) * 2, pid))
                    break
            elif any(t == a or (len(a) >= 5 and t.startswith(a)) or
                     (len(t) >= 5 and len(a) >= 5 and
                      difflib.SequenceMatcher(None, t, a).ratio() > 0.9)
                     for t in qtok):
                found.append((1, pid))
                break
    found.sort(reverse=True)
    seen, out = set(), []
    for _, pid in found:
        if pid not in seen:
            seen.add(pid)
            out.append(pid)
    return out


def is_price_query(query_simplified: str) -> bool:
    return any(k in query_simplified for k in PRICE_KEYWORDS) or bool(detect_products(query_simplified))
