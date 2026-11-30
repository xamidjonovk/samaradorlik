# -*- coding: utf-8 -*-
"""Prognoz dvigateli: 5 yillik seriya asosida 2026–2027 bashorati.

Uch model raqobatlashadi — chiziqli trend (OLS), Holt ikki parametrli
eksponensial silliqlash va geometrik o'sish (CAGR). Tanlov leave-last-out
backtest xatosi bo'yicha. Ishonch oralig'i qoldiqlar sigmasidan (80%).

region_analyzer dan ko'chirilgan (o'zgartirilmagan mantiq).
"""
import math
from typing import Optional


def _ols(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return my, 0.0
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return my - b * mx, b


def _fc_linear(years, vals, horizon):
    a, b = _ols(years, vals)
    return [a + b * y for y in horizon]


def _fc_holt(years, vals, horizon):
    best = None
    for alpha in (0.3, 0.5, 0.7, 0.9):
        for beta in (0.1, 0.3, 0.5):
            level, trend = vals[0], vals[1] - vals[0] if len(vals) > 1 else 0.0
            err = 0.0
            for i in range(1, len(vals)):
                pred = level + trend
                err += (vals[i] - pred) ** 2
                new_level = alpha * vals[i] + (1 - alpha) * (level + trend)
                trend = beta * (new_level - level) + (1 - beta) * trend
                level = new_level
            if best is None or err < best[0]:
                best = (err, alpha, beta)
    _, alpha, beta = best
    level, trend = vals[0], vals[1] - vals[0] if len(vals) > 1 else 0.0
    for i in range(1, len(vals)):
        new_level = alpha * vals[i] + (1 - alpha) * (level + trend)
        trend = beta * (new_level - level) + (1 - beta) * trend
        level = new_level
    last_year = years[-1]
    return [level + trend * (y - last_year) for y in horizon]


def _fc_cagr(years, vals, horizon):
    if vals[0] <= 0 or vals[-1] <= 0:
        return None
    span = years[-1] - years[0]
    if span <= 0:
        return None
    g = (vals[-1] / vals[0]) ** (1 / span)
    # juda keskin o'sishni yumshatamiz (damping)
    g = 1 + (g - 1) * 0.85
    last = vals[-1]
    return [last * g ** (y - years[-1]) for y in horizon]


_METHODS = {"linear": _fc_linear, "holt": _fc_holt, "cagr": _fc_cagr}
_METHOD_LABELS = {
    "linear": "Chiziqli trend (OLS)",
    "holt": "Holt eksponensial silliqlash",
    "cagr": "Geometrik o'sish (CAGR, damped)",
}


def forecast(points: list, horizon_years=(2026, 2027), unit: Optional[str] = None) -> Optional[dict]:
    """points: [(year, value), ...] — kamida 3 nuqta kerak."""
    pts = sorted((y, v) for y, v in points if v is not None)
    if len(pts) < 3:
        return None
    years = [p[0] for p in pts]
    vals = [float(p[1]) for p in pts]

    # backtest: oxirgi nuqtani yashirib, qaysi model aniqroq topishini tekshiramiz
    scores = {}
    for name, fn in _METHODS.items():
        try:
            pred = fn(years[:-1], vals[:-1], [years[-1]])
        except Exception:
            pred = None
        if pred is None:
            continue
        denom = abs(vals[-1]) if vals[-1] else 1.0
        scores[name] = abs(pred[0] - vals[-1]) / denom
    if not scores:
        return None
    best = min(scores, key=scores.get)
    fc = _METHODS[best](years, vals, list(horizon_years))
    if fc is None:
        best = "linear"
        fc = _fc_linear(years, vals, list(horizon_years))

    # qoldiq sigma — fit bo'yicha
    fit = _METHODS[best](years, vals, years) or vals
    resid = [v - f for v, f in zip(vals, fit)]
    sigma = math.sqrt(sum(r * r for r in resid) / max(1, len(resid) - 1)) if len(resid) > 1 else 0.0

    is_pct = unit is not None and "%" in unit
    nonneg = all(v >= 0 for v in vals)

    def clamp(v):
        if is_pct:
            v = max(0.0, min(100.0, v))
        elif nonneg:
            v = max(0.0, v)
        return v

    out = []
    for i, y in enumerate(horizon_years):
        z = 1.28 * sigma * math.sqrt(i + 1)
        out.append({
            "year": y,
            "value": round(clamp(fc[i]), 4),
            "low": round(clamp(fc[i] - z), 4),
            "high": round(clamp(fc[i] + z), 4),
        })
    cagr = None
    if vals[0] > 0 and vals[-1] > 0 and years[-1] > years[0]:
        cagr = round(((vals[-1] / vals[0]) ** (1 / (years[-1] - years[0])) - 1) * 100, 2)
    return {
        "method": best,
        "method_label": _METHOD_LABELS[best],
        "backtest_mape": round(scores.get(best, 0) * 100, 2),
        "cagr_pct": cagr,
        "points": out,
    }
