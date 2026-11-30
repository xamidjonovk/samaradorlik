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

import { Fragment, useState } from "react";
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
  ReportBanner,
  ReportBannerColumnSpec,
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

function bannerSoumUnit(unit?: string | null) {
  const parsed = parseUnitScale(unit);
  const currency = parsed.rest
    .toLocaleLowerCase()
    .replace(/[.'‘’ʻʼ`\s]/gu, "");
  if (!["som", "сум", "сўм", "сом"].includes(currency)) return null;
  return { factor: parsed.factor };
}

function bannerSoumScale(factor: number): string {
  return factor === 1e12
    ? "TRLN"
    : factor === 1e9
      ? "MLRD"
      : factor === 1e6
        ? "MLN"
        : factor === 1e3
          ? "MING"
          : "";
}

function largestBannerSoumFactor(value: number, sourceFactor: number): number {
  const absolute = Math.abs(value * sourceFactor);
  return [1e12, 1e9, 1e6, 1e3].find((factor) => absolute >= factor) ?? 1;
}

function formatBannerNumber(value: number, decimalPlaces?: number | null): string {
  const maximumFractionDigits = decimalPlaces == null
    ? (Math.abs(value) < 10 ? 2 : 1)
    : Math.max(0, Math.min(6, Math.trunc(decimalPlaces)));
  return new Intl.NumberFormat("uz-UZ", {
    useGrouping: false,
    minimumFractionDigits: 0,
    maximumFractionDigits,
  }).format(value);
}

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
export type ReportBlockKind = "banners" | "kpis" | "notes" | "tables" | "charts" | "highlights";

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
    (data.banners?.length ?? 0) === 0 &&
    (data.kpis?.length ?? 0) === 0 &&
    (data.highlights?.length ?? 0) === 0 &&
    (data.charts?.length ?? 0) === 0 &&
    (data.tables?.length ?? 0) === 0 &&
    (data.notes?.length ?? 0) === 0
  );
}

function BannerBlock({ block }: { block: ReportBanner }) {
  const [expanded, setExpanded] = useState(false);
  const columns = block.columns?.length ? block.columns : [
    { key: "percent" as const, label: "Foizda" },
    { key: "plan" as const, label: "Reja" },
    { key: "fact" as const, label: "Amalda" },
    { key: "difference" as const, label: "Farq" },
  ];
  // `undefined`/`null` — eski saqlangan bannerlarning avvalgi ko'rinishi.
  // Bo'sh massiv esa foydalanuvchi faqat soha nomini ko'rsatishni tanlaganini
  // anglatadi.
  const sectorColumns = block.sector_columns == null
    ? columns
    : columns.filter((column) => block.sector_columns!.includes(column.key));
  const requestedRowCount = Math.max(1, Math.min(4, block.row_count ?? 1));
  const rowCount = Math.min(requestedRowCount, columns.length);
  const baseColumnsPerRow = Math.floor(columns.length / rowCount);
  const extraColumns = columns.length % rowCount;
  let columnOffset = 0;
  const columnRows = Array.from({ length: rowCount }, (_, index) => {
    const size = baseColumnsPerRow + (index < extraColumns ? 1 : 0);
    const row = columns.slice(columnOffset, columnOffset + size);
    columnOffset += size;
    return row;
  });
  const columnsPerRow = Math.max(...columnRows.map((row) => row.length));
  const columnSoumUnits = new Map(
    columns.map((column) => [column.key, bannerSoumUnit(column.unit ?? block.unit)]),
  );
  const metricValue = (column: ReportBannerColumnSpec) =>
    block.values?.[column.key]
      ?? block.totals[column.key as "plan" | "fact" | "percent" | "difference"]
      ?? null;
  const commonSoumFactor = columns
    .map((column) => {
      const unit = columnSoumUnits.get(column.key);
      const value = metricValue(column);
      return unit && value !== null ? largestBannerSoumFactor(value, unit.factor) : null;
    })
    .filter((factor): factor is number => factor !== null)
    .reduce<number | null>(
      (smallest, factor) => smallest === null || factor < smallest ? factor : smallest,
      null,
    );
  const titleUnit = commonSoumFactor !== null
    ? [bannerSoumScale(commonSoumFactor), "so'm"].filter(Boolean).join(" ")
    : "";
  const amount = (value: number | null, column: ReportBannerColumnSpec) => {
    if (value === null) return "—";
    const soumUnit = columnSoumUnits.get(column.key);
    if (soumUnit && commonSoumFactor !== null) {
      const converted = value * soumUnit.factor / commonSoumFactor;
      const formatted = formatBannerNumber(converted, column.decimal_places);
      return (column.calculation === "difference" || column.key === "difference") && value > 0
        ? `+${formatted}`
        : formatted;
    }
    const formatted = formatUzValue(
      value,
      column.unit ?? block.unit ?? "",
      1,
      column.decimal_places,
      column.value_format ?? "auto",
      column.percent_mode ?? block.percent_mode,
    );
    return (column.calculation === "difference" || column.key === "difference") && value > 0 ? `+${formatted}` : formatted;
  };
  const formatMetric = (
    metrics: { values?: Record<string, number | null>; plan?: number | null; fact?: number | null; percent?: number | null; difference?: number | null },
    column: ReportBannerColumnSpec,
  ) => amount(metrics.values?.[column.key] ?? metrics[column.key as "plan" | "fact" | "percent" | "difference"] ?? null, column);
  const valueWeight = {
    medium: 500,
    semibold: 600,
    bold: 700,
    extrabold: 800,
    black: 900,
  }[block.value_font_weight ?? "black"];
  const metric = (column: ReportBannerColumnSpec, metrics: ReportBanner["totals"] & { values?: Record<string, number | null> }) => (
    <div className={cn("flex min-w-0 flex-col text-center", block.label_position === "top" && "flex-col-reverse")}>
      <p
        className="truncate tracking-tight text-[#343C6A] dark:text-foreground"
        style={{ fontSize: block.value_font_size ?? 26, fontWeight: valueWeight }}
      >
        {formatMetric(metrics, column)}
      </p>
      <p
        className={cn("font-semibold uppercase tracking-[0.12em] text-muted-foreground", block.label_position === "top" ? "mb-0.5" : "mt-0.5")}
        style={{ fontSize: block.label_font_size ?? 10 }}
      >
        {column.label}
      </p>
    </div>
  );

  const tableHead = "px-3 py-2 text-right text-[10px] font-bold uppercase tracking-wide text-muted-foreground";

  return (
    <section className="space-y-3" data-testid="report-period-banner">
      <div className="overflow-hidden rounded-[24px] border border-[#4F6BED]/25 bg-gradient-to-br from-white via-[#F7F8FF] to-[#EEF2FF] shadow-[0_18px_45px_-28px_rgba(79,107,237,.65)] dark:from-card dark:via-card dark:to-[#4F6BED]/10">
        <div className="flex flex-wrap items-center gap-2 border-b border-[#4F6BED]/15 px-4 py-4 sm:px-6">
          <span className="flex h-9 w-9 items-center justify-center rounded-2xl bg-gradient-to-br from-[#4F6BED] to-[#7C3AED] text-white shadow-[0_8px_20px_-10px_rgba(79,107,237,.9)]">
            <MSIcon name="calendar_view_month" className="h-5 w-5" />
          </span>
          <div className="min-w-0 flex-1">
            <h3 className="break-words text-[15px] font-extrabold text-[#343C6A] dark:text-foreground sm:text-[17px]">
              {block.title}{titleUnit && !block.title.toLocaleLowerCase().includes(titleUnit.toLocaleLowerCase()) ? ` (${titleUnit})` : ""}
            </h3>
            {(block.sheets?.length || block.sheet) && <p className="text-[11px] text-muted-foreground">
              {block.sheets?.length ? block.sheets.join(" + ") : block.sheet} varag‘i
            </p>}
          </div>
        </div>

        <div className="overflow-x-auto">
          <div style={{ minWidth: Math.max(360, columnsPerRow * 120) }}>
            {columnRows.map((row, rowIndex) => (
              <div
                key={row.map((column) => column.key).join("-")}
                className={cn(
                  "grid gap-x-3 px-4 py-5 sm:px-6",
                  rowIndex > 0 && "border-t border-[#4F6BED]/20",
                )}
                style={{ gridTemplateColumns: `repeat(${row.length}, minmax(120px, 1fr))` }}
              >
                {row.map((column) => (
                  <div key={column.key}>{metric(column, { ...block.totals, values: block.values })}</div>
                ))}
              </div>
            ))}
          </div>
        </div>

        {block.sectors.length > 0 && (
          <div className="border-t border-dashed border-[#4F6BED]/25">
            <button
              type="button"
              aria-expanded={expanded}
              onClick={() => setExpanded((value) => !value)}
              className="flex w-full items-center gap-2 px-4 py-3 text-left text-[13px] font-bold text-[#343C6A] transition-colors hover:bg-white/55 dark:text-foreground dark:hover:bg-white/[.04] sm:px-6"
            >
              <MSIcon name="account_tree" className="h-4 w-4 text-[#4F6BED]" />
              <span className="flex-1">{block.sectors_title || "Sohalar kesimida"}</span>
              <span className="text-[11px] font-medium text-muted-foreground">{block.sectors.length} ta</span>
              <MSIcon name={expanded ? "expand_less" : "expand_more"} className="h-5 w-5" />
            </button>
            {expanded && (
              <div className="overflow-x-auto border-t border-[#4F6BED]/10">
                <table className="w-full border-collapse text-[12px]" style={{ minWidth: Math.max(360, 180 + sectorColumns.length * 100) }}>
                  <thead><tr className="bg-white/45 dark:bg-white/[.03]">
                    <th className="px-4 py-2 text-left text-[10px] font-bold uppercase tracking-wide text-muted-foreground sm:px-6">Soha</th>
                    {sectorColumns.map((column, columnIndex) => (
                      <th key={column.key} className={cn(tableHead, columnIndex === sectorColumns.length - 1 && "pr-4 sm:pr-6")}>{column.label}</th>
                    ))}
                  </tr></thead>
                  <tbody>{block.sectors.map((sector, index) => (
                    <tr key={`${sector.label}-${index}`} className="border-t border-[#4F6BED]/10 hover:bg-white/55 dark:hover:bg-white/[.04]">
                      <td className="px-4 py-2.5 font-medium sm:px-6">{sector.label}</td>
                      {sectorColumns.map((column, columnIndex) => (
                        <td key={column.key} className={cn(
                          "px-3 py-2.5 text-right tabular-nums",
                          column.key === "percent" ? "font-bold text-[#4F6BED]" : "text-muted-foreground",
                          column.key === "difference" && "font-semibold text-foreground",
                          columnIndex === sectorColumns.length - 1 && "pr-4 sm:pr-6",
                        )}>{formatMetric(sector, column)}</td>
                      ))}
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>

      {!block.mini_table && block.regions.length > 0 && (
        <div className="overflow-hidden rounded-[20px] border border-[#F43F5E]/30 bg-[#F43F5E]/[0.045]">
          <div className="flex items-center gap-2 px-4 py-3 sm:px-5">
            <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#F43F5E] text-white"><MSIcon name="trending_down" className="h-4 w-4" /></span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-[13px] font-bold text-[#343C6A] dark:text-foreground">
                {block.rank_by === "percent" ? "Foizi eng past hududlar" : "Ko‘rsatkichi eng past hududlar"}
              </p>
              <p className="text-[10px] text-muted-foreground">
                JAMI {block.rank_by === "percent" ? "foizi" : block.rank_by === "plan" ? "rejasi" : block.rank_by === "difference" ? "farqi" : "amaldagi qiymati"} bo‘yicha
              </p>
            </div>
            <span className="rounded-full bg-[#F43F5E] px-2 py-0.5 text-[10px] font-semibold text-white">{block.regions.length} ta</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-[12px]" style={{ minWidth: Math.max(360, 180 + columns.length * 100) }}>
              <thead><tr className="border-y border-[#F43F5E]/15 bg-background/45">
                <th className="px-4 py-2 text-left text-[10px] font-bold uppercase tracking-wide text-muted-foreground sm:px-5">Hududlar nomi</th>
                {columns.map((column, columnIndex) => (
                  <th key={column.key} className={cn(tableHead, columnIndex === columns.length - 1 && "pr-4 sm:pr-5")}>{column.label}</th>
                ))}
              </tr></thead>
              <tbody>{block.regions.map((region, index) => (
                <tr key={`${region.name}-${index}`} className="border-b border-[#F43F5E]/10 last:border-0 hover:bg-background/60">
                  <td className="px-4 py-2.5 sm:px-5"><span className="mr-2 inline-flex h-5 w-5 items-center justify-center rounded-full bg-[#F43F5E] text-[10px] font-bold text-white">{index + 1}</span><span className="font-medium">{region.name}</span></td>
                  {columns.map((column, columnIndex) => (
                    <td key={column.key} className={cn(
                      "px-3 py-2.5 text-right tabular-nums",
                      column.key === "percent" ? "font-extrabold text-[#BE123C] dark:text-[#FDA4AF]" : "text-muted-foreground",
                      column.key === "difference" && "font-semibold text-foreground",
                      columnIndex === columns.length - 1 && "pr-4 sm:pr-5",
                    )}>{formatMetric(region, column)}</td>
                  ))}
                </tr>
              ))}</tbody>
            </table>
          </div>
        </div>
      )}
      {block.mini_table && <TableBlock block={block.mini_table} />}
    </section>
  );
}

/**
 * Mini jadval — tanlangan Excel ustunlaridan iborat ODDIY jadval.
 *
 * Ustunlar ro'yxati ta'rifdan keladi (`block.columns`), birinchisi — qatorlar
 * nomi. Oddiy kataklar fayldan keladi; `difference` ustuni backendda
 * `amalda - reja` qilib hisoblanadi. Yashil/qizil `direction` dan keladi.
 */
function TableBlock({ block }: { block: ReportTable }) {
  const [expandedRows, setExpandedRows] = useState<Set<number>>(() => new Set());
  const green =
    block.direction === "best" || block.direction === "ascending_green";
  const accent = green ? "#10B981" : "#F43F5E";
  const strong = green
    ? "text-[#047857] dark:text-[#6EE7B7]"
    : "text-[#BE123C] dark:text-[#FDA4AF]";

  const columns = block.columns ?? [];
  const [nameCol, ...valueCols] = columns;
  const th =
    "px-2 py-2 text-right text-[10px] font-semibold uppercase tracking-wide text-muted-foreground";

  if (!nameCol) return null;

  return (
    <div
      className={cn(
        "overflow-hidden rounded-[20px] border",
        green
          ? "border-[#10B981]/35 bg-[#10B981]/[0.05]"
          : "border-[#F43F5E]/35 bg-[#F43F5E]/[0.05]",
      )}
    >
      <div className="flex items-center gap-2 px-4 pb-3 pt-4 sm:px-5">
        <span
          className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-white"
          style={{ background: accent }}
        >
          <MSIcon name={green ? "trending_up" : "trending_down"} className="h-4 w-4" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[13px] font-bold text-[#343C6A] dark:text-foreground">
            {block.title}
          </span>
          {block.sheet && (
            <span className="block truncate text-[10px] text-muted-foreground">
              {block.sheet}
              {block.sort_by ? ` · ${block.sort_by} bo'yicha` : ""}
              {(block.filters?.length ?? 0) > 0 ? ` · ${block.filters!.length} filtr` : ""}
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
          style={{ minWidth: Math.max(420, 180 + valueCols.length * 90) }}
        >
          <thead>
            <tr className="border-y border-border/50 bg-background/50">
              {/* Sarlavhalar ta'rifdan keladi (bo'sh bo'lsa — Excel ustunining
                  o'z nomi); bu yerda hech narsa qotirib yozilmagan. */}
              <th className="px-4 py-2 text-left text-[10px] font-semibold uppercase tracking-wide text-muted-foreground sm:px-5">
                {nameCol.label || nameCol.column}
              </th>
              {valueCols.map((c, i) => (
                <th
                  key={c.column}
                  className={cn(
                    th,
                    !c.numeric && "text-left",
                    i === valueCols.length - 1 && "px-4 sm:px-5",
                  )}
                >
                  {c.label || c.column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {block.rows.length === 0 && (
              <tr>
                <td colSpan={columns.length} className="px-4 py-6 text-center text-xs text-muted-foreground">
                  Filtr shartlariga mos qator topilmadi
                </td>
              </tr>
            )}
            {block.rows.map((row, i) => {
              const expandable = (row.children?.length ?? 0) > 0;
              const expanded = expandable && expandedRows.has(i);
              const toggle = () => {
                if (!expandable) return;
                setExpandedRows((current) => {
                  const next = new Set(current);
                  if (next.has(i)) next.delete(i);
                  else next.add(i);
                  return next;
                });
              };
              return (
              <Fragment key={`${row.name}-${i}`}>
              <tr
                className={cn(
                  "border-b border-border/30 last:border-0 hover:bg-background/60",
                  expandable && "cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary",
                )}
                onClick={toggle}
                onKeyDown={(event) => {
                  if (expandable && (event.key === "Enter" || event.key === " ")) {
                    event.preventDefault();
                    toggle();
                  }
                }}
                tabIndex={expandable ? 0 : undefined}
                aria-expanded={expandable ? expanded : undefined}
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
                    {expandable && (
                      <MSIcon
                        name="expand_more"
                        className={cn(
                          "ml-auto h-4 w-4 shrink-0 text-muted-foreground transition-transform",
                          expanded && "rotate-180",
                        )}
                      />
                    )}
                    {/* Qo'lda kiritilgan qator — raqami fayldan emas, shuni
                        yashirish o'quvchini chalg'itadi. */}
                    {row.manual && (
                      <span className="shrink-0 rounded-full bg-muted px-1.5 py-px text-[9px] font-semibold uppercase text-muted-foreground">
                        qo&apos;lda
                      </span>
                    )}
                  </div>
                </td>
                {valueCols.map((c, ci) => {
                  const v = row.values?.[c.column];
                  const last = ci === valueCols.length - 1;
                  if (!c.numeric) {
                    return (
                      <td
                        key={c.column}
                        className={cn(
                          "px-2 py-2.5 text-muted-foreground",
                          last && "px-4 sm:px-5",
                        )}
                        title={String(v ?? "")}
                      >
                        <span className="block max-w-[220px] truncate">
                          {v === undefined || v === "" ? "—" : String(v)}
                        </span>
                      </td>
                    );
                  }
                  const formatted =
                    v === undefined || v === ""
                      ? ""
                      : formatUzValue(
                          Number(v),
                          c.unit !== undefined ? c.unit : block.unit,
                          1,
                          c.decimal_places,
                          c.value_format,
                          c.percent_mode,
                        );
                  const displayed =
                    c.calculation === "difference" && Number(v) > 0 && formatted
                      ? `+${formatted}`
                      : formatted;
                  return (
                    <td
                      key={c.column}
                      className={cn(
                        "px-2 py-2.5 text-right tabular-nums",
                        // Tartiblangan ustun — jadvalning javobi, shuning
                        // uchun u ajralib turadi.
                        c.column === block.sort_by
                          ? cn("font-extrabold", strong)
                          : "text-muted-foreground",
                        last && "px-4 sm:px-5",
                      )}
                      title={displayed}
                    >
                      {displayed || "—"}
                    </td>
                  );
                })}
              </tr>
              {expanded && block.drilldown && (
                <tr className="border-b border-border/30 bg-background/40">
                  <td colSpan={columns.length} className="px-3 py-3 sm:px-5">
                    <div className="overflow-hidden rounded-[14px] border border-dashed border-border/70 bg-background/70">
                      <div className="flex items-center gap-2 border-b border-border/50 px-3 py-2 text-[11px] font-semibold" style={{ color: accent }}>
                        <MSIcon name="account_tree" className="h-4 w-4" />
                        <span className="break-words">{block.drilldown.title}</span>
                        <span className="ml-auto shrink-0 text-muted-foreground">{row.children!.length} ta</span>
                      </div>
                      <div className="overflow-x-auto">
                        <table
                          className="w-full border-collapse text-[12px]"
                          style={{ minWidth: Math.max(360, 160 + (block.drilldown.columns.length - 1) * 90) }}
                        >
                          <thead>
                            <tr className="border-b border-border/40">
                              {block.drilldown.columns.map((column, columnIndex) => (
                                <th key={`${column.column}-${columnIndex}`} className={cn("px-3 py-2 text-[9px] font-semibold uppercase tracking-wide text-muted-foreground", columnIndex === 0 || !column.numeric ? "text-left" : "text-right")}>
                                  {column.label || column.column}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {row.children!.map((child, childIndex) => (
                              <tr key={`${child.name}-${childIndex}`} className="border-b border-border/30 last:border-0">
                                <td className="px-3 py-2 font-medium">{child.name}</td>
                                {block.drilldown!.columns.slice(1).map((column) => {
                                  const value = child.values[column.column];
                                  const format = child.formats?.[column.column];
                                  const formatted = column.numeric && value !== undefined && value !== ""
                                    ? formatUzValue(Number(value), format?.unit ?? column.unit, 1, format?.decimal_places ?? column.decimal_places, format?.value_format ?? column.value_format, format?.percent_mode ?? column.percent_mode)
                                    : String(value ?? "");
                                  const displayed = (format?.calculation ?? column.calculation) === "difference" && Number(value) > 0 && formatted ? `+${formatted}` : formatted;
                                  return (
                                    <td key={column.column} className={cn("px-3 py-2 text-muted-foreground", column.numeric ? "text-right tabular-nums" : "text-left")}>
                                      <span className="whitespace-normal break-words">{displayed || "—"}</span>
                                    </td>
                                  );
                                })}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </td>
                </tr>
              )}
              </Fragment>
              );
            })}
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
function axisNumber(
  unit?: string | null,
  decimalPlaces?: number | null,
  valueFormat?: "auto" | "raw",
  percentMode?: "fraction" | "points",
) {
  const { factor } = parseUnitScale(unit);
  return (value: unknown): string => {
    const n = Number(value);
    if (!Number.isFinite(n)) return String(value ?? "");
    return valueFormat === "raw"
      ? formatUzValue(n, unit, 1, decimalPlaces, valueFormat, percentMode)
      : formatUzNumber(
          n * factor * (String(unit).trim() === "%" && percentMode === "fraction" ? 100 : 1),
          1,
          decimalPlaces,
        );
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
          <XAxis
            type="number"
            tickFormatter={axisNumber(chart.unit, chart.decimal_places, chart.value_format, chart.percent_mode)}
            {...axis}
          />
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
          <YAxis
            tickFormatter={axisNumber(chart.unit, chart.decimal_places, chart.value_format, chart.percent_mode)}
            width={64}
            {...axis}
          />
        </>
      )}
      <Tooltip
        // Ikkinchi qiymat — qator nomi: recharts uni `dataKey` dan oladi,
        // bizga esa qisqartirilgani kerak.
        formatter={(v: unknown, name: unknown) => [
          formatUzValue(Number(v), chart.unit, 3, chart.decimal_places, chart.value_format, chart.percent_mode),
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
        <Tooltip
          formatter={(v: unknown) =>
            formatUzValue(Number(v), chart.unit, 3, chart.decimal_places, chart.value_format, chart.percent_mode)
          }
        />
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
  const banners = data?.banners ?? [];
  const kpis = data?.kpis ?? [];
  const highlights = data?.highlights ?? [];
  const charts = data?.charts ?? [];
  const tables = data?.tables ?? [];
  const notes = data?.notes ?? [];

  return (
    <div className={cn("space-y-3 sm:space-y-4", className)} data-testid="report-dashboard">
      {banners.map((banner, i) => {
        const at = banner.index ?? i;
        return (
          <BlockShell
            key={`${banner.title}-${i}`}
            kind="banners"
            index={at}
            render={renderBlockEditor}
            open={isBlockOpen?.("banners", at)}
          >
            <BannerBlock block={banner} />
          </BlockShell>
        );
      })}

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
                  title={formatUzValue(
                    kpi.value,
                    kpi.unit,
                    3,
                    kpi.decimal_places,
                    kpi.value_format,
                    kpi.percent_mode,
                  )}
                >
                  {formatUzValue(kpi.value, kpi.unit, 3, kpi.decimal_places, kpi.value_format, kpi.percent_mode)}
                </p>
                <div className="mt-1 flex items-center gap-1.5 text-[11px] text-white/75">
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
                          title={formatUzValue(
                            row.value,
                            block.unit,
                            1,
                            block.decimal_places,
                            block.value_format,
                            block.percent_mode,
                          )}
                        >
                          {formatUzValue(
                            row.value,
                            block.unit,
                            1,
                            block.decimal_places,
                            block.value_format,
                            block.percent_mode,
                          )}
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
