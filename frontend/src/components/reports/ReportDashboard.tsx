"use client";

/**
 * Hisobot dashboardi — Excel + promtlardan hosil qilingan bloklar.
 *
 * Bu komponent HISOBLAMAYDI: barcha raqamlar backendda, jadval qatorlaridan
 * chiqarilgan (`dashboard_files/dashboard.py`). Bu yerda faqat ko'rinish —
 * shuning uchun raqamning to'g'riligi front bilan back o'rtasida bo'linib
 * ketmaydi.
 *
 * Uch xil blok:
 *   • ko'rsatkichlar — yirik raqam, to'q gradient kartochkada;
 *   • diagrammalar   — promtda so'ralgani (chiziqli/ustunli/doiraviy/maydonli);
 *   • eng yaxshi / eng past — nomlar ro'yxati, ulush chizig'i bilan.
 */

import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { MSIcon } from "@/components/ui/ms-icon";
import { cn } from "@/lib/utils";
import { formatUzNumber, formatUzValue, parseUnitScale } from "@/lib/numberFormat";
import type {
  ReportChart,
  ReportDashboardData,
  ReportKpiTone,
  ReportTable,
} from "@hokimiyat/shared/types";

/** Kartochka gradientlari — to'q fon, oq matn: raqam uzoqdan ham o'qiladi. */
const TONE_CARD: Record<ReportKpiTone, string> = {
  primary: "bg-[linear-gradient(135deg,#4F6BED_0%,#7C3AED_100%)] shadow-[0_14px_30px_-14px_rgba(79,107,237,.75)]",
  success: "bg-[linear-gradient(135deg,#10B981_0%,#0EA5A5_100%)] shadow-[0_14px_30px_-14px_rgba(16,185,129,.75)]",
  warning: "bg-[linear-gradient(135deg,#F59E0B_0%,#F97316_100%)] shadow-[0_14px_30px_-14px_rgba(245,158,11,.75)]",
  danger: "bg-[linear-gradient(135deg,#F43F5E_0%,#E11D48_100%)] shadow-[0_14px_30px_-14px_rgba(244,63,94,.75)]",
  info: "bg-[linear-gradient(135deg,#06B6D4_0%,#3B82F6_100%)] shadow-[0_14px_30px_-14px_rgba(6,182,212,.75)]",
};

const TONE_ICON: Record<ReportKpiTone, string> = {
  primary: "insights",
  success: "trending_up",
  warning: "warning",
  danger: "priority_high",
  info: "bar_chart",
};

/** Diagramma palitrasi — kartochka gradientlari bilan bir oilada. */
const SERIES_COLORS = ["#4F6BED", "#10B981", "#F59E0B", "#F43F5E", "#06B6D4", "#A855F7"];

const CARD = "rounded-[20px] border border-border/50 bg-card p-4 sm:p-5";

function tone(value: string | undefined): ReportKpiTone {
  return (value && value in TONE_CARD ? value : "primary") as ReportKpiTone;
}

/** Izoh bloki ranglari — kartochkalarnikidan yumshoqroq, matn o'qilsin. */
const NOTE_TONE: Record<ReportKpiTone, string> = {
  primary: "border-[#4F6BED]/30 bg-[#4F6BED]/[0.07]",
  success: "border-[#10B981]/30 bg-[#10B981]/[0.07]",
  warning: "border-[#F59E0B]/35 bg-[#F59E0B]/[0.08]",
  danger: "border-[#F43F5E]/30 bg-[#F43F5E]/[0.07]",
  info: "border-[#06B6D4]/30 bg-[#06B6D4]/[0.07]",
};

/** Ta'rifdagi blok turlari — tahrirlagich shu nom bilan murojaat qiladi. */
export type ReportBlockKind = "kpis" | "notes" | "tables" | "charts" | "highlights";

/**
 * Blok + AYNAN o'sha blokning tahrirlagichi.
 *
 * Forma blokning ostida turadi, sahifaning pastida emas: «qaysi kartochkani
 * tahrirlayapman» degan savol umuman tug'ilmasin. Forma ochilganda katak
 * butun qatorni egallaydi (`col-span-full`) — 4 ustunli to'rda siqilgan
 * forma o'qib bo'lmas holga kelardi.
 */
function BlockShell({
  kind,
  index,
  render,
  open,
  children,
}: {
  kind: ReportBlockKind;
  index: number;
  render?: (kind: ReportBlockKind, index: number) => React.ReactNode;
  open?: boolean;
  children: React.ReactNode;
}) {
  // Tahrirlash rejimi yoqilmagan (oddiy ko'rish) — hech qanday qo'shimcha
  // o'ram qo'shilmaydi, ko'rinish avvalgidek qoladi.
  if (!render) return <>{children}</>;
  return (
    <div className={cn("min-w-0 space-y-2", open && "col-span-full")}>
      {children}
      {render(kind, index)}
    </div>
  );
}

export function isDashboardEmpty(data?: ReportDashboardData | null): boolean {
  if (!data) return true;
  return (
    (data.kpis?.length ?? 0) === 0 &&
    (data.highlights?.length ?? 0) === 0 &&
    (data.charts?.length ?? 0) === 0 &&
    (data.tables?.length ?? 0) === 0 &&
    (data.notes?.length ?? 0) === 0
  );
}

/**
 * Mini jadval — nom · reja (prognoz) · amalda · foiz.
 *
 * Foiz backendda hisoblangan va tartiblash ham o'sha yerda bo'lgan: bu yerda
 * faqat ko'rinish. Yashil/qizil `direction` dan keladi, foiz ustunidagi
 * chiziqcha esa 100% ga nisbatan — «rejani bajardimi» degan savolga jadvalni
 * o'qimasdan javob beradi.
 */
function TableBlock({ block }: { block: ReportTable }) {
  const best = block.direction === "best";
  const accent = best ? "#10B981" : "#F43F5E";
  const strong = best
    ? "text-[#047857] dark:text-[#6EE7B7]"
    : "text-[#BE123C] dark:text-[#FDA4AF]";

  const hidden = new Set(block.hidden_columns ?? []);
  const extras = block.extra_columns ?? [];
  // Har bir yashirilgan/qo'shilgan ustun sarlavha va katak tomonida bir xil
  // qoidaga bo'ysunishi uchun kenglik shu yerda bir marta hisoblanadi.
  const numCols =
    1 +
    (hidden.has("plan") ? 0 : 1) +
    (hidden.has("fact") ? 0 : 1) +
    extras.length +
    (hidden.has("percent") ? 0 : 1);
  const th =
    "px-2 py-2 text-right text-[10px] font-semibold uppercase tracking-wide text-muted-foreground";

  return (
    <div
      className={cn(
        "overflow-hidden rounded-[20px] border",
        best
          ? "border-[#10B981]/35 bg-[#10B981]/[0.05]"
          : "border-[#F43F5E]/35 bg-[#F43F5E]/[0.05]",
      )}
    >
      <div className="flex items-center gap-2 px-4 pb-3 pt-4 sm:px-5">
        <span
          className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-white"
          style={{ background: accent }}
        >
          <MSIcon
            name={best ? "trending_up" : "trending_down"}
            className="h-4 w-4"
          />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[13px] font-bold text-[#343C6A] dark:text-foreground">
            {block.title}
          </span>
          {block.sheet && (
            <span className="block truncate text-[10px] text-muted-foreground">
              {block.sheet}
              {block.plan_column && block.fact_column
                ? ` · ${block.plan_column} / ${block.fact_column}`
                : ""}
            </span>
          )}
        </span>
        <span
          className="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold text-white"
          style={{ background: accent }}
        >
          {block.rows.length} ta
        </span>
      </div>

      <div className="overflow-x-auto">
        <table
          className="w-full border-collapse text-[13px]"
          style={{ minWidth: Math.max(420, 180 + numCols * 90) }}
        >
          <thead>
            <tr className="border-y border-border/50 bg-background/50">
              {/* Sarlavhalar ta'rifdan keladi (AI jadvaldan yoki promtdan
                  oladi, foydalanuvchi tahrirlaydi) — bu yerda hech narsa
                  qotirib yozilmagan. */}
              <th className="px-4 py-2 text-left text-[10px] font-semibold uppercase tracking-wide text-muted-foreground sm:px-5">
                {block.category_label || block.category_column || "Nomi"}
              </th>
              {!hidden.has("plan") && (
                <th className={th}>
                  {block.plan_label || block.plan_column || "Reja"}
                </th>
              )}
              {!hidden.has("fact") && (
                <th className={th}>
                  {block.fact_label || block.fact_column || "Amalda"}
                </th>
              )}
              {extras.map((c) => (
                <th key={c.column} className={th}>
                  {c.label || c.column}
                </th>
              ))}
              {!hidden.has("percent") && (
                <th className={cn(th, "px-4 sm:px-5")}>
                  {block.percent_label || "Foiz"}
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {block.rows.map((row, i) => (
              <tr
                key={`${row.name}-${i}`}
                className="border-b border-border/30 last:border-0 hover:bg-background/60"
              >
                <td className="px-4 py-2.5 sm:px-5">
                  <div className="flex items-center gap-2">
                    <span
                      className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[10px] font-bold text-white"
                      style={{ background: accent }}
                    >
                      {i + 1}
                    </span>
                    <span className="min-w-0 truncate font-medium" title={row.name}>
                      {row.name}
                    </span>
                    {/* Qo'lda kiritilgan qator — raqami jadvaldan emas, shuni
                        yashirish o'quvchini chalg'itadi. */}
                    {row.manual && (
                      <span className="shrink-0 rounded-full bg-muted px-1.5 py-px text-[9px] font-semibold uppercase text-muted-foreground">
                        qo&apos;lda
                      </span>
                    )}
                  </div>
                </td>
                {!hidden.has("plan") && (
                  <td
                    className="px-2 py-2.5 text-right tabular-nums text-muted-foreground"
                    title={String(row.plan)}
                  >
                    {formatUzValue(row.plan, block.unit, 1)}
                  </td>
                )}
                {!hidden.has("fact") && (
                  <td
                    className="px-2 py-2.5 text-right font-semibold tabular-nums"
                    title={String(row.fact)}
                  >
                    {formatUzValue(row.fact, block.unit, 1)}
                  </td>
                )}
                {extras.map((c) => {
                  const v = row.extra?.[c.column];
                  return (
                    <td
                      key={c.column}
                      className="px-2 py-2.5 text-right tabular-nums text-muted-foreground"
                      title={v === undefined ? "" : String(v)}
                    >
                      {/* Qo'lda qo'shilgan qatorda qo'shimcha ustun qiymati
                          yo'q — jadvalda 0 emas, chiziqcha turishi kerak. */}
                      {v === undefined ? "—" : formatUzValue(v, block.unit, 1)}
                    </td>
                  );
                })}
                {!hidden.has("percent") && (
                  <td className="px-4 py-2.5 sm:px-5">
                    <div className="flex flex-col items-end gap-1">
                      <span className={cn("text-[13px] font-extrabold tabular-nums", strong)}>
                        {formatUzNumber(row.percent, 1)}%
                      </span>
                      {/* 100% — to'liq kenglik. Undan oshgani kesiladi, lekin
                          raqam yuqorida turgani uchun ma'lumot yo'qolmaydi. */}
                      <span className="h-1.5 w-16 overflow-hidden rounded-full bg-muted">
                        <span
                          className="block h-full rounded-full"
                          style={{
                            width: `${Math.max(4, Math.min(100, Math.abs(row.percent)))}%`,
                            background: accent,
                          }}
                        />
                      </span>
                    </div>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** O'q va tooltipdagi raqamlar ham «300 mlrd» ko'rinishida — jadvaldagidek emas.
 *
 *  O'q ham birlikning miqyosini hisobga oladi: aks holda tooltipda «254 mlrd»,
 *  o'qda esa «254 ming» turib, bitta diagramma ikki xil raqam ko'rsatardi. */
function axisNumber(unit?: string | null) {
  const { factor } = parseUnitScale(unit);
  return (value: unknown): string => {
    const n = Number(value);
    return Number.isFinite(n) ? formatUzNumber(n * factor, 1) : String(value ?? "");
  };
}

function shortLabel(value: unknown): string {
  const s = String(value ?? "");
  return s.length > 12 ? `${s.slice(0, 11)}…` : s;
}

/** Gorizontal diagrammaning chap o'qi uchun — u yerda joy kengroq, nomni
 *  12 belgida kesish esa aynan shu diagrammaning ma'nosini yo'qotardi. */
function sideLabel(value: unknown): string {
  const s = String(value ?? "");
  return s.length > 22 ? `${s.slice(0, 21)}…` : s;
}

/** Ko'p pog'onali sarlavhadan kelgan ustun nomlarining UMUMIY qismi.
 *
 *  Backend birlashtirilgan sarlavhani «Investitsiyalar (mlrd so'm) · Reja» va
 *  «... · Fakt» qilib beradi (`excel.py` dagi `_header_names`). Legendada
 *  ikkalasini to'liq yozish joyni yeydi va farqni ko'rsatmaydi, shuning uchun
 *  bir xil bosh qismi olib tashlanadi: legendada «Reja» va «Fakt» qoladi.
 *  Umumiy qism yo'q bo'lsa nom o'zgarmaydi.
 *
 *  AJRATGICH `excel.py._header_names` bilan bir xil bo'lishi SHART — u yerda
 *  o'zgarsa bu yer ham o'zgaradi, aks holda legend qisqarmay qoladi.
 */
function seriesLabeller(series: string[]) {
  const SEP = " · ";
  const split = series.map((s) => s.split(SEP));
  let shared = 0;
  if (split.length > 1) {
    const [head, ...tail] = split;
    while (
      shared < head.length - 1 &&
      tail.every((p) => p.length > shared + 1 && p[shared] === head[shared])
    ) {
      shared += 1;
    }
  }
  return (key: string): string => {
    const parts = key.split(SEP);
    return parts.slice(shared).join(SEP) || key;
  };
}

function ChartBlock({ chart }: { chart: ReportChart }) {
  const { type, x_key, series, data } = chart;
  const gradientId = `grad-${chart.title.replace(/\W+/g, "")}-${type}`;
  const seriesLabel = seriesLabeller(series);

  const axis = {
    stroke: "currentColor",
    fontSize: 11,
    tickLine: false,
    axisLine: false,
    className: "text-muted-foreground",
  } as const;

  // Gorizontal ustunli diagramma — o'qlar almashadi: kategoriya chapda,
  // qiymat pastda. Hudud/tuman nomlari uzun bo'lganda vertikal ustunda ular
  // bir-birining ustiga tushib ketadi, shu yerda esa to'liq o'qiladi.
  const horizontal = type === "hbar";

  const frame = (
    <>
      <CartesianGrid
        strokeDasharray="4 6"
        className="stroke-border/40"
        vertical={horizontal}
        horizontal={!horizontal}
      />
      {horizontal ? (
        <>
          <XAxis type="number" tickFormatter={axisNumber(chart.unit)} {...axis} />
          <YAxis
            type="category"
            dataKey={x_key}
            tickFormatter={sideLabel}
            width={150}
            {...axis}
          />
        </>
      ) : (
        <>
          <XAxis dataKey={x_key} tickFormatter={shortLabel} interval="preserveStartEnd" {...axis} />
          <YAxis tickFormatter={axisNumber(chart.unit)} width={64} {...axis} />
        </>
      )}
      <Tooltip
        // Ikkinchi qiymat — qator nomi: recharts uni `dataKey` dan oladi,
        // bizga esa qisqartirilgani kerak.
        formatter={(v: unknown, name: unknown) => [
          formatUzValue(Number(v), chart.unit, 3),
          seriesLabel(String(name ?? "")),
        ]}
        contentStyle={{
          borderRadius: 14,
          border: "1px solid rgba(120,120,140,.25)",
          fontSize: 12,
          boxShadow: "0 12px 30px -16px rgba(0,0,0,.5)",
        }}
      />
      {series.length > 1 && <Legend wrapperStyle={{ fontSize: 11 }} />}
    </>
  );

  let body: React.ReactElement;
  if (type === "pie") {
    body = (
      <PieChart>
        <Pie
          isAnimationActive={false}
          data={data}
          dataKey={series[0]}
          nameKey={x_key}
          cx="50%"
          cy="50%"
          innerRadius={52}
          outerRadius={92}
          paddingAngle={3}
          stroke="none"
          label={(e: { name?: string }) => shortLabel(e.name)}
        >
          {data.map((_, i) => (
            <Cell key={i} fill={SERIES_COLORS[i % SERIES_COLORS.length]} />
          ))}
        </Pie>
        <Tooltip formatter={(v: unknown) => formatUzValue(Number(v), chart.unit, 3)} />
      </PieChart>
    );
  } else if (type === "line") {
    body = (
      <LineChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
        {frame}
        {series.map((key, i) => (
          <Line
            isAnimationActive={false}
            key={key}
            type="monotone"
            dataKey={key}
            name={seriesLabel(key)}
            stroke={SERIES_COLORS[i % SERIES_COLORS.length]}
            strokeWidth={3}
            dot={{ r: 3, strokeWidth: 0, fill: SERIES_COLORS[i % SERIES_COLORS.length] }}
            activeDot={{ r: 6 }}
          />
        ))}
      </LineChart>
    );
  } else if (type === "area") {
    body = (
      <AreaChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
        <defs>
          {series.map((key, i) => (
            <linearGradient key={key} id={`${gradientId}-${i}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={SERIES_COLORS[i % SERIES_COLORS.length]} stopOpacity={0.55} />
              <stop offset="100%" stopColor={SERIES_COLORS[i % SERIES_COLORS.length]} stopOpacity={0.03} />
            </linearGradient>
          ))}
        </defs>
        {frame}
        {series.map((key, i) => (
          <Area
            isAnimationActive={false}
            key={key}
            type="monotone"
            dataKey={key}
            name={seriesLabel(key)}
            stroke={SERIES_COLORS[i % SERIES_COLORS.length]}
            strokeWidth={2.5}
            fill={`url(#${gradientId}-${i})`}
          />
        ))}
      </AreaChart>
    );
  } else {
    body = (
      <BarChart
        data={data}
        layout={horizontal ? "vertical" : "horizontal"}
        margin={{ top: 8, right: 12, left: 0, bottom: 0 }}
      >
        <defs>
          {series.map((key, i) => (
            // Gradient ustun yo'nalishi bo'yicha ketadi: vertikalda yuqoridan
            // pastga, gorizontalda chapdan o'ngga.
            <linearGradient
              key={key}
              id={`${gradientId}-${i}`}
              x1="0"
              y1="0"
              x2={horizontal ? "1" : "0"}
              y2={horizontal ? "0" : "1"}
            >
              <stop offset="0%" stopColor={SERIES_COLORS[i % SERIES_COLORS.length]} stopOpacity={1} />
              {/* Pastki chekkasi juda och bo'lsa ustun fon bilan qo'shilib
                  ketadi — 0.65 da gradient ham ko'rinadi, ustun ham. */}
              <stop offset="100%" stopColor={SERIES_COLORS[i % SERIES_COLORS.length]} stopOpacity={0.65} />
            </linearGradient>
          ))}
        </defs>
        {frame}
        {series.map((key, i) => (
          <Bar
            isAnimationActive={false}
            key={key}
            dataKey={key}
            name={seriesLabel(key)}
            fill={`url(#${gradientId}-${i})`}
            radius={horizontal ? [0, 8, 8, 0] : [8, 8, 0, 0]}
            maxBarSize={46}
          />
        ))}
      </BarChart>
    );
  }

  return (
    <div className={CARD}>
      <div className="mb-3 flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-[13px] font-bold text-[#343C6A] dark:text-foreground">
            {chart.title}
          </p>
          {chart.sheet && (
            <p className="truncate text-[11px] text-muted-foreground">
              {chart.sheet}
              {chart.x_label ? ` · ${chart.x_label}` : ""}
            </p>
          )}
        </div>
        <span className="shrink-0 rounded-full bg-muted px-2 py-0.5 text-[10px] font-medium text-muted-foreground">
          {chart.type === "line"
            ? "chiziqli"
            : chart.type === "bar"
              ? "vertikal ustunli"
              : chart.type === "hbar"
                ? "gorizontal ustunli"
                : chart.type === "pie"
                  ? "doiraviy"
                  : "maydonli"}
        </span>
      </div>
      {data.length === 0 || series.length === 0 ? (
        <p className="py-10 text-center text-xs text-muted-foreground">
          Diagramma uchun ma&apos;lumot yo&apos;q
        </p>
      ) : (
        <ResponsiveContainer
          width="100%"
          // Gorizontal ustunda har qator o'z joyini talab qiladi: 260px ga
          // 20 ta hududni tiqishtirsa nomlar ham, ustunlar ham o'qilmaydi.
          height={horizontal ? Math.max(260, data.length * 28 + 48) : 260}
        >
          {body}
        </ResponsiveContainer>
      )}
    </div>
  );
}

export default function ReportDashboard({
  data,
  className,
  renderBlockEditor,
  isBlockOpen,
}: {
  data?: ReportDashboardData | null;
  className?: string;
  /** Berilsa — har bir blok ostida shu funksiya qaytargan tahrirlagich
   *  chiqadi (`kind` + ta'rifdagi indeks). Berilmasa dashboard sof
   *  ko'rinish bo'lib qoladi. */
  renderBlockEditor?: (kind: ReportBlockKind, index: number) => React.ReactNode;
  /** Formasi ochiq blok butun qatorni egallaydi. */
  isBlockOpen?: (kind: ReportBlockKind, index: number) => boolean;
}) {
  if (isDashboardEmpty(data)) return null;
  const kpis = data?.kpis ?? [];
  const highlights = data?.highlights ?? [];
  const charts = data?.charts ?? [];
  const tables = data?.tables ?? [];
  const notes = data?.notes ?? [];

  return (
    <div className={cn("space-y-3 sm:space-y-4", className)} data-testid="report-dashboard">
      {kpis.length > 0 && (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-4">
          {kpis.map((kpi, i) => {
            const t = tone(kpi.tone);
            const at = kpi.index ?? i;
            return (
              <BlockShell
                key={`${kpi.label}-${i}`}
                kind="kpis"
                index={at}
                render={renderBlockEditor}
                open={isBlockOpen?.("kpis", at)}
              >
              <div
                className={cn(
                  "relative overflow-hidden rounded-[20px] p-4 text-white transition-transform duration-200 hover:-translate-y-0.5 sm:p-5",
                  TONE_CARD[t],
                )}
              >
                {/* Yumshoq yorug'lik dog'i — tekis rangli to'rtburchakni
                    jonlantiradi, matnga xalaqit bermaydi. */}
                <span
                  aria-hidden
                  className="pointer-events-none absolute -right-6 -top-10 h-24 w-24 rounded-full bg-white/20 blur-xl"
                />
                <div className="flex items-start justify-between gap-2">
                  <p className="min-w-0 flex-1 truncate text-[11px] font-medium text-white/85 sm:text-xs">
                    {kpi.label}
                  </p>
                  <MSIcon name={TONE_ICON[t]} className="h-4 w-4 shrink-0 text-white/80" />
                </div>
                <p
                  className="mt-2 text-[24px] font-extrabold leading-tight tracking-tight sm:text-[30px]"
                  title={`${kpi.value}${kpi.unit ? ` ${kpi.unit}` : ""}`}
                >
                  {/* Miqyos («mlrd so'm») raqamga qo'shiladi, chunki katakdagi
                      254789.2 aslida 254 mlrd 789 mln degani. Birlikning
                      qolgan qismi («so'm») pastda alohida ko'rsatiladi. */}
                  {formatUzNumber(kpi.value * parseUnitScale(kpi.unit).factor, 3)}
                </p>
                <div className="mt-1 flex items-center gap-1.5 text-[11px] text-white/75">
                  {parseUnitScale(kpi.unit).rest && (
                    <span>{parseUnitScale(kpi.unit).rest}</span>
                  )}
                  {kpi.sheet && (
                    <span className="truncate rounded-full bg-white/15 px-1.5 py-0.5 text-[10px]">
                      {kpi.sheet}
                    </span>
                  )}
                </div>
              </div>
              </BlockShell>
            );
          })}
        </div>
      )}

      {notes.length > 0 && (
        <div className={cn("grid gap-3", notes.length > 1 && "lg:grid-cols-2")}>
          {notes.map((note, i) => (
            <BlockShell
              key={`${note.title}-${i}`}
              kind="notes"
              index={note.index ?? i}
              render={renderBlockEditor}
              open={isBlockOpen?.("notes", note.index ?? i)}
            >
            <div
              className={cn(
                "rounded-[16px] border p-3.5",
                NOTE_TONE[tone(note.tone)],
              )}
            >
              {note.title && (
                <p className="mb-1 text-[13px] font-bold text-[#343C6A] dark:text-foreground">
                  {note.title}
                </p>
              )}
              <p className="whitespace-pre-wrap text-[13px] text-muted-foreground">
                {note.text}
              </p>
            </div>
            </BlockShell>
          ))}
        </div>
      )}

      {/* Mini jadvallar diagrammalardan OLDIN: «reja / amalda / foiz» aynan
          shu uchtasi so'ralganda, u dashboardning javobi bo'ladi. */}
      {tables.length > 0 && (
        <div className={cn("grid gap-3", tables.length > 1 && "xl:grid-cols-2")}>
          {tables.map((block, i) => (
            <BlockShell
              key={`${block.title}-${i}`}
              kind="tables"
              index={block.index ?? i}
              render={renderBlockEditor}
              open={isBlockOpen?.("tables", block.index ?? i)}
            >
              <TableBlock block={block} />
            </BlockShell>
          ))}
        </div>
      )}

      {charts.length > 0 && (
        <div className={cn("grid gap-3", charts.length > 1 && "xl:grid-cols-2")}>
          {charts.map((chart, i) => (
            <BlockShell
              key={`${chart.title}-${i}`}
              kind="charts"
              index={chart.index ?? i}
              render={renderBlockEditor}
              open={isBlockOpen?.("charts", chart.index ?? i)}
            >
              <ChartBlock chart={chart} />
            </BlockShell>
          ))}
        </div>
      )}

      {highlights.length > 0 && (
        <div className="grid gap-3 lg:grid-cols-2">
          {highlights.map((block, i) => {
            const best = block.direction === "best";
            // Ulush chizig'i eng katta qiymatga nisbatan — farq raqamni
            // o'qimasdan ham ko'rinadi.
            const peak = Math.max(...block.items.map((r) => Math.abs(r.value)), 1);
            const at = block.index ?? i;
            return (
              <BlockShell
                key={`${block.title}-${i}`}
                kind="highlights"
                index={at}
                render={renderBlockEditor}
                open={isBlockOpen?.("highlights", at)}
              >
              <div
                className={cn(
                  CARD,
                  best
                    ? "border-[#10B981]/35 bg-[#10B981]/[0.06]"
                    : "border-[#F43F5E]/35 bg-[#F43F5E]/[0.06]",
                )}
              >
                <div className="mb-3 flex items-center gap-2">
                  <span
                    className={cn(
                      "flex h-7 w-7 items-center justify-center rounded-full text-white",
                      best ? "bg-[#10B981]" : "bg-[#F43F5E]",
                    )}
                  >
                    <MSIcon
                      name={best ? "trending_up" : "trending_down"}
                      className="h-4 w-4"
                    />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[13px] font-bold text-[#343C6A] dark:text-foreground">
                      {block.title}
                    </span>
                    {block.sheet && (
                      <span className="block truncate text-[10px] text-muted-foreground">
                        {block.sheet} · {block.value_column}
                      </span>
                    )}
                  </span>
                </div>

                <ol className="space-y-2">
                  {block.items.map((row, idx) => (
                    <li key={`${row.name}-${idx}`}>
                      <div className="flex items-center gap-2">
                        <span
                          className={cn(
                            "flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[10px] font-bold text-white",
                            best ? "bg-[#10B981]" : "bg-[#F43F5E]",
                          )}
                        >
                          {idx + 1}
                        </span>
                        <span className="min-w-0 flex-1 truncate text-[13px]" title={row.name}>
                          {row.name}
                        </span>
                        <span
                          className={cn(
                            "shrink-0 text-[13px] font-extrabold",
                            best
                              ? "text-[#047857] dark:text-[#6EE7B7]"
                              : "text-[#BE123C] dark:text-[#FDA4AF]",
                          )}
                          title={String(row.value)}
                        >
                          {formatUzValue(row.value, block.unit, 1)}
                        </span>
                      </div>
                      <div className="mt-1 ml-7 h-1.5 overflow-hidden rounded-full bg-muted">
                        <div
                          className={cn(
                            "h-full rounded-full",
                            best
                              ? "bg-[linear-gradient(90deg,#10B981,#0EA5A5)]"
                              : "bg-[linear-gradient(90deg,#F43F5E,#E11D48)]",
                          )}
                          style={{
                            width: `${Math.max(4, Math.round((Math.abs(row.value) / peak) * 100))}%`,
                          }}
                        />
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
              </BlockShell>
            );
          })}
        </div>
      )}
    </div>
  );
}
