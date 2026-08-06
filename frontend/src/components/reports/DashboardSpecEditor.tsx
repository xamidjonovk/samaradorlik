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
  // «Aynan shu katak» — pastdagi «qator tanlash» bilan birga ishlaydi.
  { value: "first", label: "Aniq qiymat (birinchi mos qator)" },
  { value: "last", label: "Aniq qiymat (oxirgi mos qator)" },
];

const TONES: { value: ReportKpiTone; label: string }[] = [
  { value: "primary", label: "Binafsha" },
  { value: "success", label: "Yashil" },
  { value: "warning", label: "Sariq" },
  { value: "danger", label: "Qizil" },
  { value: "info", label: "Ko'k" },
];

const CHART_TYPES: { value: ReportChartType; label: string }[] = [
  { value: "bar", label: "Vertikal ustunli" },
  { value: "hbar", label: "Gorizontal ustunli" },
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
  tables: [],
};

export function isSpecEmpty(spec: ReportDashboardSpec | null | undefined): boolean {
  if (!spec) return true;
  return (
    (spec.kpis?.length ?? 0) === 0 &&
    (spec.highlights?.length ?? 0) === 0 &&
    (spec.charts?.length ?? 0) === 0 &&
    (spec.tables?.length ?? 0) === 0 &&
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

/** «Qaysi qatorlardan» — uchala blok turida bir xil ko'rinadi.
 *
 *  Hokimlik jadvallarida taqqoslanadigan qatorlar orasida yig'indi qatori
 *  («Жами», «Toshkent viloyati») va o'rtada takrorlangan sarlavha
 *  («Ҳудуд номи») uchraydi. Bayroq ularni avtomatik tashlab ketadi, oraliq
 *  esa aniq chegara qo'yish kerak bo'lganda ishlatiladi. */
function RowScopeFields({
  value,
  onChange,
  rowCount,
}: {
  value: { row_from?: number | null; row_to?: number | null; skip_totals?: boolean };
  onChange: (patch: {
    row_from?: number | null;
    row_to?: number | null;
    skip_totals?: boolean;
  }) => void;
  rowCount?: number;
}) {
  const num = (raw: string) => {
    const n = Number(raw);
    return raw.trim() === "" || !Number.isFinite(n) || n < 1 ? null : Math.floor(n);
  };
  return (
    <>
      <Field label={`Qatordan${rowCount ? ` (jami ${rowCount})` : ""}`}>
        <Input
          className="h-9 text-xs"
          type="number"
          min={1}
          placeholder="1"
          value={value.row_from ?? ""}
          onChange={(e) => onChange({ row_from: num(e.target.value) })}
        />
      </Field>
      <Field label="Qatorgacha">
        <Input
          className="h-9 text-xs"
          type="number"
          min={1}
          placeholder={rowCount ? String(rowCount) : "oxirigacha"}
          value={value.row_to ?? ""}
          onChange={(e) => onChange({ row_to: num(e.target.value) })}
        />
      </Field>
      <Field label="Yig'indi qatorlari" className="col-span-2">
        <label className="flex h-9 items-center gap-2 text-xs">
          <input
            type="checkbox"
            checked={value.skip_totals !== false}
            onChange={(e) => onChange({ skip_totals: e.target.checked })}
          />
          «Jami», «Жами», «... viloyati» va takrorlangan sarlavha qatorlarini
          tashlab ket
        </label>
      </Field>
    </>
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

export type SpecPreview = {
  spec: ReportDashboardSpec;
  dashboard: ReportDashboardData;
  sheets: ReportSheet[];
  ai_error?: string | null;
};

export default function DashboardSpecEditor({
  file,
  promptText,
  title,
  spec,
  onSpecChange,
  recompute,
  askAi,
  availableSheets,
  initialPreview,
  recomputeLabel = "Qayta hisoblash",
  autoApply = false,
}: {
  /** Shablon Excel. Bo'lmasa dashboard tuzib bo'lmaydi — nimadan hisoblash noma'lum. */
  file: File | null;
  promptText: string;
  title: string;
  spec: ReportDashboardSpec | null;
  onSpecChange: (spec: ReportDashboardSpec | null) => void;
  /** Berilsa — hisoblash shu funksiya orqali ketadi (yuklangan hisobotni
   *  tahrirlash yo'li: fayl serverda turibdi, qayta yuklash shart emas), va
   *  AI'ga qayta murojaat tugmasi ko'rsatilmaydi. */
  recompute?: (spec: ReportDashboardSpec) => Promise<SpecPreview>;
  /** «Promtga qo'shimcha qo'shib yangi element qo'shdirish». Berilsa, AI
   *  MAVJUD ta'rif ustiga so'ralgan blokni qo'shadi — noldan tuzmaydi, ya'ni
   *  bir jumla butun ko'rinishni o'chirib yubormaydi. */
  askAi?: (spec: ReportDashboardSpec, prompt: string) => Promise<SpecPreview>;
  /** Fayl varaqlari, tashqaridan yuklab berilgan. Berilmasa ro'yxat faqat
   *  birinchi qayta hisoblashdan keyin to'ladi — va unga qadar «Element
   *  qo'shish» tugmalari o'chiq turadi. */
  availableSheets?: ReportSheet[];
  /** Boshlang'ich ko'rinish — `recompute` rejimida birinchi renderdayoq
   *  dashboard ko'rinib tursin. */
  initialPreview?: SpecPreview | null;
  recomputeLabel?: string;
  /** Blok qo'shilgan/o'chirilgan/ko'chirilganda darhol `recompute` chaqirilsin.
   *  Xodim tomonida shu yoqiladi: «o'chirdim» degani «o'chdi» bo'lishi kerak,
   *  qo'shimcha tugma qidirmasdan. */
  autoApply?: boolean;
}) {
  const [preview, setPreview] = useState<ReportDashboardData | null>(
    initialPreview?.dashboard ?? null,
  );
  const [loadedSheets, setSheets] = useState<ReportSheet[]>(initialPreview?.sheets ?? []);
  // Varaqlar ikki manbadan kelishi mumkin: qayta hisoblash javobidan
  // (`loadedSheets`) yoki tashqaridan yuklab berilganidan (`availableSheets`).
  // Ikkinchisi kerak, chunki hisoblashgacha ro'yxat bo'sh bo'lardi va
  // «Element qo'shish» tugmalari o'chiq turardi.
  const sheets = loadedSheets.length ? loadedSheets : (availableSheets ?? []);
  const [busy, setBusy] = useState<"generate" | "recompute" | "ask" | null>(null);
  const [aiPrompt, setAiPrompt] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  // Ta'rif o'zgardi, lekin hali qayta hisoblanmadi — dashboard eski holatni
  // ko'rsatib turibdi. Buni aytmasak, foydalanuvchi o'zgarish ishlamadi deb
  // o'ylaydi.
  const [dirty, setDirty] = useState(false);

  const current: ReportDashboardSpec = {
    kpis: spec?.kpis ?? [],
    highlights: spec?.highlights ?? [],
    charts: spec?.charts ?? [],
    notes: spec?.notes ?? [],
    tables: spec?.tables ?? [],
  };

  function sheetOf(name?: string): ReportSheet | undefined {
    if (!sheets.length) return undefined;
    return sheets.find((s) => s.sheet_name === name) ?? sheets[0];
  }

  /** Tanlangan varaqdagi ustundagi takrorlanmas qiymatlar — «qaysi qator».
   *
   *  `selected` ro'yxatda bo'lmasa ham qo'shiladi: tahrirlash oynasida fayl
   *  hali yuklanmagan bo'ladi va saqlangan qiymat («Chirchiq») ro'yxatga
   *  tushmasdi — select bo'sh ko'rinib, admin qiymat yo'q deb o'ylardi. */
  function valueOptions(sheetName: string | undefined, column: string, selected?: string) {
    const list = sheetOf(sheetName)?.values?.[column] ?? [];
    const all = selected && !list.includes(selected) ? [selected, ...list] : list;
    return all.map((v) => ({ value: v, label: v }));
  }

  /** Ustun tanlovi — turi bilan birga ko'rsatiladi, shunda qaysi ustun
   *  raqamli ekani darhol ko'rinadi.
   *
   *  `numericOnly` ustunlarni YASHIRMAYDI, faqat raqamlilarini yuqoriga
   *  chiqaradi. Katta Excel jadvallarida son ko'pincha matn bo'lib yozilgan
   *  (bo'sh joy, «-», birlik bilan), va qat'iy filtr o'sha ustunlarni
   *  ro'yxatdan butunlay olib tashlab, «ustunim yo'q» degan holatga olib
   *  kelardi. Hisoblash bosqichi raqam bo'lmagan katakni baribir tashlab
   *  yuboradi, shuning uchun tanlovni cheklashning hojati yo'q. */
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
      current.tables.forEach((t) => {
        names.add(t.category_column);
        names.add(t.plan_column);
        names.add(t.fact_column);
      });
      return [...names].map((n) => ({ value: n, label: n }));
    }
    const cols = numericOnly
      ? [
          ...sheet.columns.filter((c) => c.type === "number"),
          ...sheet.columns.filter((c) => c.type !== "number"),
        ]
      : sheet.columns;
    return cols.map((c) => ({
      value: c.name,
      label: `${c.name} · ${c.type === "number" ? "raqam" : c.type === "date" ? "sana" : "matn"}`,
    }));
  }

  /** Diagramma Y o'qi uchun ustunlar: raqamlilari, X o'qidan boshqasi.
   *  Raqamli ustun topilmasa (Excelda sonlar matn bo'lib yozilgan bo'lishi
   *  mumkin) hammasi ko'rsatiladi — aks holda tanlov umuman chiqmasdi va
   *  diagrammaga Y o'qini berib bo'lmasdi. */
  function yOptions(chartSheet: string | undefined, xColumn: string) {
    return columnOptions(chartSheet, true).filter((o) => o.value !== xColumn);
  }

  const sheetOptions = sheets.map((s) => ({
    value: s.sheet_name,
    label: `${s.sheet_name} (${s.row_count} qator)`,
  }));

  async function run(mode: "generate" | "recompute") {
    if (recompute) {
      setBusy("recompute");
      setErr(null);
      setNote(null);
      try {
        const data = await recompute(current);
        setSheets(data.sheets ?? []);
        setPreview(data.dashboard);
        onSpecChange(data.spec);
        setNote(data.ai_error ?? null);
        setDirty(false);
      } catch (e: unknown) {
        setErr(
          (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
            "Dashboardni saqlab bo'lmadi.",
        );
      } finally {
        setBusy(null);
      }
      return;
    }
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
      setDirty(false);
    } catch (e: unknown) {
      setErr(
        (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
          "Dashboardni yaratib bo'lmadi.",
      );
    } finally {
      setBusy(null);
    }
  }

  /** Qo'shimcha ko'rsatma bilan AI'dan yangi blok so'rash.
   *
   *  Mavjud ta'rif backendga NAMUNA sifatida ketadi, shuning uchun qo'lda
   *  sozlangan bloklar joyida qoladi va ustiga so'ralgani qo'shiladi. */
  async function ask() {
    if (!askAi) return;
    const prompt = aiPrompt.trim();
    if (!prompt) return;
    setBusy("ask");
    setErr(null);
    setNote(null);
    try {
      const data = await askAi(current, prompt);
      setSheets(data.sheets ?? []);
      setPreview(data.dashboard);
      onSpecChange(data.spec);
      setNote(data.ai_error ?? null);
      setDirty(false);
      if (!data.ai_error) setAiPrompt("");
    } catch (e: unknown) {
      setErr(
        (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
          "AI so'rovni bajara olmadi.",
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
    setDirty(true);
  }

  /** Ko'rinayotgan dashboarddan blokni DARHOL olib tashlash.
   *
   *  Ilgari o'chirish faqat quyidagi formani yo'q qilardi, dashboardning
   *  o'zi esa qayta hisoblangunicha eski holatda turaverardi — «o'chirdim,
   *  lekin diagramma joyida» degan chalkashlik shundan edi. Hisoblangan har
   *  bir blok o'z `index` ini (ta'rifdagi o'rnini) olib yuradi, shuning uchun
   *  mosini aniq topib bo'ladi. */
  function prunePreview(key: "kpis" | "highlights" | "charts" | "notes", index: number) {
    setPreview((prev) => {
      if (!prev) return prev;
      const list = (prev[key] ?? []) as { index?: number }[];
      const next = list
        .filter((b) => b.index !== index)
        .map((b) =>
          typeof b.index === "number" && b.index > index ? { ...b, index: b.index - 1 } : b,
        );
      return { ...prev, [key]: next } as ReportDashboardData;
    });
  }

  /** Ko'chirishda ko'rinishning tartibi ham darhol o'zgarsin. */
  function reorderPreview(
    key: "kpis" | "highlights" | "charts" | "notes",
    from: number,
    to: number,
  ) {
    setPreview((prev) => {
      if (!prev) return prev;
      const list = [...((prev[key] ?? []) as { index?: number }[])];
      const swapped = list.map((b) =>
        b.index === from ? { ...b, index: to } : b.index === to ? { ...b, index: from } : b,
      );
      swapped.sort((a, b) => (a.index ?? 0) - (b.index ?? 0));
      return { ...prev, [key]: swapped } as ReportDashboardData;
    });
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
    reorderPreview(key as "kpis", index, target);
    void afterStructuralChange({ ...current, [key]: list });
  }

  function removeAt<K extends keyof ReportDashboardSpec>(key: K, index: number) {
    const list = current[key].filter((_, i) => i !== index) as ReportDashboardSpec[K];
    replace(key, list);
    prunePreview(key as "kpis", index);
    void afterStructuralChange({ ...current, [key]: list });
  }

  /** Blok qo'shildi/o'chirildi/ko'chirildi — `autoApply` yoqilgan bo'lsa
   *  o'zgarish darhol saqlanadi va qayta hisoblanadi. Aks holda faqat
   *  «saqlanmagan» bayrog'i qoladi. */
  async function afterStructuralChange(nextSpec: ReportDashboardSpec) {
    if (!autoApply || !recompute) return;
    setBusy("recompute");
    setErr(null);
    try {
      const data = await recompute(nextSpec);
      setSheets(data.sheets ?? []);
      setPreview(data.dashboard);
      onSpecChange(data.spec);
      setDirty(false);
    } catch (e: unknown) {
      setErr(
        (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
          "O'zgarishni saqlab bo'lmadi.",
      );
    } finally {
      setBusy(null);
    }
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

  /** Mini jadval — nom / reja / amalda / foiz.
   *
   *  Reja va fakt uchun IKKI xil raqamli ustun kerak: bittasi bo'lsa foizni
   *  hisoblab bo'lmaydi, shuning uchun tugma ham o'chirilgan turadi. Boshlang'ich
   *  tanlov — varaqning birinchi ikkita raqamli ustuni; qolganini foydalanuvchi
   *  shu yerdan almashtiradi. */
  // Raqamlilari oldinda, lekin matn ustunlari ham qoladi: katta jadvallarda
  // son ko'pincha matn bo'lib yozilgan va qat'iy filtr tugmani o'chirib
  // qo'yardi.
  const numericColumns = firstSheet
    ? [
        ...firstSheet.columns.filter((c) => c.type === "number"),
        ...firstSheet.columns.filter((c) => c.type !== "number" && c !== firstText),
      ]
    : [];

  /** «Reja» / «amalda» ustunini nomidan taxmin qilish — backenddagi
   *  `_PLAN_WORDS`/`_FACT_WORDS` bilan bir xil ro'yxat. Topilmasa birinchi
   *  ikkita ustun olinadi; foydalanuvchi baribir ro'yxatdan almashtiradi. */
  function guessColumn(words: string[], skip?: string) {
    const hit = numericColumns.find(
      (c) => c.name !== skip && words.some((w) => c.name.toLowerCase().includes(w)),
    );
    return hit?.name ?? numericColumns.find((c) => c.name !== skip)?.name ?? "";
  }

  function addTable(direction: "best" | "worst") {
    if (!firstSheet || !firstText || numericColumns.length < 2) return;
    const planCol = guessColumn(["reja", "режа", "prognoz", "прогноз", "plan", "план"]);
    const factCol = guessColumn(
      ["amalda", "амалда", "fakt", "факт", "ijro", "ижро", "bajaril", "бажарил"],
      planCol,
    );
    replace("tables", [
      ...current.tables,
      {
        title:
          direction === "best"
            ? `Eng yaxshi 5 ta — ${firstText.name}`
            : `Eng yomon 5 ta — ${firstText.name}`,
        sheet: firstSheet.sheet_name,
        category_column: firstText.name,
        plan_column: planCol,
        fact_column: factCol,
        aggregate: "sum",
        direction,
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

  /* Yangi element qo'shish paneli — tahrirlagichning ham boshida, ham
     oxirida turadi: uzun ro'yxatdan keyin yuqoriga qaytish shart emas. */
  const addBar = (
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
              {/* Mini jadval ikkita raqamli ustunni talab qiladi (reja va
                  amalda) — bittasi bo'lsa foiz chiqmaydi. */}
              <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs"
                disabled={!hasSheets || !firstText || numericColumns.length < 2}
                onClick={() => addTable("best")}>
                <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
                Mini jadval (yashil)
              </Button>
              <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs"
                disabled={!hasSheets || !firstText || numericColumns.length < 2}
                onClick={() => addTable("worst")}>
                <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
                Mini jadval (qizil)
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
  );

  const showEditor = preview !== null || !isSpecEmpty(spec) || !!recompute;

  return (
    <div className="space-y-3 rounded-md border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium">Dashboard ko&apos;rinishi</span>
        <span className="text-[11px] text-muted-foreground">
          {recompute
            ? "yuklagan faylingiz bo'yicha — tahrirlab saqlashingiz mumkin"
            : "shablon fayl va promt asosida"}
        </span>
        <div className="ml-auto flex gap-2">
          {!recompute && (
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
          )}
          {(recompute || !isSpecEmpty(spec)) && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={(!file && !recompute) || busy !== null}
              onClick={() => run("recompute")}
            >
              <MSIcon name="refresh" className="mr-1 h-4 w-4" />
              {busy === "recompute" ? "Hisoblanmoqda..." : recomputeLabel}
            </Button>
          )}
        </div>
      </div>

      {!file && !recompute && (
        <p className="text-[11px] text-muted-foreground">
          Dashboard shablon Excel ustunlari bo&apos;yicha quriladi — avval shablon
          faylni tanlang. Promtda diagramma yoki varaq nomi aytilsa (masalan
          &laquo;Oylik dinamika varag&apos;idan chiziqli diagramma&raquo;), AI
          o&apos;shanga amal qiladi.
        </p>
      )}
      {err && <p className="text-xs text-destructive">{err}</p>}
      {note && <p className="text-[11px] text-amber-600">{note}</p>}
      {dirty && (
        <div className="flex flex-wrap items-center gap-2 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 dark:border-amber-500/40 dark:bg-amber-500/10">
          <MSIcon name="edit_note" className="h-4 w-4 text-amber-600" />
          <span className="text-[11px] text-amber-700 dark:text-amber-400">
            O&apos;zgarishlar hali qo&apos;llanmadi — dashboard eski holatda.
          </span>
          <Button
            type="button"
            size="sm"
            className="ml-auto h-7 px-2 text-xs"
            disabled={(!file && !recompute) || busy !== null}
            onClick={() => run("recompute")}
          >
            {busy === "recompute" ? "Bajarilmoqda..." : recomputeLabel}
          </Button>
        </div>
      )}
      {sheets.length > 1 && (
        <p className="text-[11px] text-muted-foreground">
          Faylda {sheets.length} ta varaq topildi — har bir element o&apos;z
          varag&apos;idan hisoblanadi.
        </p>
      )}

      {showEditor && (
        <>
          {preview && <ReportDashboard data={preview} />}

          {/* AI'ga qo'shimcha ko'rsatma — «yangi element qo'shdirish» yo'li.
              Qo'lda qo'shish tugmalari bilan yonma-yon turadi: aniq blok kerak
              bo'lsa tugma tezroq, tavsif bilan aytish osonroq bo'lsa — shu. */}
          {askAi && (
            <div className="space-y-1.5 rounded-[12px] border border-dashed border-[#4F6BED]/40 bg-[#4F6BED]/[0.04] p-2.5">
              <div className="flex items-center gap-1.5">
                <MSIcon name="auto_awesome" className="h-3.5 w-3.5 text-[#4F6BED]" />
                <span className="text-[11px] font-semibold text-[#4F6BED]">
                  AI&apos;dan yangi element so&apos;rash
                </span>
              </div>
              <Textarea
                rows={2}
                className="text-xs"
                value={aiPrompt}
                disabled={busy !== null}
                placeholder="Masalan: eng yaxshi va eng yomon 5 ta hudud bo'yicha mini jadval qo'sh — nomi, reja, amalda, foiz"
                onChange={(e) => setAiPrompt(e.target.value)}
              />
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  className="h-7 px-2 text-xs"
                  disabled={!aiPrompt.trim() || busy !== null}
                  onClick={() => void ask()}
                >
                  {busy === "ask" ? "So'ralmoqda..." : "Qo'shish"}
                </Button>
                <span className="text-[10px] text-muted-foreground">
                  Mavjud bloklar saqlanadi — ustiga so&apos;ralgani qo&apos;shiladi.
                  Javob o&apos;n soniyalar olishi mumkin.
                </span>
              </div>
            </div>
          )}

          {addBar}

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
                          <Field label="Qaysi qator">
                            {/* Bo'sh — butun ustun bo'yicha hisoblanadi.
                                To'ldirilsa AYNAN o'sha qator olinadi. */}
                            <Picker
                              value={kpi.row_column ?? ""}
                              onChange={(v) =>
                                patch("kpis", i, {
                                  row_column: v,
                                  row_value: "",
                                  // Aniq qator tanlangan zahoti «birinchi mos
                                  // qator» ma'noliroq bo'ladi.
                                  aggregate: v ? "first" : kpi.aggregate,
                                })
                              }
                              options={[
                                { value: "", label: "— butun ustun —" },
                                ...columnOptions(kpi.sheet),
                              ]}
                            />
                          </Field>
                          {kpi.row_column ? (
                            <Field label="Qator qiymati">
                              <Picker
                                value={kpi.row_value ?? ""}
                                onChange={(v) => patch("kpis", i, { row_value: v })}
                                options={[
                                  { value: "", label: "— tanlang —" },
                                  ...valueOptions(kpi.sheet, kpi.row_column, kpi.row_value),
                                ]}
                              />
                            </Field>
                          ) : null}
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

                      {!manual && (
                        <RowScopeFields
                          value={kpi}
                          rowCount={sheetOf(kpi.sheet)?.row_count}
                          onChange={(v) => patch("kpis", i, v)}
                        />
                      )}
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

                    <Field
                      label={`Y o'qi — o'lchanadigan ustun${
                        chart.type === "pie" ? " (bitta)" : "lar"
                      } · tanlangan: ${chart.y_columns.length}`}
                      className="col-span-2 sm:col-span-4"
                    >
                      <div className="flex flex-wrap gap-1.5">
                        {/* X o'qidagi ustun o'lchov bo'la olmaydi — backend uni
                            baribir tashlab yuboradi, shuning uchun taklif ham
                            qilinmaydi. */}
                        {yOptions(chart.sheet, chart.x_column).map((opt) => {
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
                      {chart.y_columns.length === 0 && (
                        <p className="text-[11px] text-destructive">
                          Kamida bitta ustun tanlang — aks holda diagramma
                          chizilmaydi.
                        </p>
                      )}
                    </Field>

                    <RowScopeFields
                      value={chart}
                      rowCount={sheetOf(chart.sheet)?.row_count}
                      onChange={(v) => patch("charts", i, v)}
                    />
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

                    <RowScopeFields
                      value={h}
                      rowCount={sheetOf(h.sheet)?.row_count}
                      onChange={(v) => patch("highlights", i, v)}
                    />
                  </div>
                </Block>
              ))}
            </div>
          )}

          {/* ── mini jadvallar (nom · reja · amalda · foiz) ── */}
          {current.tables.length > 0 && (
            <div className="space-y-2">
              <Label className="text-xs">Mini jadvallar</Label>
              {current.tables.map((t, i) => (
                <Block
                  key={i}
                  icon="table_chart"
                  kind="Mini jadval"
                  index={i}
                  total={current.tables.length}
                  onMove={(d) => move("tables", i, d)}
                  onRemove={() => removeAt("tables", i)}
                >
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    <Field label="Sarlavha" className="col-span-2">
                      <Input
                        className="h-9 text-xs"
                        value={t.title}
                        onChange={(e) => patch("tables", i, { title: e.target.value })}
                      />
                    </Field>
                    <Field label="Yo'nalish (rang)">
                      <Picker
                        value={t.direction}
                        onChange={(v) => patch("tables", i, { direction: v })}
                        options={[
                          { value: "best" as const, label: "Eng yaxshi (yashil)" },
                          { value: "worst" as const, label: "Eng yomon (qizil)" },
                        ]}
                      />
                    </Field>
                    <Field label="Tartiblash">
                      <Picker
                        value={t.sort_by ?? "percent"}
                        onChange={(v) => patch("tables", i, { sort_by: v })}
                        options={[
                          { value: "percent" as const, label: "Foiz bo'yicha" },
                          { value: "fact" as const, label: "Amalda bo'yicha" },
                          { value: "plan" as const, label: "Reja bo'yicha" },
                          { value: "name" as const, label: "Nomi bo'yicha" },
                          { value: "sheet" as const, label: "Jadvaldagi tartib" },
                        ]}
                      />
                    </Field>
                    <Field label="Nechta qator">
                      <Input
                        className="h-9 text-xs"
                        type="number"
                        min={2}
                        max={20}
                        value={t.limit ?? 5}
                        onChange={(e) =>
                          patch("tables", i, {
                            limit: Math.max(2, Math.min(20, Number(e.target.value) || 5)),
                          })
                        }
                      />
                    </Field>
                    {sheets.length > 1 && (
                      <Field label="Varaq">
                        <Picker
                          value={t.sheet ?? ""}
                          onChange={(v) => patch("tables", i, { sheet: v })}
                          options={sheetOptions}
                        />
                      </Field>
                    )}
                    {/* Har bir ustun uchun ikkita narsa: QAYSI Excel ustunidan
                        olinadi va jadvalda QANDAY nomlanadi. Sarlavha bo'sh
                        qoldirilsa ustunning o'z nomi ishlatiladi. */}
                    <Field label="Nomlar ustuni">
                      <Picker
                        value={t.category_column}
                        onChange={(v) => patch("tables", i, { category_column: v })}
                        options={columnOptions(t.sheet)}
                      />
                    </Field>
                    <Field label="↑ sarlavhasi">
                      <Input
                        className="h-9 text-xs"
                        value={t.category_label ?? ""}
                        placeholder={t.category_column || "Nomi"}
                        onChange={(e) =>
                          patch("tables", i, { category_label: e.target.value })
                        }
                      />
                    </Field>
                    <Field label="Reja (prognoz) ustuni">
                      <Picker
                        value={t.plan_column}
                        onChange={(v) => patch("tables", i, { plan_column: v })}
                        options={columnOptions(t.sheet, true)}
                      />
                    </Field>
                    <Field label="↑ sarlavhasi">
                      <Input
                        className="h-9 text-xs"
                        value={t.plan_label ?? ""}
                        placeholder={t.plan_column || "Reja"}
                        onChange={(e) => patch("tables", i, { plan_label: e.target.value })}
                      />
                    </Field>
                    <Field label="Amalda (fakt) ustuni">
                      <Picker
                        value={t.fact_column}
                        onChange={(v) => patch("tables", i, { fact_column: v })}
                        options={columnOptions(t.sheet, true)}
                      />
                    </Field>
                    <Field label="↑ sarlavhasi">
                      <Input
                        className="h-9 text-xs"
                        value={t.fact_label ?? ""}
                        placeholder={t.fact_column || "Amalda"}
                        onChange={(e) => patch("tables", i, { fact_label: e.target.value })}
                      />
                    </Field>
                    <Field label="Foiz ustuni sarlavhasi">
                      <Input
                        className="h-9 text-xs"
                        value={t.percent_label ?? ""}
                        placeholder="Foiz"
                        onChange={(e) =>
                          patch("tables", i, { percent_label: e.target.value })
                        }
                      />
                    </Field>
                    <Field label="Jamlash">
                      <Picker
                        value={t.aggregate}
                        onChange={(v) => patch("tables", i, { aggregate: v })}
                        options={AGGREGATES}
                      />
                    </Field>
                    <Field label="O'lchov birligi">
                      <Input
                        className="h-9 text-xs"
                        value={t.unit}
                        placeholder="so'm / ta"
                        onChange={(e) => patch("tables", i, { unit: e.target.value })}
                      />
                    </Field>
                    <Field label="Ustunlarni ko'rsatish" className="col-span-2 sm:col-span-4">
                      <div className="flex flex-wrap gap-1.5">
                        {(
                          [
                            ["plan", t.plan_label || t.plan_column || "Reja"],
                            ["fact", t.fact_label || t.fact_column || "Amalda"],
                            ["percent", t.percent_label || "Foiz"],
                          ] as const
                        ).map(([key, label]) => {
                          const on = !(t.hidden_columns ?? []).includes(key);
                          return (
                            <button
                              key={key}
                              type="button"
                              onClick={() =>
                                patch("tables", i, {
                                  hidden_columns: on
                                    ? [...(t.hidden_columns ?? []), key]
                                    : (t.hidden_columns ?? []).filter((h) => h !== key),
                                })
                              }
                              className={cn(
                                "rounded-full border px-2.5 py-1 text-[11px] transition-colors",
                                on
                                  ? "border-transparent bg-[#4F6BED] text-white"
                                  : "border-input bg-background text-muted-foreground line-through hover:bg-muted",
                              )}
                            >
                              {label}
                            </button>
                          );
                        })}
                      </div>
                      <p className="text-[10px] text-muted-foreground">
                        Bosib o&apos;chiring/yoqing. Foiz yashirilsa ham
                        tartiblash o&apos;shanga tayanadi.
                      </p>
                    </Field>

                    {/* Qo'shimcha ustunlar — reja/amalda/foizdan tashqari. */}
                    <Field label="Qo'shimcha ustunlar" className="col-span-2 sm:col-span-4">
                      <div className="space-y-1.5">
                        {(t.extra_columns ?? []).map((c, ci) => (
                          <div key={ci} className="flex flex-wrap items-center gap-1.5">
                            <div className="min-w-[140px] flex-1">
                              <Picker
                                value={c.column}
                                onChange={(v) =>
                                  patch("tables", i, {
                                    extra_columns: (t.extra_columns ?? []).map((x, xi) =>
                                      xi === ci ? { ...x, column: v } : x,
                                    ),
                                  })
                                }
                                options={columnOptions(t.sheet, true)}
                              />
                            </div>
                            <Input
                              className="h-9 min-w-[120px] flex-1 text-xs"
                              value={c.label ?? ""}
                              placeholder={c.column || "sarlavha"}
                              onChange={(e) =>
                                patch("tables", i, {
                                  extra_columns: (t.extra_columns ?? []).map((x, xi) =>
                                    xi === ci ? { ...x, label: e.target.value } : x,
                                  ),
                                })
                              }
                            />
                            <Button
                              type="button"
                              size="icon"
                              variant="ghost"
                              className="h-8 w-8 shrink-0 text-destructive"
                              aria-label="Ustunni olib tashlash"
                              onClick={() =>
                                patch("tables", i, {
                                  extra_columns: (t.extra_columns ?? []).filter(
                                    (_, xi) => xi !== ci,
                                  ),
                                })
                              }
                            >
                              <MSIcon name="close" className="h-3.5 w-3.5" />
                            </Button>
                          </div>
                        ))}
                        <Button
                          type="button"
                          size="sm"
                          variant="secondary"
                          className="h-7 px-2 text-xs"
                          disabled={(t.extra_columns ?? []).length >= 4}
                          onClick={() => {
                            const free = columnOptions(t.sheet, true)
                              .map((o) => o.value)
                              .filter(
                                (v) =>
                                  v !== t.plan_column &&
                                  v !== t.fact_column &&
                                  !(t.extra_columns ?? []).some((x) => x.column === v),
                              );
                            if (!free.length) return;
                            patch("tables", i, {
                              extra_columns: [
                                ...(t.extra_columns ?? []),
                                { column: free[0], label: "" },
                              ],
                            });
                          }}
                        >
                          <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
                          Ustun qo&apos;shish
                        </Button>
                      </div>
                    </Field>

                    {/* Qatorlar: jadvaldan chiqarib tashlash va qo'lda qo'shish. */}
                    <Field label="Qatorlar" className="col-span-2 sm:col-span-4">
                      <div className="space-y-1.5">
                        {(t.exclude_rows ?? []).length > 0 && (
                          <div className="flex flex-wrap gap-1.5">
                            {(t.exclude_rows ?? []).map((name, ri) => (
                              <button
                                key={`${name}-${ri}`}
                                type="button"
                                title="Qaytarish"
                                onClick={() =>
                                  patch("tables", i, {
                                    exclude_rows: (t.exclude_rows ?? []).filter(
                                      (_, xi) => xi !== ri,
                                    ),
                                  })
                                }
                                className="rounded-full border border-input bg-background px-2.5 py-1 text-[11px] text-muted-foreground line-through hover:bg-muted"
                              >
                                {name} ×
                              </button>
                            ))}
                          </div>
                        )}
                        <Picker
                          value=""
                          onChange={(v) => {
                            if (!v) return;
                            patch("tables", i, {
                              exclude_rows: [...(t.exclude_rows ?? []), v],
                            });
                          }}
                          options={[
                            { value: "", label: "— qatorni chiqarib tashlash —" },
                            ...valueOptions(t.sheet, t.category_column).filter(
                              (o) => !(t.exclude_rows ?? []).includes(o.value),
                            ),
                          ]}
                        />

                        {(t.extra_rows ?? []).map((r, ri) => (
                          <div key={ri} className="flex flex-wrap items-center gap-1.5">
                            <Input
                              className="h-9 min-w-[120px] flex-1 text-xs"
                              value={r.name}
                              placeholder="Qator nomi"
                              onChange={(e) =>
                                patch("tables", i, {
                                  extra_rows: (t.extra_rows ?? []).map((x, xi) =>
                                    xi === ri ? { ...x, name: e.target.value } : x,
                                  ),
                                })
                              }
                            />
                            <Input
                              className="h-9 w-24 text-xs"
                              type="number"
                              value={r.plan}
                              placeholder="reja"
                              onChange={(e) =>
                                patch("tables", i, {
                                  extra_rows: (t.extra_rows ?? []).map((x, xi) =>
                                    xi === ri ? { ...x, plan: Number(e.target.value) } : x,
                                  ),
                                })
                              }
                            />
                            <Input
                              className="h-9 w-24 text-xs"
                              type="number"
                              value={r.fact}
                              placeholder="amalda"
                              onChange={(e) =>
                                patch("tables", i, {
                                  extra_rows: (t.extra_rows ?? []).map((x, xi) =>
                                    xi === ri ? { ...x, fact: Number(e.target.value) } : x,
                                  ),
                                })
                              }
                            />
                            <Button
                              type="button"
                              size="icon"
                              variant="ghost"
                              className="h-8 w-8 shrink-0 text-destructive"
                              aria-label="Qatorni o'chirish"
                              onClick={() =>
                                patch("tables", i, {
                                  extra_rows: (t.extra_rows ?? []).filter(
                                    (_, xi) => xi !== ri,
                                  ),
                                })
                              }
                            >
                              <MSIcon name="close" className="h-3.5 w-3.5" />
                            </Button>
                          </div>
                        ))}
                        <Button
                          type="button"
                          size="sm"
                          variant="secondary"
                          className="h-7 px-2 text-xs"
                          onClick={() =>
                            patch("tables", i, {
                              extra_rows: [
                                ...(t.extra_rows ?? []),
                                { name: "", plan: 0, fact: 0 },
                              ],
                            })
                          }
                        >
                          <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
                          Qator qo&apos;shish (qo&apos;lda)
                        </Button>
                        <p className="text-[10px] text-muted-foreground">
                          Qo&apos;lda qo&apos;shilgan qator jadvaldagilar bilan
                          birga foiz bo&apos;yicha tartiblanadi va
                          &laquo;qo&apos;lda&raquo; deb belgilanadi.
                        </p>
                      </div>
                    </Field>

                    <Field label="Foiz" className="col-span-2 sm:col-span-4">
                      <p className="text-[11px] text-muted-foreground">
                        Foiz <b>amalda ÷ reja × 100</b> bilan hisoblanadi va
                        jadval AYNAN shu foiz bo&apos;yicha tartiblanadi. Rejasi
                        nol bo&apos;lgan qatorlar jadvalga tushmaydi.
                      </p>
                    </Field>

                    <RowScopeFields
                      value={t}
                      rowCount={sheetOf(t.sheet)?.row_count}
                      onChange={(v) => patch("tables", i, v)}
                    />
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

          {addBar}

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
