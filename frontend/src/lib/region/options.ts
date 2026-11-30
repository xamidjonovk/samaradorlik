/* ECharts option quruvchilar — region_analyzer/frontend/app.js dan ko'chirilgan.
 * Har bir funksiya tayyor echarts `option` obyektini qaytaradi. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import {
  COLORS, fmt, GEO_NAME, GEO_NAME_REV, CITY_COORDS,
  MAP_SCALE_GOOD_HIGH, MAP_SCALE_BAD_HIGH, quantilePieces,
} from "./helpers";

export function baseAxis(years: any[]): any {
  return {
    grid: { left: 10, right: 16, top: 36, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis", backgroundColor: "rgba(255,255,255,.96)", borderColor: "#e2e8f0", textStyle: { color: "#0f172a", fontSize: 12 } },
    xAxis: { type: "category", data: years, axisLine: { lineStyle: { color: "#cbd5e1" } }, axisLabel: { color: "#64748b" } },
    yAxis: { type: "value", scale: true, splitLine: { lineStyle: { color: "rgba(148,163,184,.18)" } }, axisLabel: { color: "#64748b", formatter: (v: any) => fmt(v) } },
  };
}

export function sparkOption(pts: any[], goodDir: boolean): any {
  return {
    grid: { left: 0, right: 0, top: 4, bottom: 0 },
    xAxis: { type: "category", show: false, data: pts.map((p) => p.year) },
    yAxis: { type: "value", show: false, scale: true },
    series: [{
      type: "line", data: pts.map((p) => p.value), smooth: true, symbol: "none",
      lineStyle: { width: 2, color: goodDir ? "#059669" : "#dc2626" },
      areaStyle: { opacity: 0.12, color: goodDir ? "#059669" : "#dc2626" },
    }],
  };
}

// trend + forecast band (indicator modal, forecast tab, map side panel)
export function forecastOption(d: any, seriesName?: string): any {
  const hist = d.points.filter((p: any) => p.value != null);
  const histYears = hist.map((p: any) => p.year);
  const fc = d.forecast;
  const years = [...histYears, ...(fc ? fc.points.map((p: any) => p.year) : [])];
  const histData = years.map((y: any) => {
    const p = hist.find((h: any) => h.year === y);
    return p ? p.value : null;
  });
  const series: any[] = [{
    name: seriesName || "Fakt", type: "line", data: histData, smooth: true, symbolSize: 8,
    itemStyle: { color: "#2563eb" }, lineStyle: { width: 3 },
    areaStyle: { opacity: 0.07, color: "#2563eb" },
  }];
  if (fc) {
    const lastIdx = histYears.length - 1;
    const fcData = years.map((y: any, i: number) => {
      if (i === lastIdx) return hist[lastIdx].value;
      const p = fc.points.find((f: any) => f.year === y);
      return p ? p.value : null;
    });
    const lowData = years.map((y: any, i: number) => {
      if (i === lastIdx) return hist[lastIdx].value;
      const p = fc.points.find((f: any) => f.year === y); return p ? p.low : null;
    });
    const bandData = years.map((y: any, i: number) => {
      if (i === lastIdx) return 0;
      const p = fc.points.find((f: any) => f.year === y); return p ? p.high - p.low : null;
    });
    series.push(
      { name: "Prognoz", type: "line", data: fcData, smooth: true, symbolSize: 8,
        itemStyle: { color: "#06b6d4" }, lineStyle: { width: 3, type: "dashed", color: "#06b6d4" } },
      { name: "quyi", type: "line", data: lowData, stack: "band", symbol: "none",
        lineStyle: { opacity: 0 }, tooltip: { show: false } },
      { name: "Ishonch oralig'i", type: "line", data: bandData, stack: "band", symbol: "none",
        lineStyle: { opacity: 0 }, areaStyle: { color: "rgba(6,182,212,.16)" } },
    );
  }
  return {
    ...baseAxis(years),
    legend: { top: 0, data: series.filter((s) => s.name !== "quyi").map((s) => s.name) },
    series,
  };
}

export function rankOption(rk: any, highlight?: string | null): any {
  const items = [...rk.items].map((i: any) => ({ ...i, name_lat: i.name_lat || i.name }))
    .sort((a: any, b: any) => a.value - b.value);
  return {
    grid: { left: 10, right: 40, top: 8, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
    xAxis: { type: "value", splitLine: { lineStyle: { color: "rgba(148,163,184,.18)" } }, axisLabel: { formatter: (v: any) => fmt(v), color: "#64748b" } },
    yAxis: { type: "category", data: items.map((i: any) => i.name_lat), axisLabel: { color: "#334155", fontSize: 11.5 } },
    series: [{
      type: "bar", data: items.map((i: any) => ({
        value: i.value,
        itemStyle: {
          borderRadius: [0, 4, 4, 0],
          color: i.name_lat === highlight ? "#f59e0b" : "#2563eb",
        },
      })),
      label: { show: true, position: "right", formatter: (p: any) => fmt(p.value), color: "#475569", fontSize: 11 },
      barWidth: "62%",
    }],
  };
}

export function heatmapOption(mx: any): any {
  const names = Object.keys(mx.data);
  const heat: any[] = [];
  names.forEach((n: string, yi: number) => mx.years.forEach((y: any, xi: number) => {
    const v = mx.data[n][y];
    if (v != null) heat.push([xi, yi, v]);
  }));
  const vals = heat.map((h) => h[2]);
  return {
    grid: { left: 10, right: 16, top: 8, bottom: 50, containLabel: true },
    tooltip: { formatter: (p: any) => `${names[p.value[1]]} · ${mx.years[p.value[0]]}: <b>${fmt(p.value[2])}</b>` },
    xAxis: { type: "category", data: mx.years, axisLabel: { color: "#64748b" } },
    yAxis: { type: "category", data: names, axisLabel: { color: "#334155", fontSize: 11 } },
    visualMap: {
      min: Math.min(...vals), max: Math.max(...vals), calculable: true, orient: "horizontal",
      left: "center", bottom: 0, inRange: { color: ["#e0f2fe", "#38bdf8", "#1d4ed8"] }, textStyle: { color: "#64748b" },
    },
    series: [{ type: "heatmap", data: heat, label: { show: false }, emphasis: { itemStyle: { shadowBlur: 8 } } }],
  };
}

// interaktiv choropleth xarita + label scaler
export function geoMapBuild(items: any[], indicator: any, opts: any = {}) {
  const byName: Record<string, any> = {}, rankByName: Record<string, number> = {};
  items.forEach((i: any) => { byName[i.name_lat || i.name] = i.value; });
  const lib = opts.lower_is_better;
  const sorted = [...items].filter((i: any) => i.value != null)
    .sort((a: any, b: any) => (lib ? a.value - b.value : b.value - a.value));
  sorted.forEach((i: any, idx: number) => { rankByName[i.name_lat || i.name] = idx + 1; });
  const unit = indicator.unit ? ` ${indicator.unit}` : "";

  const distData = Object.entries(GEO_NAME).map(([db, geo]) => ({
    name: geo, value: byName[db] ?? null, dbName: db,
  }));
  const cityData = Object.entries(CITY_COORDS)
    .filter(([db]) => byName[db] != null)
    .map(([db, coord]) => ({ name: db, value: [...coord, byName[db]] }));
  const vals = items.map((i: any) => i.value).filter((v: any) => v != null);
  const mn = Math.min(...vals), mx = Math.max(...vals);

  const distLabel = (sz: number) => ({
    show: true, fontSize: sz, fontWeight: 600, color: "#0f172a",
    textBorderColor: "#ffffff", textBorderWidth: 3, lineHeight: sz + 4,
    formatter: (p: any) => {
      const v = byName[GEO_NAME_REV[p.name]];
      if (v == null) return `{na|${p.name}}`;
      return sz >= 13 ? `${p.name}\n{v|${fmt(v)}}` : p.name;
    },
    rich: {
      v: { fontSize: Math.max(10, sz - 1), fontWeight: 700, color: "#1e293b", textBorderColor: "#ffffff", textBorderWidth: 3 },
      na: { fontSize: Math.max(9, sz - 2), color: "#94a3b8", textBorderColor: "#ffffff", textBorderWidth: 2.5 },
    },
  });

  const tooltipFmt = (p: any) => {
    const isCity = p.seriesType === "effectScatter";
    const v = isCity ? p.value[2] : p.value;
    const nm = isCity ? p.name : (GEO_NAME_REV[p.name] || p.name);
    if (v == null || isNaN(v)) return `<b>${nm}</b><br><span style="color:#94a3b8">ma'lumot yo'q</span>`;
    const rk = rankByName[nm];
    return `<div style="font-weight:700;font-size:13px;margin-bottom:3px">${nm}</div>
      <div style="color:#475569">${indicator.name_lat}</div>
      <div style="font-size:16px;font-weight:700;color:#1d4ed8">${fmt(v)}<span style="font-size:11px;color:#64748b">${unit}</span></div>
      ${rk ? `<div style="margin-top:3px;color:#64748b;font-size:11.5px">Reyting: <b>#${rk}</b> / ${sorted.length}${lib ? " (past = yaxshi)" : ""}</div>` : ""}`;
  };

  const baseFs = opts.labelSize || 12;
  const option = {
    tooltip: {
      backgroundColor: "rgba(255,255,255,.98)", borderColor: "#e2e8f0",
      padding: [10, 14], extraCssText: "box-shadow:0 8px 24px rgba(15,23,42,.12);border-radius:12px",
      textStyle: { color: "#0f172a", fontSize: 12.5 }, formatter: tooltipFmt,
    },
    visualMap: {
      type: "piecewise", orient: "vertical", left: 10, bottom: 14,
      pieces: quantilePieces(vals, lib ? MAP_SCALE_BAD_HIGH : MAP_SCALE_GOOD_HIGH),
      itemWidth: 22, itemHeight: 14, itemGap: 5, itemSymbol: "roundRect",
      textStyle: { color: "#334155", fontSize: 11.5, fontWeight: 600 },
      backgroundColor: "rgba(255,255,255,.82)", borderRadius: 12, padding: [10, 12],
      seriesIndex: [0, 1],
    },
    geo: {
      map: "toshkent", roam: true, zoom: opts.zoom || 1.0,
      layoutCenter: ["52%", "50%"], layoutSize: "96%",
      scaleLimit: { min: 0.8, max: 8 },
      label: distLabel(baseFs),
      itemStyle: { borderColor: "#ffffff", borderWidth: 1.8, areaColor: "#eef2f7", shadowColor: "rgba(30,64,175,.22)", shadowBlur: 18, shadowOffsetY: 8 },
      emphasis: { label: { fontSize: baseFs + 2, fontWeight: 700, color: "#0f172a", textBorderColor: "#fff", textBorderWidth: 3.5 },
        itemStyle: { areaColor: "#fbbf24", borderColor: "#fff", borderWidth: 2.2, shadowColor: "rgba(245,158,11,.45)", shadowBlur: 24 } },
      select: { label: { fontWeight: 700 }, itemStyle: { areaColor: "#f59e0b" } },
    },
    series: [
      { type: "map", geoIndex: 0, map: "toshkent", data: distData },
      { type: "effectScatter", coordinateSystem: "geo", data: cityData, zlevel: 2,
        symbolSize: (v: any) => 16 + 12 * ((v[2] - mn) / Math.max(1e-9, mx - mn)),
        rippleEffect: { brushType: "stroke", scale: 2.4 },
        label: { show: true, position: "bottom", distance: 4, fontSize: baseFs - 1, fontWeight: 700, color: "#0f172a", textBorderColor: "#fff", textBorderWidth: 3,
          formatter: (p: any) => `${p.name.replace(" shahri", "")} · ${fmt(p.value[2])}` },
        itemStyle: { borderColor: "#ffffff", borderWidth: 2, shadowColor: "rgba(15,23,42,.35)", shadowBlur: 10 } },
    ],
  };

  const makeUpdateLabels = (chart: any) => () => {
    const z = chart.getOption().geo[0].zoom || 1;
    const fs = Math.round(Math.min(20, Math.max(11, baseFs * Math.pow(z, 0.5))));
    chart.setOption({ geo: { label: distLabel(fs) }, series: [{}, { label: { fontSize: Math.max(10, fs - 1) } }] });
  };

  return { option, makeUpdateLabels };
}

// ------- narx (price) charts -------
export function priceTrendOption(series: any[], fcData: any, name?: string): any {
  const hist = series.filter((p: any) => p[1] != null);
  const dates = hist.map((p: any) => p[0]);
  const fcDates = fcData ? fcData.points.map((p: any) => p.date) : [];
  const allDates = [...dates, ...fcDates];
  const histVals = allDates.map((d: any, i: number) => (i < dates.length ? hist[i][1] : null));
  const chSeries: any[] = [{
    name: name || "Narx", type: "line", data: histVals, smooth: true, symbol: "none",
    itemStyle: { color: "#2563eb" }, lineStyle: { width: 2.5 }, areaStyle: { opacity: 0.06, color: "#2563eb" },
  }];
  if (fcData) {
    const li = dates.length - 1;
    const fcVals = allDates.map((d: any, i: number) => (i === li ? hist[li][1] : i > li ? fcData.points[i - dates.length].value : null));
    const lowVals = allDates.map((d: any, i: number) => (i === li ? hist[li][1] : i > li ? fcData.points[i - dates.length].low : null));
    const bandVals = allDates.map((d: any, i: number) => (i === li ? 0 : i > li ? fcData.points[i - dates.length].high - fcData.points[i - dates.length].low : null));
    chSeries.push(
      { name: "Prognoz", type: "line", data: fcVals, smooth: true, symbol: "none", itemStyle: { color: "#06b6d4" }, lineStyle: { width: 2.5, type: "dashed", color: "#06b6d4" } },
      { name: "quyi", type: "line", data: lowVals, stack: "pband", symbol: "none", lineStyle: { opacity: 0 }, tooltip: { show: false } },
      { name: "Ishonch oralig'i", type: "line", data: bandVals, stack: "pband", symbol: "none", lineStyle: { opacity: 0 }, areaStyle: { color: "rgba(6,182,212,.15)" } },
    );
  }
  return {
    ...baseAxis(allDates),
    xAxis: { type: "category", data: allDates, axisLabel: { color: "#64748b", interval: Math.ceil(allDates.length / 9) } },
    legend: { top: 0, data: chSeries.filter((s) => s.name !== "quyi").map((s) => s.name) },
    series: chSeries,
  };
}

export function priceDistrictsOption(items: any[]): any {
  const sorted = [...items].sort((a: any, b: any) => a.price - b.price);
  return {
    grid: { left: 10, right: 50, top: 8, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, formatter: (ps: any) => `${ps[0].name}: <b>${fmt(ps[0].value)} so'm</b>` },
    xAxis: { type: "value", scale: true, splitLine: { lineStyle: { color: "rgba(148,163,184,.18)" } }, axisLabel: { formatter: (v: any) => fmt(v), color: "#64748b" } },
    yAxis: { type: "category", data: sorted.map((i: any) => i.name), axisLabel: { color: "#334155", fontSize: 11.5 } },
    series: [{
      type: "bar", barWidth: "62%",
      data: sorted.map((i: any) => ({ value: i.price, itemStyle: { borderRadius: [0, 4, 4, 0], color: "#2563eb" } })),
      label: { show: true, position: "right", formatter: (p: any) => fmt(p.value), color: "#475569", fontSize: 11 },
    }],
  };
}

export function moversOption(products: any[]): any {
  const items = [...products].sort((a: any, b: any) => a.change_pct - b.change_pct);
  return {
    grid: { left: 10, right: 46, top: 8, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, formatter: (ps: any) => { const it = items[ps[0].dataIndex]; return `${it.name}: <b>${it.change_pct > 0 ? "+" : ""}${it.change_pct}%</b> (${fmt(it.price)} so'm)`; } },
    xAxis: { type: "value", splitLine: { lineStyle: { color: "rgba(148,163,184,.18)" } }, axisLabel: { formatter: "{value}%", color: "#64748b" } },
    yAxis: { type: "category", data: items.map((i: any) => i.name), axisLabel: { color: "#334155", fontSize: 10.5 } },
    series: [{
      type: "bar", barWidth: "60%",
      data: items.map((i: any) => ({ value: i.change_pct, itemStyle: { borderRadius: i.change_pct >= 0 ? [0, 8, 8, 0] : [8, 0, 0, 8], color: i.change_pct > 0 ? "#dc2626" : i.change_pct < 0 ? "#059669" : "#94a3b8" } })),
      label: { show: true, position: "right", formatter: (p: any) => (p.value > 0 ? "+" : "") + p.value + "%", color: "#475569", fontSize: 10.5 },
    }],
  };
}

// multi-territory trend (AI widget + forecast)
export function trendOption(seriesIn: any[], years: any[], withForecast: boolean): any {
  const series: any[] = [];
  seriesIn.forEach((s: any, i: number) => {
    series.push({ name: s.territory, type: "line", smooth: true, symbolSize: 7,
      itemStyle: { color: COLORS[i % COLORS.length] }, lineStyle: { width: 3 },
      data: years.map((y: any) => (s.points.find((p: any) => p.year === y) || {}).value ?? null) });
    if (s.forecast) {
      const lastY = Math.max(...s.points.filter((p: any) => p.value != null).map((p: any) => p.year));
      const lastV = (s.points.find((p: any) => p.year === lastY) || {}).value;
      series.push({ name: s.territory + " prognoz", type: "line", smooth: true, symbolSize: 7,
        itemStyle: { color: COLORS[i % COLORS.length] }, lineStyle: { width: 2.5, type: "dashed", color: COLORS[i % COLORS.length] },
        data: years.map((y: any) => (y === lastY ? lastV : (s.forecast.points.find((p: any) => p.year === y) || {}).value ?? null)) });
    }
  });
  void withForecast;
  return { ...baseAxis(years), legend: { top: 0, type: "scroll" }, series };
}

// overview combo charts
export function econComboOption(years: any[], kpis: any[]): any {
  const by = (n: string) => kpis.find((k: any) => k.label === n);
  const eco = ["Sanoat", "Qishloq xo'jaligi", "Investitsiyalar"].map((n, i) => {
    const k = by(n);
    return k && { name: n, type: i === 2 ? "bar" : "line", smooth: true, symbolSize: 7,
      itemStyle: { color: COLORS[i] }, barWidth: 18,
      data: years.map((y: any) => (k.series.find((p: any) => p.year === y) || {}).value ?? null) };
  }).filter(Boolean);
  return { ...baseAxis(years), legend: { top: 0, textStyle: { color: "#475569" } }, series: eco };
}

export function socialComboOption(years: any[], kpis: any[]): any {
  const by = (n: string) => kpis.find((k: any) => k.label === n);
  const soc = ["Ishsizlik", "Kambag'allik"].map((n, i) => {
    const k = by(n);
    return k && { name: n + " %", type: "line", smooth: true, symbolSize: 7,
      itemStyle: { color: [COLORS[5], COLORS[3]][i] }, areaStyle: { opacity: 0.08 },
      data: years.map((y: any) => (k.series.find((p: any) => p.year === y) || {}).value ?? null) };
  }).filter(Boolean);
  return { ...baseAxis(years), legend: { top: 0 }, series: soc };
}

export function miniOption(pts: any[]): any {
  return {
    ...baseAxis(pts.map((p: any) => p.year)),
    series: [{ type: pts.length > 2 ? "line" : "bar", data: pts.map((p: any) => p.value), smooth: true,
      symbolSize: 6, itemStyle: { color: COLORS[0] }, areaStyle: { opacity: 0.1, color: COLORS[0] }, barWidth: 26 }],
  };
}

/* ─────────────────────────────────────────────────────────────────────────
 * ЯҲМ (Gross Regional Product) — Toshkent_region.pdf grafiklari
 * ───────────────────────────────────────────────────────────────────────── */

// GRP tarkibi: sektorlar bo'yicha 2025 vs 2026 (mlrd so'm), guruhlangan gorizontal bar
export function grpCompositionOption(rows: any[]): any {
  const data = rows.filter((r) => !r.child);
  const names = data.map((r) => r.sector_lat);
  return {
    grid: { left: 10, right: 24, top: 40, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" },
      valueFormatter: (v: any) => fmt(v) + " mlrd so'm" },
    legend: { top: 6, textStyle: { color: "#475569", fontSize: 11 } },
    xAxis: { type: "value", axisLabel: { color: "#64748b", formatter: (v: any) => fmt(v) },
      splitLine: { lineStyle: { color: "rgba(148,163,184,.18)" } } },
    yAxis: { type: "category", data: names, inverse: true,
      axisLabel: { color: "#334155", fontSize: 11 }, axisLine: { lineStyle: { color: "#cbd5e1" } } },
    series: [
      { name: "2025", type: "bar", data: data.map((r) => r.v2025_bln), itemStyle: { color: "#94a3b8", borderRadius: [0, 4, 4, 0] } },
      { name: "2026", type: "bar", data: data.map((r) => r.v2026_bln), itemStyle: { color: "#2563eb", borderRadius: [0, 4, 4, 0] } },
    ],
  };
}

// Tarmoqlarning real o'sishga qo'shgan hissasi (f.p.) — 2025 vs 2026 guruhlangan bar
export function grpContributionOption(rows: any[]): any {
  const names = rows.map((r) => r.sector_lat);
  return {
    grid: { left: 10, right: 16, top: 40, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" },
      valueFormatter: (v: any) => v + " f.p." },
    legend: { top: 6, textStyle: { color: "#475569", fontSize: 11 } },
    xAxis: { type: "category", data: names, axisLabel: { color: "#334155", fontSize: 11, interval: 0, rotate: 18 },
      axisLine: { lineStyle: { color: "#cbd5e1" } } },
    yAxis: { type: "value", name: "f.p.", nameTextStyle: { color: "#64748b" },
      axisLabel: { color: "#64748b" }, splitLine: { lineStyle: { color: "rgba(148,163,184,.18)" } } },
    series: [
      { name: "2025", type: "bar", data: rows.map((r) => r.fp_2025), itemStyle: { color: "#c7d2fe", borderRadius: [4, 4, 0, 0] } },
      { name: "2026", type: "bar", data: rows.map((r) => r.fp_2026), itemStyle: { color: "#4f46e5", borderRadius: [4, 4, 0, 0] } },
    ],
  };
}

// Investitsiya vs ЯҲМ o'zgarish (bar, mln $) + 1 $ investitsiya qaytimi (line)
export function grpInvestmentOption(series: any[]): any {
  const years = series.map((s) => s.year);
  return {
    grid: { left: 10, right: 16, top: 40, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis", axisPointer: { type: "cross" } },
    legend: { top: 6, textStyle: { color: "#475569", fontSize: 11 } },
    xAxis: { type: "category", data: years, axisLine: { lineStyle: { color: "#cbd5e1" } }, axisLabel: { color: "#64748b" } },
    yAxis: [
      { type: "value", name: "mln $", nameTextStyle: { color: "#64748b" }, axisLabel: { color: "#64748b", formatter: (v: any) => fmt(v) },
        splitLine: { lineStyle: { color: "rgba(148,163,184,.18)" } } },
      { type: "value", name: "qaytim", nameTextStyle: { color: "#64748b" }, axisLabel: { color: "#f59e0b", formatter: (v: any) => v + "×" }, splitLine: { show: false } },
    ],
    series: [
      { name: "Investitsiya", type: "bar", data: series.map((s) => s.invest_mln_usd), itemStyle: { color: "#06b6d4", borderRadius: [4, 4, 0, 0] } },
      { name: "ЯҲМ o'zgarishi", type: "bar", data: series.map((s) => s.grp_change_mln_usd), itemStyle: { color: "#2563eb", borderRadius: [4, 4, 0, 0] } },
      { name: "1 $ → ЯҲМ", type: "line", yAxisIndex: 1, data: series.map((s) => s.invest_to_grp_ratio), smooth: true,
        symbolSize: 8, lineStyle: { width: 3, color: "#f59e0b" }, itemStyle: { color: "#f59e0b" } },
    ],
  };
}

// Oddiy chiziqli grafik (CPI, va h.k.) — bitta seriya, yillik
export function grpLineOption(years: any[], values: any[], name: string, unit = "%", color = "#8b5cf6"): any {
  return {
    ...baseAxis(years),
    tooltip: { trigger: "axis", valueFormatter: (v: any) => fmt(v) + " " + unit },
    series: [{
      name, type: "line", data: values, smooth: true, symbolSize: 8,
      itemStyle: { color }, lineStyle: { width: 3, color },
      areaStyle: { opacity: 0.08, color },
      label: { show: true, position: "top", color: "#475569", fontSize: 11, formatter: (p: any) => fmt(p.value) + unit },
    }],
  };
}

// Qishloq xo'jaligi 1 ga samaradorligi — Toshkent vs Isroil vs Misr (ming $)
export function grpAgriOption(series: any[]): any {
  const years = series.map((s) => s.year);
  const mk = (key: string, name: string, color: string, dashed = false) => ({
    name, type: "line", data: series.map((s: any) => s[key]), smooth: true, symbolSize: 7,
    itemStyle: { color }, lineStyle: { width: 3, color, type: dashed ? "dashed" : "solid" },
  });
  return {
    grid: { left: 10, right: 16, top: 40, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis", valueFormatter: (v: any) => fmt(v) + " ming $" },
    legend: { top: 6, textStyle: { color: "#475569", fontSize: 11 } },
    xAxis: { type: "category", data: years, axisLine: { lineStyle: { color: "#cbd5e1" } }, axisLabel: { color: "#64748b" } },
    yAxis: { type: "value", name: "ming $/ga", nameTextStyle: { color: "#64748b" }, scale: true,
      axisLabel: { color: "#64748b", formatter: (v: any) => fmt(v) }, splitLine: { lineStyle: { color: "rgba(148,163,184,.18)" } } },
    series: [
      mk("tashkent_k_usd", "Toshkent", "#2563eb"),
      mk("israel_k_usd", "Isroil (FAO)", "#10b981", true),
      mk("egypt_k_usd", "Misr (FAO)", "#f59e0b", true),
    ],
  };
}

// Halqa (donut) diagramma — bandlik taркiбi / yashirin iqtisodiyot ulushi
export function grpDonutOption(items: { name: string; value: number }[], centerLabel?: string): any {
  return {
    tooltip: { trigger: "item", valueFormatter: (v: any) => fmt(v) },
    legend: { bottom: 0, textStyle: { color: "#475569", fontSize: 11 } },
    color: COLORS,
    series: [{
      type: "pie", radius: ["48%", "72%"], center: ["50%", "44%"], avoidLabelOverlap: true,
      itemStyle: { borderColor: "#fff", borderWidth: 2 },
      label: { formatter: "{b}\n{d}%", color: "#334155", fontSize: 11 },
      data: items,
      ...(centerLabel ? { emphasis: { label: { show: true } } } : {}),
    }],
    ...(centerLabel ? { graphic: { type: "text", left: "center", top: "40%",
      style: { text: centerLabel, textAlign: "center", fill: "#0f172a", fontSize: 13, fontWeight: 600 } } } : {}),
  };
}

// Gorizontal bar (yashirin iqtisodiyot sektorlari, o'sish maqsadlari)
export function grpHBarOption(items: { name: string; value: number }[], unit = "", color = "#7c3aed"): any {
  return {
    grid: { left: 10, right: 40, top: 16, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: (v: any) => fmt(v) + (unit ? " " + unit : "") },
    xAxis: { type: "value", axisLabel: { color: "#64748b", formatter: (v: any) => fmt(v) }, splitLine: { lineStyle: { color: "rgba(148,163,184,.18)" } } },
    yAxis: { type: "category", data: items.map((i) => i.name), inverse: true,
      axisLabel: { color: "#334155", fontSize: 11 }, axisLine: { lineStyle: { color: "#cbd5e1" } } },
    series: [{
      type: "bar", data: items.map((i) => i.value), itemStyle: { color, borderRadius: [0, 4, 4, 0] },
      label: { show: true, position: "right", color: "#475569", fontSize: 11, formatter: (p: any) => fmt(p.value) + (unit ? " " + unit : "") },
    }],
  };
}
