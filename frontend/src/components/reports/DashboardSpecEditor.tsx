"use client";

/**
 * Dashboard ta'rifini ko'rish va tahrirlash — admin topshiriq yaratayotganda.
 *
 * Oqim: shablon Excel + promt → «Dashboardni yaratish» → AI ta'rif tuzadi va
 * shu yerda darhol ko'rinadi → admin nomlarni, ustunlarni, ranglarni
 * o'zgartiradi, blok qo'shadi/o'chiradi → «Qayta hisoblash» bilan natijani
 * ko'radi → topshiriq bilan birga saqlaydi.
 *
 * Raqamlar bu yerda ham hisoblanmaydi: har «qayta hisoblash» backendga
 * boradi (`dashboardPreview`), chunki hisoblash mantig'i bitta joyda — xodim
 * fayl yuklaganda ishlaydigan mantiqning AYNAN o'zi bo'lishi kerak.
 */

import { useState } from "react";
import { dashboardFilesApi } from "@hokimiyat/shared/api";
import type {
  ReportAggregate,
  ReportDashboardData,
  ReportDashboardSpec,
  ReportKpiTone,
} from "@hokimiyat/shared/types";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MSIcon } from "@/components/ui/ms-icon";
import ReportDashboard from "@/components/reports/ReportDashboard";

export type SheetColumn = { name: string; type: string };

const AGGREGATES: { value: ReportAggregate; label: string }[] = [
  { value: "sum", label: "Yig'indi" },
  { value: "avg", label: "O'rtacha" },
  { value: "max", label: "Eng katta" },
  { value: "min", label: "Eng kichik" },
  { value: "count", label: "Soni" },
];

const TONES: { value: ReportKpiTone; label: string }[] = [
  { value: "primary", label: "Ko'k" },
  { value: "success", label: "Yashil" },
  { value: "warning", label: "Sariq" },
  { value: "danger", label: "Qizil" },
  { value: "info", label: "Firuza" },
];

export const EMPTY_SPEC: ReportDashboardSpec = { kpis: [], highlights: [] };

export function isSpecEmpty(spec: ReportDashboardSpec | null | undefined): boolean {
  return !spec || (spec.kpis.length === 0 && spec.highlights.length === 0);
}

/** Oddiy `select` — Radix Select dialog ichida ichma-ich ochilganda sakraydi. */
function Picker<T extends string>({
  value,
  onChange,
  options,
  className,
}: {
  value: T;
  onChange: (v: T) => void;
  options: { value: T; label: string }[];
  className?: string;
}) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value as T)}
      className={
        className ??
        "h-9 w-full rounded-md border border-input bg-background px-2 text-xs"
      }
    >
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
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
  const [columns, setColumns] = useState<SheetColumn[]>([]);
  const [busy, setBusy] = useState<"generate" | "recompute" | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const numeric = columns.filter((c) => c.type === "number");
  // Fayl hali berilmagan bo'lsa (tahrirlash oynasi) ustunlar ro'yxati yo'q —
  // shunda tanlovlar ta'rifning o'zidagi nomlardan quriladi, aks holda
  // select'lar bo'sh ko'rinib, admin joriy qiymatni ham ko'rmasdi.
  const specNames = Array.from(
    new Set([
      ...(spec?.kpis ?? []).map((k) => k.column),
      ...(spec?.highlights ?? []).flatMap((h) => [h.category_column, h.value_column]),
    ]),
  );
  const toOptions = (names: string[]) => names.map((n) => ({ value: n, label: n }));
  const columnOptions = toOptions(
    columns.length ? columns.map((c) => c.name) : specNames,
  );
  const numericOptions = toOptions(
    numeric.length
      ? numeric.map((c) => c.name)
      : columns.length
        ? columns.map((c) => c.name)
        : specNames,
  );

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
      if (mode === "recompute" && spec) fd.append("spec", JSON.stringify(spec));
      const res = await dashboardFilesApi.dashboardPreview(fd);
      const data = res.data as {
        spec: ReportDashboardSpec;
        dashboard: ReportDashboardData;
        columns: SheetColumn[];
        ai_error?: string | null;
      };
      setColumns(data.columns ?? []);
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

  function patchKpi(i: number, patch: Partial<ReportDashboardSpec["kpis"][number]>) {
    if (!spec) return;
    const kpis = spec.kpis.map((k, idx) => (idx === i ? { ...k, ...patch } : k));
    onSpecChange({ ...spec, kpis });
  }

  function patchHighlight(
    i: number,
    patch: Partial<ReportDashboardSpec["highlights"][number]>,
  ) {
    if (!spec) return;
    const highlights = spec.highlights.map((h, idx) =>
      idx === i ? { ...h, ...patch } : h,
    );
    onSpecChange({ ...spec, highlights });
  }

  const canAdd = columns.length > 0;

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
              {busy === "recompute" ? "Hisoblanmoqda..." : "Qayta hisoblash"}
            </Button>
          )}
        </div>
      </div>

      {!file && (
        <p className="text-[11px] text-muted-foreground">
          Dashboard shablon Excel ustunlari bo&apos;yicha quriladi — avval shablon
          faylni tanlang.
        </p>
      )}
      {err && <p className="text-xs text-destructive">{err}</p>}
      {note && <p className="text-[11px] text-amber-600">{note}</p>}

      {/* Bloklar ro'yxati saqlangan ta'rif bo'lsa ham ko'rinadi (tahrirlash
          oynasi), raqamlar esa faqat fayl berilib hisoblangandan keyin. */}
      {(preview || !isSpecEmpty(spec)) && (
        <>
          {preview && <ReportDashboard data={preview} />}

          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <Label className="text-xs">Ko&apos;rsatkich bloklari</Label>
              {canAdd && (
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  className="h-7 px-2 text-xs"
                  onClick={() =>
                    onSpecChange({
                      ...(spec ?? EMPTY_SPEC),
                      kpis: [
                        ...(spec?.kpis ?? []),
                        {
                          label: (numeric[0] ?? columns[0]).name,
                          column: (numeric[0] ?? columns[0]).name,
                          aggregate: numeric.length ? "sum" : "count",
                          unit: "",
                          tone: "primary",
                        },
                      ],
                    })
                  }
                >
                  <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
                  Qo&apos;shish
                </Button>
              )}
            </div>

            {(spec?.kpis ?? []).map((kpi, i) => (
              <div key={i} className="grid grid-cols-12 gap-1.5">
                <Input
                  className="col-span-4 h-9 text-xs"
                  value={kpi.label}
                  placeholder="Blok nomi"
                  onChange={(e) => patchKpi(i, { label: e.target.value })}
                />
                <div className="col-span-3">
                  <Picker
                    value={kpi.column}
                    onChange={(v) => patchKpi(i, { column: v })}
                    options={columnOptions}
                  />
                </div>
                <div className="col-span-2">
                  <Picker
                    value={kpi.aggregate}
                    onChange={(v) => patchKpi(i, { aggregate: v })}
                    options={AGGREGATES}
                  />
                </div>
                <div className="col-span-2">
                  <Picker
                    value={kpi.tone}
                    onChange={(v) => patchKpi(i, { tone: v })}
                    options={TONES}
                  />
                </div>
                <Button
                  type="button"
                  size="icon"
                  variant="ghost"
                  className="col-span-1 h-9 w-9"
                  aria-label="O'chirish"
                  onClick={() =>
                    onSpecChange({
                      ...(spec ?? EMPTY_SPEC),
                      kpis: (spec?.kpis ?? []).filter((_, idx) => idx !== i),
                    })
                  }
                >
                  <MSIcon name="close" className="h-4 w-4" />
                </Button>
              </div>
            ))}
          </div>

          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <Label className="text-xs">Eng yaxshi / eng past bloklari</Label>
              {canAdd && numeric.length > 0 && columns.length > 1 && (
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  className="h-7 px-2 text-xs"
                  onClick={() => {
                    const cat =
                      columns.find((c) => c.type !== "number") ?? columns[0];
                    onSpecChange({
                      ...(spec ?? EMPTY_SPEC),
                      highlights: [
                        ...(spec?.highlights ?? []),
                        {
                          title: `Eng yuqori — ${cat.name}`,
                          category_column: cat.name,
                          value_column: numeric[0].name,
                          aggregate: "sum",
                          direction: "best",
                          unit: "",
                        },
                      ],
                    });
                  }}
                >
                  <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
                  Qo&apos;shish
                </Button>
              )}
            </div>

            {(spec?.highlights ?? []).map((h, i) => (
              <div key={i} className="grid grid-cols-12 gap-1.5">
                <Input
                  className="col-span-4 h-9 text-xs"
                  value={h.title}
                  placeholder="Blok sarlavhasi"
                  onChange={(e) => patchHighlight(i, { title: e.target.value })}
                />
                <div className="col-span-3">
                  <Picker
                    value={h.category_column}
                    onChange={(v) => patchHighlight(i, { category_column: v })}
                    options={columnOptions}
                  />
                </div>
                <div className="col-span-2">
                  <Picker
                    value={h.value_column}
                    onChange={(v) => patchHighlight(i, { value_column: v })}
                    options={numericOptions}
                  />
                </div>
                <div className="col-span-2">
                  <Picker
                    value={h.direction}
                    onChange={(v) => patchHighlight(i, { direction: v })}
                    options={[
                      { value: "best" as const, label: "Eng yaxshi" },
                      { value: "worst" as const, label: "Eng past" },
                    ]}
                  />
                </div>
                <Button
                  type="button"
                  size="icon"
                  variant="ghost"
                  className="col-span-1 h-9 w-9"
                  aria-label="O'chirish"
                  onClick={() =>
                    onSpecChange({
                      ...(spec ?? EMPTY_SPEC),
                      highlights: (spec?.highlights ?? []).filter(
                        (_, idx) => idx !== i,
                      ),
                    })
                  }
                >
                  <MSIcon name="close" className="h-4 w-4" />
                </Button>
              </div>
            ))}
          </div>

          <p className="text-[11px] text-muted-foreground">
            Bu ko&apos;rinish saqlanadi: xodim har safar yangi fayl yuklaganda
            aynan shu bloklar yangi raqamlar bilan qayta hisoblanadi.
          </p>
        </>
      )}
    </div>
  );
}
