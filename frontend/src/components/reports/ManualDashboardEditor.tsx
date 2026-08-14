"use client";

import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import type { ReportBannerColumnSpec, ReportDashboardData } from "@hokimiyat/shared/types";
import { useEffect, useState } from "react";

type Props = {
  value: ReportDashboardData;
  onChange: (next: ReportDashboardData) => void;
};

const field =
  "h-8 border-transparent bg-transparent px-1 text-inherit hover:border-border focus:border-[#4F6BED]";

const DEFAULT_BANNER_COLUMNS: ReportBannerColumnSpec[] = [
  { key: "percent", label: "Foizda" },
  { key: "plan", label: "Reja" },
  { key: "fact", label: "Amalda" },
  { key: "difference", label: "Farq" },
];

const manualNumber = (raw: string) => {
  const parsed = Number(raw.replace(",", "."));
  return Number.isFinite(parsed) ? parsed : 0;
};

const splitBannerColumns = <T,>(columns: T[], requestedRows?: number): T[][] => {
  const rowCount = Math.min(Math.max(1, requestedRows ?? 1), columns.length, 4);
  const baseSize = Math.floor(columns.length / rowCount);
  const extraColumns = columns.length % rowCount;
  let offset = 0;
  return Array.from({ length: rowCount }, (_, index) => {
    const size = baseSize + (index < extraColumns ? 1 : 0);
    const row = columns.slice(offset, offset + size);
    offset += size;
    return row;
  });
};

function DecimalInput({
  value,
  onValueChange,
  className,
  ariaLabel,
}: {
  value: number;
  onValueChange: (value: number) => void;
  className?: string;
  ariaLabel: string;
}) {
  const [raw, setRaw] = useState(String(value));
  useEffect(() => setRaw(String(value)), [value]);
  return (
    <Input
      type="text"
      inputMode="decimal"
      value={raw}
      aria-label={ariaLabel}
      onChange={(e) => {
        const next = e.target.value;
        setRaw(next);
        if (/^-?\d*([.,]\d*)?$/.test(next) && next !== "" && !/[.,]$/.test(next)) {
          onValueChange(manualNumber(next));
        }
      }}
      onBlur={() => {
        const next = manualNumber(raw);
        setRaw(String(next));
        onValueChange(next);
      }}
      className={className}
    />
  );
}

/** Joriy dashboard uchun WYSIWYGga yaqin qo'lda tahrirlash.
 *
 * Bu qiymatlar faqat submission.dashboard JSONiga yoziladi. Dashboard specga
 * tegilmaydi, demak keyingi Excel yuklanganda aynan shu joylar yangi fayldagi
 * haqiqiy qiymatlar bilan qayta to'ladi.
 */
export default function ManualDashboardEditor({ value, onChange }: Props) {
  const update = (mutate: (next: ReportDashboardData) => void) => {
    const next = structuredClone(value);
    mutate(next);
    onChange(next);
  };

  return (
    <div className="space-y-4 rounded-[20px] border border-amber-400/40 bg-amber-50/60 p-4 dark:bg-amber-400/[0.06]">
      <p className="text-xs text-muted-foreground">
        Istalgan yozuv yoki qiymat ustiga bosing va o&apos;zgartiring. Bu o&apos;zgarish
        faqat hozirgi dashboard uchun saqlanadi.
      </p>

      {(value.banners ?? []).map((banner, bannerIndex) => (
        <section key={bannerIndex} className="overflow-x-auto rounded-xl border bg-card p-3">
          <div className="mb-2 flex items-center gap-2">
            <Input value={banner.title} aria-label="Banner sarlavhasi" onChange={(e) => update((next) => { next.banners![bannerIndex].title = e.target.value; })} className="h-8 flex-1 border-transparent bg-transparent px-1 font-bold hover:border-border focus:border-[#4F6BED]" />
            <label className="flex shrink-0 items-center gap-1 text-[10px] text-muted-foreground">
              Qatorlar
              <select
                aria-label="Banner qatorlari"
                className="h-8 rounded-md border bg-background px-2 text-xs"
                value={banner.row_count ?? 1}
                onChange={(event) => update((next) => { next.banners![bannerIndex].row_count = Number(event.target.value); })}
              >
                {[1, 2, 3, 4].map((count) => <option key={count} value={count}>{count}</option>)}
              </select>
            </label>
          </div>
          {(() => {
            const columns = banner.columns?.length ? banner.columns : DEFAULT_BANNER_COLUMNS;
            const rows = splitBannerColumns(columns, banner.row_count);
            const maxColumns = Math.max(...rows.map((row) => row.length));
            return (
              <div className="min-w-[360px] overflow-hidden rounded-lg bg-[#4F6BED]/[0.06]" style={{ minWidth: Math.max(360, maxColumns * 120) }}>
                {rows.map((row, rowIndex) => (
                  <div key={row.map((column) => column.key).join("-")} className={rowIndex ? "grid gap-x-2 border-t border-[#4F6BED]/15 p-2" : "grid gap-x-2 p-2"} style={{ gridTemplateColumns: `repeat(${row.length}, minmax(120px, 1fr))` }}>
                    {row.map((column) => (
                      <div key={column.key}>
                        <span className="px-1 text-[10px] uppercase text-muted-foreground">{column.label}</span>
                        <DecimalInput ariaLabel={`Banner ${column.key}`} value={banner.values?.[column.key] ?? banner.totals[column.key as "plan" | "fact" | "percent" | "difference"] ?? 0} onValueChange={(value) => update((next) => {
                          const target = next.banners![bannerIndex];
                          target.values = { ...(target.values ?? {}), [column.key]: value };
                        })} className={field} />
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            );
          })()}
          {banner.sectors.length > 0 && <table className="mt-2 w-full min-w-[360px] text-sm"><tbody>{banner.sectors.map((sector, rowIndex) => <tr key={rowIndex} className="border-t"><td className="p-1"><Input aria-label="Soha nomi" value={sector.label} onChange={(e) => update((next) => { next.banners![bannerIndex].sectors[rowIndex].label = e.target.value; })} className={field} /></td>{(banner.columns?.length ? banner.columns : DEFAULT_BANNER_COLUMNS).map((column) => <td key={column.key} className="p-1"><DecimalInput ariaLabel={`Soha ${column.key}`} value={sector.values?.[column.key] ?? sector[column.key as "plan" | "fact" | "percent" | "difference"] ?? 0} onValueChange={(value) => update((next) => {
            const target = next.banners![bannerIndex].sectors[rowIndex];
            target.values = { ...(target.values ?? {}), [column.key]: value };
          })} className={field} /></td>)}</tr>)}</tbody></table>}
          {banner.regions.length > 0 && <table className="mt-2 w-full min-w-[360px] text-sm"><tbody>{banner.regions.map((region, rowIndex) => <tr key={rowIndex} className="border-t"><td className="p-1"><Input aria-label="Hudud nomi" value={region.name} onChange={(e) => update((next) => { next.banners![bannerIndex].regions[rowIndex].name = e.target.value; })} className={field} /></td>{(banner.columns?.length ? banner.columns : DEFAULT_BANNER_COLUMNS).map((column) => <td key={column.key} className="p-1"><DecimalInput ariaLabel={`Hudud ${column.key}`} value={region[column.key as "plan" | "fact" | "percent" | "difference"] ?? 0} onValueChange={(value) => update((next) => { next.banners![bannerIndex].regions[rowIndex][column.key as "plan" | "fact" | "percent" | "difference"] = value; })} className={field} /></td>)}</tr>)}</tbody></table>}
        </section>
      ))}

      {(value.kpis ?? []).length > 0 && (
        <section className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {value.kpis.map((kpi, index) => (
            <div key={index} className="rounded-xl bg-[#4F6BED] p-3 text-white">
              <Input
                aria-label="KPI nomi"
                value={kpi.label}
                onChange={(e) => update((next) => { next.kpis[index].label = e.target.value; })}
                className={field}
              />
              <DecimalInput ariaLabel="KPI qiymati" value={kpi.value} onValueChange={(value) => update((next) => { next.kpis[index].value = value; })} className="mt-1 h-10 border-transparent bg-transparent px-1 text-2xl font-extrabold text-white hover:border-white/50 focus:border-white" />
              <Input
                aria-label="KPI birligi"
                value={kpi.unit ?? ""}
                onChange={(e) => update((next) => { next.kpis[index].unit = e.target.value; })}
                className={field}
              />
            </div>
          ))}
        </section>
      )}

      {(value.notes ?? []).map((note, index) => (
        <section key={index} className="rounded-xl border bg-card p-3">
          <Input
            aria-label="Izoh sarlavhasi"
            value={note.title}
            onChange={(e) => update((next) => { next.notes![index].title = e.target.value; })}
            className="mb-2 h-8 border-transparent bg-transparent px-1 font-bold hover:border-border focus:border-[#4F6BED]"
          />
          <Textarea
            aria-label="Izoh matni"
            value={note.text}
            onChange={(e) => update((next) => { next.notes![index].text = e.target.value; })}
            className="min-h-[72px] border-transparent bg-transparent px-1 hover:border-border focus:border-[#4F6BED]"
          />
        </section>
      ))}

      {(value.highlights ?? []).map((highlight, index) => (
        <section key={index} className="rounded-xl border bg-card p-3">
          <Input
            aria-label="Ro'yxat sarlavhasi"
            value={highlight.title}
            onChange={(e) => update((next) => { next.highlights[index].title = e.target.value; })}
            className="mb-2 h-8 border-transparent bg-transparent px-1 font-bold hover:border-border focus:border-[#4F6BED]"
          />
          {highlight.items.map((item, row) => (
            <div key={row} className="grid grid-cols-[1fr_120px] gap-2 py-1">
              <Input value={item.name} aria-label="Qator nomi" onChange={(e) => update((next) => { next.highlights[index].items[row].name = e.target.value; })} className={field} />
              <DecimalInput ariaLabel="Qator qiymati" value={item.value} onValueChange={(value) => update((next) => { next.highlights[index].items[row].value = value; })} className={field} />
            </div>
          ))}
        </section>
      ))}

      {(value.tables ?? []).map((table, tableIndex) => (
        <section key={tableIndex} className="overflow-x-auto rounded-xl border bg-card p-3">
          <Input value={table.title} aria-label="Jadval sarlavhasi" onChange={(e) => update((next) => { next.tables![tableIndex].title = e.target.value; })} className="mb-2 h-8 border-transparent bg-transparent px-1 font-bold hover:border-border focus:border-[#4F6BED]" />
          <table className="w-full min-w-[520px] text-sm">
            <thead><tr>{table.columns.map((column, columnIndex) => <th key={columnIndex} className="p-1 text-left"><Input value={column.label || column.column} aria-label="Ustun sarlavhasi" onChange={(e) => update((next) => { next.tables![tableIndex].columns[columnIndex].label = e.target.value; })} className={field} /></th>)}</tr></thead>
            <tbody>{table.rows.map((row, rowIndex) => <tr key={rowIndex} className="border-t">{table.columns.map((column, columnIndex) => {
              const isName = columnIndex === 0;
              const current = isName ? row.name : row.values[column.column] ?? "";
              return <td key={columnIndex} className="p-1">{column.numeric ? <DecimalInput ariaLabel="Jadval katagi" value={Number(current) || 0} onValueChange={(value) => update((next) => { next.tables![tableIndex].rows[rowIndex].values[column.column] = value; })} className={field} /> : <Input value={current} aria-label="Jadval katagi" onChange={(e) => update((next) => { if (isName) next.tables![tableIndex].rows[rowIndex].name = e.target.value; else next.tables![tableIndex].rows[rowIndex].values[column.column] = e.target.value; })} className={field} />}</td>;
            })}</tr>)}</tbody>
          </table>
        </section>
      ))}

      {(value.charts ?? []).map((chart, chartIndex) => (
        <section key={chartIndex} className="rounded-xl border bg-card p-3">
          <Input value={chart.title} aria-label="Diagramma sarlavhasi" onChange={(e) => update((next) => { next.charts![chartIndex].title = e.target.value; })} className="mb-2 h-8 border-transparent bg-transparent px-1 font-bold hover:border-border focus:border-[#4F6BED]" />
          <div className="overflow-x-auto"><table className="w-full min-w-[520px] text-sm"><thead><tr><th className="p-1 text-left"><Input value={chart.x_label ?? chart.x_key} aria-label="Diagramma X sarlavhasi" onChange={(e) => update((next) => { next.charts![chartIndex].x_label = e.target.value; })} className={field} /></th>{chart.series.map((series, seriesIndex) => <th key={series} className="p-1 text-left"><Input value={series} aria-label="Diagramma seriyasi" onChange={(e) => update((next) => { const current = next.charts![chartIndex]; current.series[seriesIndex] = e.target.value; current.data.forEach((row) => { row[e.target.value] = row[series]; delete row[series]; }); })} className={field} /></th>)}</tr></thead><tbody>{chart.data.map((row, rowIndex) => <tr key={rowIndex} className="border-t">{[chart.x_key, ...chart.series].map((key) => <td key={key} className="p-1"><Input value={row[key] ?? ""} aria-label="Diagramma qiymati" onChange={(e) => update((next) => { next.charts![chartIndex].data[rowIndex][key] = e.target.value; })} className={field} /></td>)}</tr>)}</tbody></table></div>
        </section>
      ))}
    </div>
  );
}
