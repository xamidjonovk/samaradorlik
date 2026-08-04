"use client";

/**
 * Dashboard ta'rifini to'liq tahrirlash — admin topshiriq yaratayotganda.
 *
 * Oqim: shablon Excel + promt → «Dashboardni yaratish» → AI ta'rif tuzadi va
 * shu yerda darhol ko'rinadi → admin har bir elementni to'liq tahrirlaydi
 * (nom, varaq, ustun, jamlash usuli, o'lchov birligi, rang, tartib), yangi
 * element qo'shadi yoki o'chiradi → «Qayta hisoblash» bilan natijani ko'radi →
 * topshiriq bilan birga saqlaydi. Keyin xodim har safar fayl yuklaganda AYNAN
 * shu ta'rif yangi raqamlar bilan qayta hisoblanadi.
 *
 * To'rt xil element:
 *   • Ko'rsatkich  — bitta raqamli kartochka (jadval ustunidan yoki qo'lda);
 *   • Diagramma    — chiziqli / ustunli / maydonli / doiraviy;
 *   • Eng yaxshi/past — reyting ro'yxati;
 *   • Izoh         — erkin matn (jadvalga bog'liq emas).
 *
 * Raqamlar bu yerda HISOBLANMAYDI: har «qayta hisoblash» backendga boradi,
 * chunki hisoblash mantig'i xodim fayl yuklaganda ishlaydigan mantiqning
 * AYNAN o'zi bo'lishi kerak.
 */

import { useState } from "react";
import { dashboardFilesApi } from "@hokimiyat/shared/api";
import type {
  ReportAggregate,
  ReportChartType,
  ReportDashboardData,
  ReportDashboardSpec,
  ReportKpiTone,
  ReportSheet,
} from "@hokimiyat/shared/types";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MSIcon } from "@/components/ui/ms-icon";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import ReportDashboard from "@/components/reports/ReportDashboard";

const AGGREGATES: { value: ReportAggregate; label: string }[] = [
  { value: "sum", label: "Yig'indi" },
  { value: "avg", label: "O'rtacha" },
  { value: "max", label: "Eng katta" },
  { value: "min", label: "Eng kichik" },
  { value: "count", label: "Qatorlar soni" },
];

const TONES: { value: ReportKpiTone; label: string }[] = [
  { value: "primary", label: "Binafsha" },
  { value: "success", label: "Yashil" },
  { value: "warning", label: "Sariq" },
  { value: "danger", label: "Qizil" },
  { value: "info", label: "Ko'k" },
];

const CHART_TYPES: { value: ReportChartType; label: string }[] = [
  { value: "bar", label: "Ustunli" },
  { value: "line", label: "Chiziqli" },
  { value: "area", label: "Maydonli" },
  { value: "pie", label: "Doiraviy" },
];

const SOURCES = [
  { value: "column" as const, label: "Jadval ustunidan" },
  { value: "manual" as const, label: "Qo'lda kiritilgan" },
];

export const EMPTY_SPEC: ReportDashboardSpec = {
  kpis: [],
  highlights: [],
  charts: [],
  notes: [],
};

export function isSpecEmpty(spec: ReportDashboardSpec | null | undefined): boolean {
  if (!spec) return true;
  return (
    (spec.kpis?.length ?? 0) === 0 &&
    (spec.highlights?.length ?? 0) === 0 &&
    (spec.charts?.length ?? 0) === 0 &&
    (spec.notes?.length ?? 0) === 0
  );
}

/** Oddiy `select` — Radix Select dialog ichida ichma-ich ochilganda sakraydi. */
function Picker<T extends string>({
  value,
  onChange,
  options,
  disabled,
}: {
  value: T;
  onChange: (v: T) => void;
  options: { value: T; label: string }[];
  disabled?: boolean;
}) {
  return (
    <select
      value={value}
      disabled={disabled}
      onChange={(e) => onChange(e.target.value as T)}
      className="h-9 w-full rounded-md border border-input bg-background px-2 text-xs disabled:opacity-50"
    >
      {options.length === 0 && <option value="">—</option>}
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );
}

function Field({
  label,
  className,
  children,
}: {
  label: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={cn("space-y-1", className)}>
      <Label className="text-[10px] uppercase tracking-wide text-muted-foreground">
        {label}
      </Label>
      {children}
    </div>
  );
}

/** Bitta element uchun ramka: turi, tartibi va o'chirish tugmasi. */
function Block({
  icon,
  kind,
  index,
  total,
  onMove,
  onRemove,
  children,
}: {
  icon: string;
  kind: string;
  index: number;
  total: number;
  onMove: (dir: -1 | 1) => void;
  onRemove: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className="rounded-[12px] border bg-muted/20 p-2.5">
      <div className="mb-2 flex items-center gap-1.5">
        <MSIcon name={icon} className="h-3.5 w-3.5 text-muted-foreground" />
        <span className="text-[11px] font-semibold text-muted-foreground">
          {kind} #{index + 1}
        </span>
        <div className="ml-auto flex items-center gap-0.5">
          <Button
            type="button"
            size="icon"
            variant="ghost"
            className="h-7 w-7"
            aria-label="Yuqoriga"
            disabled={index === 0}
            onClick={() => onMove(-1)}
          >
            <MSIcon name="arrow_upward" className="h-3.5 w-3.5" />
          </Button>
          <Button
            type="button"
            size="icon"
            variant="ghost"
            className="h-7 w-7"
            aria-label="Pastga"
            disabled={index === total - 1}
            onClick={() => onMove(1)}
          >
            <MSIcon name="arrow_downward" className="h-3.5 w-3.5" />
          </Button>
          <Button
            type="button"
            size="icon"
            variant="ghost"
            className="h-7 w-7 text-destructive"
            aria-label="O'chirish"
            onClick={onRemove}
          >
            <MSIcon name="delete" className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>
      {children}
    </div>
  );
}

export default function DashboardSpecEditor({
  file,
  promptText,
  title,
  spec,
  onSpecChange,
}: {
  /** Shablon Excel. Bo'lmasa dashboard tuzib bo'lmaydi — nimadan hisoblash noma'lum. */
  file: File | null;
  promptText: string;
  title: string;
  spec: ReportDashboardSpec | null;
  onSpecChange: (spec: ReportDashboardSpec | null) => void;
}) {
  const [preview, setPreview] = useState<ReportDashboardData | null>(null);
  const [sheets, setSheets] = useState<ReportSheet[]>([]);
  const [busy, setBusy] = useState<"generate" | "recompute" | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const current: ReportDashboardSpec = {
    kpis: spec?.kpis ?? [],
    highlights: spec?.highlights ?? [],
    charts: spec?.charts ?? [],
    notes: spec?.notes ?? [],
  };

  function sheetOf(name?: string): ReportSheet | undefined {
    if (!sheets.length) return undefined;
    return sheets.find((s) => s.sheet_name === name) ?? sheets[0];
  }

  /** Ustun tanlovi — turi bilan birga ko'rsatiladi, shunda qaysi ustun
   *  raqamli ekani darhol ko'rinadi. */
  function columnOptions(sheetName?: string, numericOnly = false) {
    const sheet = sheetOf(sheetName);
    if (!sheet) {
      // Fayl hali berilmagan (tahrirlash oynasi) — tanlovlar ta'rifning
      // o'zidagi nomlardan quriladi, aks holda select bo'sh ko'rinardi.
      const names = new Set<string>();
      current.kpis.forEach((k) => k.column && names.add(k.column));
      current.highlights.forEach((h) => {
        names.add(h.category_column);
        names.add(h.value_column);
      });
      current.charts.forEach((c) => {
        names.add(c.x_column);
        c.y_columns.forEach((y) => names.add(y));
      });
      return [...names].map((n) => ({ value: n, label: n }));
    }
    const cols = numericOnly
      ? sheet.columns.filter((c) => c.type === "number")
      : sheet.columns;
    return (cols.length ? cols : sheet.columns).map((c) => ({
      value: c.name,
      label: `${c.name} · ${c.type === "number" ? "raqam" : c.type === "date" ? "sana" : "matn"}`,
    }));
  }

  const sheetOptions = sheets.map((s) => ({
    value: s.sheet_name,
    label: `${s.sheet_name} (${s.row_count} qator)`,
  }));

  async function run(mode: "generate" | "recompute") {
    if (!file) {
      setErr("Avval shablon Excel faylni tanlang.");
      return;
    }
    setBusy(mode);
    setErr(null);
    setNote(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("prompt_text", promptText);
      fd.append("title", title);
      // `generate` — AI ta'rif tuzsin; `recompute` — mavjud ta'rifni qo'llasin.
      if (mode === "recompute") fd.append("spec", JSON.stringify(current));
      const res = await dashboardFilesApi.dashboardPreview(fd);
      const data = res.data as {
        spec: ReportDashboardSpec;
        dashboard: ReportDashboardData;
        sheets: ReportSheet[];
        ai_error?: string | null;
      };
      setSheets(data.sheets ?? []);
      setPreview(data.dashboard);
      onSpecChange(data.spec);
      setNote(data.ai_error ?? null);
    } catch (e: unknown) {
      setErr(
        (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
          "Dashboardni yaratib bo'lmadi.",
      );
    } finally {
      setBusy(null);
    }
  }

  // ── ro'yxat amallari ──────────────────────────────────────────────────────

  function replace<K extends keyof ReportDashboardSpec>(
    key: K,
    list: ReportDashboardSpec[K],
  ) {
    onSpecChange({ ...current, [key]: list });
  }

  function patch<K extends keyof ReportDashboardSpec>(
    key: K,
    index: number,
    value: Partial<ReportDashboardSpec[K][number]>,
  ) {
    replace(
      key,
      current[key].map((row, i) =>
        i === index ? { ...row, ...value } : row,
      ) as ReportDashboardSpec[K],
    );
  }

  function move<K extends keyof ReportDashboardSpec>(key: K, index: number, dir: -1 | 1) {
    const list = [...current[key]] as ReportDashboardSpec[K];
    const target = index + dir;
    if (target < 0 || target >= list.length) return;
    [list[index], list[target]] = [list[target], list[index]];
    replace(key, list);
  }

  function removeAt<K extends keyof ReportDashboardSpec>(key: K, index: number) {
    replace(
      key,
      current[key].filter((_, i) => i !== index) as ReportDashboardSpec[K],
    );
  }

  // ── yangi element qo'shish ────────────────────────────────────────────────

  const firstSheet = sheets[0];
  const firstNumeric = firstSheet?.columns.find((c) => c.type === "number");
  const firstText = firstSheet?.columns.find((c) => c.type !== "number");
  const hasSheets = sheets.length > 0;

  function addKpi() {
    if (!firstSheet) return;
    const col = firstNumeric ?? firstSheet.columns[0];
    replace("kpis", [
      ...current.kpis,
      {
        label: col.name,
        sheet: firstSheet.sheet_name,
        column: col.name,
        aggregate: firstNumeric ? "sum" : "count",
        source: "column",
        manual_value: null,
        unit: "",
        tone: "primary",
      },
    ]);
  }

  function addManualKpi() {
    replace("kpis", [
      ...current.kpis,
      {
        label: "Yangi ko'rsatkich",
        sheet: "",
        column: "",
        aggregate: "sum",
        source: "manual",
        manual_value: 0,
        unit: "",
        tone: "warning",
      },
    ]);
  }

  function addChart() {
    if (!firstSheet || !firstNumeric) return;
    const x = firstText ?? firstSheet.columns[0];
    replace("charts", [
      ...current.charts,
      {
        title: `${x.name} bo'yicha ${firstNumeric.name}`,
        sheet: firstSheet.sheet_name,
        type: "bar",
        x_column: x.name,
        y_columns: [firstNumeric.name],
        aggregate: "sum",
        unit: "",
      },
    ]);
  }

  function addHighlight() {
    if (!firstSheet || !firstNumeric || !firstText) return;
    replace("highlights", [
      ...current.highlights,
      {
        title: `Eng yuqori — ${firstText.name}`,
        sheet: firstSheet.sheet_name,
        category_column: firstText.name,
        value_column: firstNumeric.name,
        aggregate: "sum",
        direction: "best",
        limit: 5,
        unit: "",
      },
    ]);
  }

  function addNote() {
    replace("notes", [
      ...current.notes,
      { title: "", text: "", tone: "info" },
    ]);
  }

  const showEditor = preview !== null || !isSpecEmpty(spec);

  return (
    <div className="space-y-3 rounded-md border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium">Dashboard ko&apos;rinishi</span>
        <span className="text-[11px] text-muted-foreground">
          shablon fayl va promt asosida
        </span>
        <div className="ml-auto flex gap-2">
          <Button
            type="button"
            size="sm"
            variant="secondary"
            disabled={!file || busy !== null}
            onClick={() => run("generate")}
          >
            <MSIcon name="auto_awesome" className="mr-1 h-4 w-4" />
            {busy === "generate"
              ? "Yaratilmoqda..."
              : preview
                ? "Qaytadan yaratish"
                : "Dashboardni yaratish"}
          </Button>
          {!isSpecEmpty(spec) && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={!file || busy !== null}
              onClick={() => run("recompute")}
            >
              <MSIcon name="refresh" className="mr-1 h-4 w-4" />
              {busy === "recompute" ? "Hisoblanmoqda..." : "Qayta hisoblash"}
            </Button>
          )}
        </div>
      </div>

      {!file && (
        <p className="text-[11px] text-muted-foreground">
          Dashboard shablon Excel ustunlari bo&apos;yicha quriladi — avval shablon
          faylni tanlang. Promtda diagramma yoki varaq nomi aytilsa (masalan
          «Oylik dinamika varag&apos;idan chiziqli diagramma»), AI o&apos;shanga
          amal qiladi.
        </p>
      )}
      {err && <p className="text-xs text-destructive">{err}</p>}
      {note && <p className="text-[11px] text-amber-600">{note}</p>}
      {sheets.length > 1 && (
        <p className="text-[11px] text-muted-foreground">
          Faylda {sheets.length} ta varaq topildi — har bir element o&apos;z
          varag&apos;idan hisoblanadi.
        </p>
      )}

      {showEditor && (
        <>
          {preview && <ReportDashboard data={preview} />}

          {/* Yangi element qo'shish — bitta joyda, hamma turi ko'rinib turadi. */}
          <div className="flex flex-wrap items-center gap-1.5 rounded-[12px] border border-dashed p-2">
            <span className="mr-1 text-[11px] font-medium text-muted-foreground">
              Element qo&apos;shish:
            </span>
            <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs"
              disabled={!hasSheets} onClick={addKpi}>
              <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
              Ko&apos;rsatkich
            </Button>
            <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs"
              disabled={!hasSheets || !firstNumeric} onClick={addChart}>
              <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
              Diagramma
            </Button>
            <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs"
              disabled={!hasSheets || !firstNumeric || !firstText} onClick={addHighlight}>
              <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
              Eng yaxshi/past
            </Button>
            <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs"
              onClick={addManualKpi}>
              <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
              Qo&apos;lda raqam
            </Button>
            <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs"
              onClick={addNote}>
              <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
              Izoh matni
            </Button>
          </div>

          {/* ── ko'rsatkichlar ── */}
          {current.kpis.length > 0 && (
            <div className="space-y-2">
              <Label className="text-xs">Ko&apos;rsatkich kartochkalari</Label>
              {current.kpis.map((kpi, i) => {
                const manual = kpi.source === "manual";
                return (
                  <Block
                    key={i}
                    icon="donut_small"
                    kind="Ko'rsatkich"
                    index={i}
                    total={current.kpis.length}
                    onMove={(d) => move("kpis", i, d)}
                    onRemove={() => removeAt("kpis", i)}
                  >
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      <Field label="Nomi" className="col-span-2">
                        <Input
                          className="h-9 text-xs"
                          value={kpi.label}
                          onChange={(e) => patch("kpis", i, { label: e.target.value })}
                        />
                      </Field>
                      <Field label="Manba">
                        <Picker
                          value={kpi.source ?? "column"}
                          onChange={(v) =>
                            patch("kpis", i, {
                              source: v,
                              manual_value: v === "manual" ? (kpi.manual_value ?? 0) : null,
                            })
                          }
                          options={SOURCES}
                        />
                      </Field>
                      <Field label="Rang">
                        <Picker
                          value={kpi.tone}
                          onChange={(v) => patch("kpis", i, { tone: v })}
                          options={TONES}
                        />
                      </Field>

                      {manual ? (
                        <Field label="Qiymat" className="col-span-2">
                          <Input
                            className="h-9 text-xs"
                            type="number"
                            value={kpi.manual_value ?? 0}
                            onChange={(e) =>
                              patch("kpis", i, { manual_value: Number(e.target.value) })
                            }
                          />
                        </Field>
                      ) : (
                        <>
                          {sheets.length > 1 && (
                            <Field label="Varaq">
                              <Picker
                                value={kpi.sheet ?? ""}
                                onChange={(v) => patch("kpis", i, { sheet: v })}
                                options={sheetOptions}
                              />
                            </Field>
                          )}
                          <Field label="Excel ustuni">
                            <Picker
                              value={kpi.column}
                              onChange={(v) => patch("kpis", i, { column: v })}
                              options={columnOptions(kpi.sheet)}
                            />
                          </Field>
                          <Field label="Jamlash">
                            <Picker
                              value={kpi.aggregate}
                              onChange={(v) => patch("kpis", i, { aggregate: v })}
                              options={AGGREGATES}
                            />
                          </Field>
                        </>
                      )}

                      <Field label="O'lchov birligi">
                        <Input
                          className="h-9 text-xs"
                          value={kpi.unit}
                          placeholder="so'm / ta / %"
                          onChange={(e) => patch("kpis", i, { unit: e.target.value })}
                        />
                      </Field>
                    </div>
                  </Block>
                );
              })}
            </div>
          )}

          {/* ── diagrammalar ── */}
          {current.charts.length > 0 && (
            <div className="space-y-2">
              <Label className="text-xs">Diagrammalar</Label>
              {current.charts.map((chart, i) => (
                <Block
                  key={i}
                  icon="bar_chart"
                  kind="Diagramma"
                  index={i}
                  total={current.charts.length}
                  onMove={(d) => move("charts", i, d)}
                  onRemove={() => removeAt("charts", i)}
                >
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    <Field label="Sarlavha" className="col-span-2">
                      <Input
                        className="h-9 text-xs"
                        value={chart.title}
                        onChange={(e) => patch("charts", i, { title: e.target.value })}
                      />
                    </Field>
                    <Field label="Turi">
                      <Picker
                        value={chart.type}
                        onChange={(v) =>
                          patch("charts", i, {
                            type: v,
                            // Doiraviy diagramma bitta o'lchovni ko'rsatadi.
                            y_columns:
                              v === "pie" ? chart.y_columns.slice(0, 1) : chart.y_columns,
                          })
                        }
                        options={CHART_TYPES}
                      />
                    </Field>
                    {sheets.length > 1 && (
                      <Field label="Varaq">
                        <Picker
                          value={chart.sheet ?? ""}
                          onChange={(v) => patch("charts", i, { sheet: v })}
                          options={sheetOptions}
                        />
                      </Field>
                    )}
                    <Field label="X o'qi (kategoriya)">
                      <Picker
                        value={chart.x_column}
                        onChange={(v) => patch("charts", i, { x_column: v })}
                        options={columnOptions(chart.sheet)}
                      />
                    </Field>
                    <Field label="Jamlash">
                      <Picker
                        value={chart.aggregate}
                        onChange={(v) => patch("charts", i, { aggregate: v })}
                        options={AGGREGATES}
                      />
                    </Field>
                    <Field label="O'lchov birligi">
                      <Input
                        className="h-9 text-xs"
                        value={chart.unit}
                        placeholder="so'm / ta / %"
                        onChange={(e) => patch("charts", i, { unit: e.target.value })}
                      />
                    </Field>

                    <Field label="Y o'qi — o'lchanadigan ustunlar" className="col-span-2 sm:col-span-4">
                      <div className="flex flex-wrap gap-1.5">
                        {/* X o'qidagi ustun o'lchov bo'la olmaydi — backend uni
                            baribir tashlab yuboradi, shuning uchun taklif ham
                            qilinmaydi. */}
                        {columnOptions(chart.sheet, true)
                          .filter((opt) => opt.value !== chart.x_column)
                          .map((opt) => {
                            const on = chart.y_columns.includes(opt.value);
                            return (
                              <button
                                key={opt.value}
                                type="button"
                                onClick={() => {
                                  const next = on
                                    ? chart.y_columns.filter((y) => y !== opt.value)
                                    : [...chart.y_columns, opt.value];
                                  // Doiraviyda bitta, qolganida ko'pi bilan 5 ta.
                                  patch("charts", i, {
                                    y_columns:
                                      chart.type === "pie" ? next.slice(-1) : next.slice(0, 5),
                                  });
                                }}
                                className={cn(
                                  "rounded-full border px-2.5 py-1 text-[11px] transition-colors",
                                  on
                                    ? "border-transparent bg-[#4F6BED] text-white"
                                    : "border-input bg-background hover:bg-muted",
                                )}
                              >
                                {opt.value}
                              </button>
                            );
                          })}
                      </div>
                    </Field>
                  </div>
                </Block>
              ))}
            </div>
          )}

          {/* ── eng yaxshi / eng past ── */}
          {current.highlights.length > 0 && (
            <div className="space-y-2">
              <Label className="text-xs">Eng yaxshi / eng past ro&apos;yxatlari</Label>
              {current.highlights.map((h, i) => (
                <Block
                  key={i}
                  icon="leaderboard"
                  kind="Reyting"
                  index={i}
                  total={current.highlights.length}
                  onMove={(d) => move("highlights", i, d)}
                  onRemove={() => removeAt("highlights", i)}
                >
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    <Field label="Sarlavha" className="col-span-2">
                      <Input
                        className="h-9 text-xs"
                        value={h.title}
                        onChange={(e) => patch("highlights", i, { title: e.target.value })}
                      />
                    </Field>
                    <Field label="Yo'nalish">
                      <Picker
                        value={h.direction}
                        onChange={(v) => patch("highlights", i, { direction: v })}
                        options={[
                          { value: "best" as const, label: "Eng yaxshi" },
                          { value: "worst" as const, label: "Eng past" },
                        ]}
                      />
                    </Field>
                    <Field label="Nechta qator">
                      <Input
                        className="h-9 text-xs"
                        type="number"
                        min={2}
                        max={10}
                        value={h.limit ?? 5}
                        onChange={(e) =>
                          patch("highlights", i, {
                            limit: Math.max(2, Math.min(10, Number(e.target.value) || 5)),
                          })
                        }
                      />
                    </Field>
                    {sheets.length > 1 && (
                      <Field label="Varaq">
                        <Picker
                          value={h.sheet ?? ""}
                          onChange={(v) => patch("highlights", i, { sheet: v })}
                          options={sheetOptions}
                        />
                      </Field>
                    )}
                    <Field label="Nomlar ustuni">
                      <Picker
                        value={h.category_column}
                        onChange={(v) => patch("highlights", i, { category_column: v })}
                        options={columnOptions(h.sheet)}
                      />
                    </Field>
                    <Field label="Qiymat ustuni">
                      <Picker
                        value={h.value_column}
                        onChange={(v) => patch("highlights", i, { value_column: v })}
                        options={columnOptions(h.sheet, true)}
                      />
                    </Field>
                    <Field label="Jamlash">
                      <Picker
                        value={h.aggregate}
                        onChange={(v) => patch("highlights", i, { aggregate: v })}
                        options={AGGREGATES}
                      />
                    </Field>
                    <Field label="O'lchov birligi">
                      <Input
                        className="h-9 text-xs"
                        value={h.unit}
                        placeholder="so'm / ta / %"
                        onChange={(e) => patch("highlights", i, { unit: e.target.value })}
                      />
                    </Field>
                  </div>
                </Block>
              ))}
            </div>
          )}

          {/* ── izohlar ── */}
          {current.notes.length > 0 && (
            <div className="space-y-2">
              <Label className="text-xs">Izoh matnlari</Label>
              {current.notes.map((n, i) => (
                <Block
                  key={i}
                  icon="sticky_note_2"
                  kind="Izoh"
                  index={i}
                  total={current.notes.length}
                  onMove={(d) => move("notes", i, d)}
                  onRemove={() => removeAt("notes", i)}
                >
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    <Field label="Sarlavha (ixtiyoriy)" className="col-span-2 sm:col-span-3">
                      <Input
                        className="h-9 text-xs"
                        value={n.title ?? ""}
                        onChange={(e) => patch("notes", i, { title: e.target.value })}
                      />
                    </Field>
                    <Field label="Rang">
                      <Picker
                        value={n.tone}
                        onChange={(v) => patch("notes", i, { tone: v })}
                        options={TONES}
                      />
                    </Field>
                    <Field label="Matn" className="col-span-2 sm:col-span-4">
                      <Textarea
                        rows={2}
                        className="text-xs"
                        value={n.text}
                        placeholder="Dashboardda ko'rinadigan izoh"
                        onChange={(e) => patch("notes", i, { text: e.target.value })}
                      />
                    </Field>
                  </div>
                </Block>
              ))}
            </div>
          )}

          <p className="text-[11px] text-muted-foreground">
            Tahrirlagandan keyin <b>Qayta hisoblash</b> tugmasi natijani shu
            yerda ko&apos;rsatadi. Saqlangan ko&apos;rinish keyin o&apos;zgarmaydi:
            xodim har safar yangi fayl yuklaganda aynan shu elementlar yangi
            raqamlar bilan qayta hisoblanadi.
          </p>
        </>
      )}
    </div>
  );
}
