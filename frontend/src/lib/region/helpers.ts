/* Toshkent viloyati hududiy analitik platforma — yordamchi funksiyalar.
 * region_analyzer/frontend/app.js dan ko'chirilgan (mantiq o'zgarmagan). */
/* eslint-disable @typescript-eslint/no-explicit-any */

export const COLORS = [
  "#2563eb", "#06b6d4", "#8b5cf6", "#f59e0b",
  "#10b981", "#ef4444", "#ec4899", "#64748b",
];

export function fmt(v: any): string {
  if (v == null) return "—";
  const a = Math.abs(v);
  if (a >= 1e6) return (v / 1e6).toFixed(2) + " mln";
  if (a >= 1000) return v.toLocaleString("ru-RU", { maximumFractionDigits: 0 });
  if (a >= 100) return v.toLocaleString("ru-RU", { maximumFractionDigits: 1 });
  return v.toLocaleString("ru-RU", { maximumFractionDigits: 2 });
}

// DB nomlari -> geojson poligon nomlari (tumanlar)
export const GEO_NAME: Record<string, string> = {
  "Bekobod tumani": "Bekobod", "Bo'ka tumani": "Bo'ka", "Bo'stonliq tumani": "Bo'stonliq",
  "Qibray tumani": "Qibray", "Quyi Chirchiq tumani": "Quyichirchiq",
  "Oqqo'rg'on tumani": "Oqqo'rg'on", "Ohangaron tumani": "Ohangaron",
  "Parkent tumani": "Parkent", "Piskent tumani": "Piskent",
  "O'rta Chirchiq tumani": "O'rtachirchiq", "Yuqori Chirchiq tumani": "Yuqorichirchiq",
  "Yangiyo'l tumani": "Yangiyo'l",
};
export const GEO_NAME_REV: Record<string, string> = Object.fromEntries(
  Object.entries(GEO_NAME).map(([k, v]) => [v, k]),
);

// shaharlar poligonsiz — koordinatali markerlar
export const CITY_COORDS: Record<string, [number, number]> = {
  "Angren shahri": [70.143, 41.016], "Bekobod shahri": [69.270, 40.221],
  "Olmaliq shahri": [69.598, 40.847], "Ohangaron shahri": [69.638, 40.907],
  "Nurafshon shahri": [69.359, 41.043], "Chirchiq shahri": [69.582, 41.469],
};

// semantik rang shkalalari (5 sinf)
export const MAP_SCALE_GOOD_HIGH = ["#dbeafe", "#93c5fd", "#60a5fa", "#2563eb", "#1e3a8a"];
export const MAP_SCALE_BAD_HIGH = ["#4ade80", "#a3e635", "#facc15", "#fb923c", "#dc2626"];

// kvantil sinflar: ranglar teng taqsimlanadi
export function quantilePieces(vals: number[], colors: string[]): any[] {
  const v = [...vals].sort((a, b) => a - b);
  const q = (p: number) => {
    const idx = (v.length - 1) * p, lo = Math.floor(idx), hi = Math.ceil(idx);
    return v[lo] + (v[hi] - v[lo]) * (idx - lo);
  };
  let edges = [v[0], q(0.2), q(0.4), q(0.6), q(0.8), v[v.length - 1]];
  edges = edges.filter((e, i) => i === 0 || e > edges[i - 1] + 1e-12);
  const pieces: any[] = [];
  for (let i = edges.length - 2; i >= 0; i--) {
    const isLast = i === edges.length - 2;
    pieces.push({
      gte: edges[i], [isLast ? "lte" : "lt"]: edges[i + 1],
      label: `${fmt(edges[i])} – ${fmt(edges[i + 1])}`,
      color: colors[Math.round(i * (colors.length - 1) / Math.max(1, edges.length - 2))],
    });
  }
  return pieces;
}

let geoReady: Promise<boolean> | null = null;
// GeoJSON ni bir marta yuklab, echarts ga ro'yxatdan o'tkazadi.
export async function ensureToshkentMap(echarts: any): Promise<boolean> {
  if (!geoReady) {
    geoReady = fetch("/region/toshkent_geo.json")
      .then((r) => r.json())
      .then((gj) => {
        echarts.registerMap("toshkent", gj);
        return true;
      });
  }
  return geoReady;
}

export const INTENT_UZ: Record<string, string> = {
  rank: "Reyting tahlili", compare: "Taqqoslash", forecast: "Prognoz",
  trend: "Trend tahlili", overview: "Umumiy ko'rinish", price: "Narx tahlili",
  map: "Xarita ko'rinishi", grp: "ЯҲМ tahlili",
};

export const KIND_UZ: Record<string, [string, string]> = {
  series_fix: ["Seriya tuzatildi", "background:#ecfdf5;color:#059669"],
  point_fix: ["Yillik nuqta tuzatildi", "background:#eff6ff;color:#2563eb"],
  suspect: ["Shubhali (tekshirish kerak)", "background:#fff7ed;color:#ea580c"],
};
