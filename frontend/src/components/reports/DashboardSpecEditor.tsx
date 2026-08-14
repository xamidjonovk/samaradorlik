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
  ReportBannerColumnKey,
  ReportBannerColumnSpec,
  ReportBannerSpec,
  ReportTableDrilldownSpec,
  ReportTableSpec,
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
import ReportDashboard, {
  type ReportBlockKind,
} from "@/components/reports/ReportDashboard";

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

const BANNER_COLUMN_OPTIONS: { value: ReportBannerColumnKey; label: string }[] = [
  { value: "percent", label: "Foizda" },
  { value: "plan", label: "Reja" },
  { value: "fact", label: "Amalda" },
  { value: "difference", label: "Farq" },
];

const DEFAULT_BANNER_COLUMNS: ReportBannerColumnSpec[] = BANNER_COLUMN_OPTIONS.map(
  ({ value, label }) => ({ key: value, label }),
);
const TABLE_DIFFERENCE_COLUMN = "__difference__";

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
  banners: [],
  kpis: [],
  highlights: [],
  charts: [],
  notes: [],
  tables: [],
};

export function isSpecEmpty(spec: ReportDashboardSpec | null | undefined): boolean {
  if (!spec) return true;
  return (
    (spec.banners?.length ?? 0) === 0 &&
    (spec.kpis?.length ?? 0) === 0 &&
    (spec.highlights?.length ?? 0) === 0 &&
    (spec.charts?.length ?? 0) === 0 &&
    (spec.tables?.length ?? 0) === 0 &&
    (spec.notes?.length ?? 0) === 0
  );
}

/** FastAPI 422 javobidagi `detail` massivini React render qila oladigan matnga
 * aylantiradi. Aks holda obyektlar massivi JSX'ga tushib React #31 beradi. */
export function apiErrorMessage(error: unknown, fallback: string): string {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data
    ?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const messages = detail.flatMap((item) => {
      if (typeof item === "string" && item.trim()) return [item];
      if (!item || typeof item !== "object") return [];
      const msg = (item as { msg?: unknown }).msg;
      return typeof msg === "string" && msg.trim() ? [msg] : [];
    });
    if (messages.length) return messages.join(" ");
  }
  return fallback;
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

/** Raqam ko'rinishidagi aniqlik: bo'sh — eski avtomatik format, 0..6 — aniq. */
function DecimalPlacesField({
  value,
  onChange,
}: {
  value?: number | null;
  onChange: (value: number | null) => void;
}) {
  return (
    <Field label="Kasr xonalari">
      <Input
        className="h-9 text-xs"
        type="number"
        min={0}
        max={6}
        step={1}
        value={value ?? ""}
        placeholder="Avtomatik"
        onChange={(e) => {
          if (e.target.value === "") {
            onChange(null);
            return;
          }
          onChange(Math.max(0, Math.min(6, Math.trunc(Number(e.target.value) || 0))));
        }}
      />
    </Field>
  );
}

function ValueFormatField({
  value,
  onChange,
}: {
  value?: "auto" | "raw";
  onChange: (value: "auto" | "raw") => void;
}) {
  return (
    <Field label="Ko'rsatish usuli">
      <Picker
        value={value ?? "auto"}
        onChange={(next) => onChange(next === "raw" ? "raw" : "auto")}
        options={[
          { value: "auto", label: "Aqlli formatlash" },
          { value: "raw", label: "Aniq qiymat (formatsiz)" },
        ]}
      />
    </Field>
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
  askBlockAi,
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
  /** AYNAN bitta elementni promt bo'yicha qayta yozish. Berilsa, har bir
   *  blokning formasida o'ziga tegishli promt maydoni chiqadi. Qolgan
   *  bloklarga tegilmaydi — server almashtirishni o'sha indeksda bajaradi. */
  askBlockAi?: (
    spec: ReportDashboardSpec,
    kind: ReportBlockKind,
    index: number,
    prompt: string,
  ) => Promise<SpecPreview>;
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
  // Ochiq forma — bir vaqtda bittasi. Ikkitasi ochiq tursa sahifa yana
  // uzayib ketardi va «qaysi blokni tahrirlayapman» degan savol qaytardi.
  const [openBlock, setOpenBlock] = useState<{
    kind: ReportBlockKind;
    index: number;
  } | null>(null);
  // Sudrab tartiblash: ushlab turilgan blok. Faqat BIR XIL turdagi bloklar
  // o'rin almashadi — ko'rsatkich kartochkasini diagrammalar orasiga
  // qo'yib bo'lmaydi, chunki ular ta'rifda alohida ro'yxatlarda yotadi.
  const [dragging, setDragging] = useState<{
    kind: ReportBlockKind;
    index: number;
  } | null>(null);
  // Har bir blokning O'Z promti — kalit `kind:index`. Bitta umumiy maydon
  // bo'lsa, blokdan blokka o'tganda matn ergashib yurardi.
  const [blockPrompt, setBlockPrompt] = useState<Record<string, string>>({});
  const [blockBusy, setBlockBusy] = useState<string | null>(null);

  const current: ReportDashboardSpec = {
    banners: spec?.banners ?? [],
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
      current.banners.forEach((banner) => {
        names.add(banner.total_row_column);
        names.add(banner.plan_column);
        names.add(banner.fact_column);
        names.add(banner.percent_column);
        names.add(banner.region_column);
        names.add(banner.region_plan_column);
        names.add(banner.region_fact_column);
        names.add(banner.region_percent_column);
        banner.sectors.forEach((sector) => {
          names.add(sector.plan_column);
          names.add(sector.fact_column);
          names.add(sector.percent_column);
        });
      });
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
        (t.columns ?? []).forEach((c) => c.column && names.add(c.column));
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
        setErr(apiErrorMessage(e, "Dashboardni saqlab bo'lmadi."));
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
      setErr(apiErrorMessage(e, "Dashboardni yaratib bo'lmadi."));
    } finally {
      setBusy(null);
    }
  }

  /** Bitta blokni promt bo'yicha qayta yozdirish.
   *
   *  Natija butun ta'rif bo'lib qaytadi (server hisoblab beradi), lekin
   *  o'zgargani FAQAT so'ralgan blok bo'ladi: almashtirish serverda aynan
   *  o'sha indeksda bajariladi. */
  async function askBlock(kind: ReportBlockKind, index: number) {
    if (!askBlockAi) return;
    const key = `${kind}:${index}`;
    const prompt = (blockPrompt[key] ?? "").trim();
    if (!prompt) return;
    setBlockBusy(key);
    setErr(null);
    setNote(null);
    try {
      const data = await askBlockAi(current, kind, index, prompt);
      setSheets(data.sheets ?? []);
      setPreview(data.dashboard);
      onSpecChange(data.spec);
      setDirty(false);
      setNote(data.ai_error ?? null);
      if (!data.ai_error) setBlockPrompt((prev) => ({ ...prev, [key]: "" }));
    } catch (e: unknown) {
      setErr(apiErrorMessage(e, "AI bu elementni qayta yoza olmadi."));
    } finally {
      setBlockBusy(null);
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
      setErr(apiErrorMessage(e, "AI so'rovni bajara olmadi."));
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
  function prunePreview(key: ReportBlockKind, index: number) {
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
    key: ReportBlockKind,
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

  /** Blokni `from` o'rnidan `to` o'rniga surish — sudrab tartiblash uchun.
   *  `move` qo'shni bilan o'rin almashtiradi, bu esa uzoqroqqa tashlashni
   *  ham to'g'ri bajaradi (oradagi bloklar siljiydi, sakramaydi). */
  function reorder<K extends keyof ReportDashboardSpec>(key: K, from: number, to: number) {
    if (from === to) return;
    // Ro'yxat turi K bo'yicha aniqlanadi; splice uchun bir jinsli massiv
    // kerak, shuning uchun elementlar `unknown[]` sifatida ko'chiriladi.
    const list = [...(current[key] as unknown[])];
    const [moved] = list.splice(from, 1);
    list.splice(to, 0, moved);
    replace(key, list as ReportDashboardSpec[K]);
    setOpenBlock((prev) =>
      prev && prev.kind === key && prev.index === from ? { ...prev, index: to } : null,
    );
    void afterStructuralChange({ ...current, [key]: list });
  }

  function move<K extends keyof ReportDashboardSpec>(key: K, index: number, dir: -1 | 1) {
    const list = [...current[key]] as ReportDashboardSpec[K];
    const target = index + dir;
    if (target < 0 || target >= list.length) return;
    [list[index], list[target]] = [list[target], list[index]];
    replace(key, list);
    reorderPreview(key as ReportBlockKind, index, target);
    void afterStructuralChange({ ...current, [key]: list });
  }

  function removeAt<K extends keyof ReportDashboardSpec>(key: K, index: number) {
    const list = current[key].filter((_, i) => i !== index) as ReportDashboardSpec[K];
    replace(key, list);
    prunePreview(key as ReportBlockKind, index);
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
      setErr(apiErrorMessage(e, "O'zgarishni saqlab bo'lmadi."));
    } finally {
      setBusy(null);
    }
  }

  // ── yangi element qo'shish ────────────────────────────────────────────────

  const firstSheet = sheets[0];
  const firstNumeric = firstSheet?.columns.find((c) => c.type === "number");
  const firstText = firstSheet?.columns.find((c) => c.type !== "number");
  const hasSheets = sheets.length > 0;

  function addBanner() {
    if (!firstSheet || firstSheet.columns.length < 2) return;
    const columns = firstSheet.columns;
    const find = (needles: string[]) =>
      columns.find((column) => {
        const name = column.name.toLocaleLowerCase();
        return needles.every((needle) => name.includes(needle));
      })?.name;
    const numeric = columns.filter((column) => column.type === "number").map((column) => column.name);
    const plan = find(["жами", "режа"]) ?? numeric[0] ?? columns[0].name;
    const fact = find(["жами", "амалда"]) ?? numeric[1] ?? plan;
    const percent = find(["жами", "фоиз"]) ?? numeric[2] ?? fact;
    const totalRowColumn = columns[0].name;
    const banner: ReportBannerSpec = {
      title: `Davr ko'rsatkichi: ${firstSheet.sheet_name}`,
      sheet: firstSheet.sheet_name,
      sheets: [firstSheet.sheet_name],
      total_row_column: totalRowColumn,
      total_row_value: "JAMI",
      plan_column: plan,
      fact_column: fact,
      percent_column: percent,
      columns: [
        { key: "plan", label: "Reja", source: "excel", sheet: firstSheet.sheet_name, row_column: totalRowColumn, row_value: "JAMI", column: plan, calculation: "source", unit: "ta", decimal_places: null, value_format: "auto" },
        ...(fact !== plan ? [{ key: "fact", label: "Amalda", source: "excel" as const, sheet: firstSheet.sheet_name, row_column: totalRowColumn, row_value: "JAMI", column: fact, calculation: "source" as const, unit: "ta", decimal_places: null, value_format: "auto" as const }] : []),
        ...(percent !== fact && percent !== plan ? [{ key: "percent", label: "Foizda", source: "excel" as const, sheet: firstSheet.sheet_name, row_column: totalRowColumn, row_value: "JAMI", column: percent, calculation: "source" as const, unit: "%", decimal_places: 1, value_format: "auto" as const }] : []),
      ],
      row_count: 1,
      value_font_size: 26,
      value_font_weight: "black",
      label_position: "bottom",
      label_font_size: 10,
      sectors_title: "Sohalar kesimida",
      sectors: [],
      mini_table: null,
      region_column: "",
      region_plan_column: "",
      region_fact_column: "",
      region_percent_column: "",
      region_limit: 10,
      unit: "ta",
    };
    replace("banners", [...current.banners, banner]);
  }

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
        decimal_places: null,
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
        decimal_places: null,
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
        decimal_places: null,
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
        decimal_places: null,
      },
    ]);
  }

  // Raqamlilari oldinda, lekin matn ustunlari ham qoladi: katta jadvallarda
  // son ko'pincha matn bo'lib yozilgan va qat'iy filtr tugmani o'chirib
  // qo'yardi.
  const numericColumns = firstSheet
    ? [
        ...firstSheet.columns.filter((c) => c.type === "number"),
        ...firstSheet.columns.filter((c) => c.type !== "number" && c !== firstText),
      ]
    : [];

  /** Mini jadval — oddiy jadval: nomlar ustuni + varaqning birinchi
   *  ko'rsatkich ustunlari. Qaysi ustunlar kerakligini foydalanuvchi
   *  formadan almashtiradi, shuning uchun bu yerda hech narsa taxmin
   *  qilinmaydi — fayl tartibi qanday bo'lsa shunday olinadi. */
  function addTable(direction: "best" | "worst") {
    if (!firstSheet || !firstText || !numericColumns.length) return;
    const valueCols = numericColumns.slice(0, 3).map((c) => c.name);
    replace("tables", [
      ...current.tables,
      {
        title:
          direction === "best"
            ? `Eng yuqori 5 ta — ${firstText.name}`
            : `Eng past 5 ta — ${firstText.name}`,
        sheet: firstSheet.sheet_name,
        columns: [
          { column: firstText.name, label: "", unit: "", decimal_places: null },
          ...valueCols.map((c) => ({
            column: c,
            label: "",
            unit: "",
            decimal_places: null,
          })),
        ],
        sort_by: valueCols[0] ?? "",
        aggregate: "sum",
        direction,
        limit: 5,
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
                disabled={!hasSheets} onClick={addBanner}>
                <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
                Davr banneri
              </Button>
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
                disabled={!hasSheets || !firstText || !numericColumns.length}
                onClick={() => addTable("best")}>
                <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
                Mini jadval (yashil)
              </Button>
              <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs"
                disabled={!hasSheets || !firstText || !numericColumns.length}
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

  /** Davr banneri: jami qatori, soha ustunlari va hududlar reytingi. */
  function bannerForm(i: number) {
    const banner = current.banners[i];
    if (!banner) return null;
    const numeric = columnOptions(banner.sheet, true);
    const all = columnOptions(banner.sheet);
    const bannerColumns = banner.columns?.length ? banner.columns : DEFAULT_BANNER_COLUMNS;
    const selectedSheets = banner.sheets?.length
      ? banner.sheets
      : [banner.sheet].filter((name): name is string => Boolean(name));
    const visibleKeys = new Set(bannerColumns.map((column) => column.key));
    const legacySource = (column: ReportBannerColumnSpec) => ({
      percent: banner.percent_column,
      plan: banner.plan_column,
      fact: banner.fact_column,
    }[column.key] ?? "");
    const sourceOf = (column: ReportBannerColumnSpec) =>
      column.calculation === "difference" || column.key === "difference"
        ? TABLE_DIFFERENCE_COLUMN
        : column.column || legacySource(column);
    const hasDifference = bannerColumns.some(
      (column) => column.calculation === "difference" || column.key === "difference",
    );
    const needsPlan = visibleKeys.has("plan") || hasDifference;
    const needsFact = visibleKeys.has("fact") || hasDifference;
    const needsPercent = visibleKeys.has("percent");
    const sectorColumnKeys = banner.sector_columns ?? bannerColumns.map((column) => column.key);
    const setBannerColumns = (columns: ReportBannerColumnSpec[]) =>
      patch("banners", i, { columns });
    const addBannerColumn = () => {
      if (bannerColumns.length >= 10) return;
      const usedSources = new Set(bannerColumns.map(sourceOf));
      const source = numeric.find((option) => !usedSources.has(option.value))?.value ?? numeric[0]?.value ?? "";
      setBannerColumns([...bannerColumns, {
        key: `value_${Date.now()}_${bannerColumns.length + 1}`,
        label: numeric.find((option) => option.value === source)?.label ?? `Ustun ${bannerColumns.length + 1}`,
        source: "excel",
        sheet: banner.sheet,
        row_column: banner.total_row_column,
        row_value: banner.total_row_value,
        column: source,
        calculation: "source",
        unit: "",
        decimal_places: null,
        value_format: "auto",
      }]);
    };
    const columnField = (
      label: string,
      value: string,
      onChange: (value: string) => void,
      numericOnly = true,
    ) => (
      <Field label={label}>
        <Picker value={value} onChange={onChange} options={numericOnly ? numeric : all} />
      </Field>
    );
    const addSector = () => {
      const values = numeric.map((option) => option.value);
      patch("banners", i, {
        sectors: [
          ...banner.sectors,
          {
            label: "Yangi soha",
            sheet: banner.sheet,
            row_column: banner.total_row_column,
            row_value: banner.total_row_value,
            plan_column: values[0] ?? "",
            fact_column: values[1] ?? values[0] ?? "",
            percent_column: values[2] ?? values[1] ?? values[0] ?? "",
          },
        ],
      });
    };
    const defaultMiniTable = (): ReportTableSpec => {
      const sourceSheet = sheetOf(banner.sheet) ?? firstSheet;
      const textColumn = sourceSheet?.columns.find((column) => column.type !== "number")?.name ?? "";
      const numericColumns = sourceSheet?.columns.filter((column) => column.type === "number").map((column) => column.name) ?? [];
      const findNumeric = (pattern: RegExp) => numericColumns.find((column) => pattern.test(column));
      const plan = findNumeric(/reja|режа|plan|prognoz/i) ?? numericColumns[0] ?? "";
      const fact = findNumeric(/amalda|амалда|fakt|fact|факт/i) ?? numericColumns.find((column) => column !== plan) ?? plan;
      const percent = findNumeric(/foiz|фоиз|percent|%/i);
      const valueColumns: ReportTableSpec["columns"] = [
        ...new Set([plan, fact, percent].filter((column): column is string => Boolean(column))),
      ].map((column) => ({ column, label: "", unit: "", decimal_places: null }));
      if (plan && fact && plan !== fact) {
        valueColumns.push({
          column: TABLE_DIFFERENCE_COLUMN, calculation: "difference",
          plan_column: plan, fact_column: fact, label: "Farq", unit: "",
          decimal_places: null,
        });
      }
      return {
        title: "Mini jadval", sheet: sourceSheet?.sheet_name ?? banner.sheet,
        columns: [
          { column: textColumn, label: "", unit: "", decimal_places: null },
          ...valueColumns,
        ], sort_by: valueColumns.at(-1)?.column ?? fact, filters: [], aggregate: "sum", direction: "worst",
        limit: 10, exclude_rows: [], row_labels: {}, extra_rows: [], skip_totals: true,
      };
    };
    const availableLegacyRank = {
      percent: Boolean(banner.region_percent_column),
      plan: Boolean(banner.region_plan_column),
      fact: Boolean(banner.region_fact_column),
      difference: Boolean(banner.region_plan_column && banner.region_fact_column),
    };
    const inferredLegacyRank = (
      banner.rank_by && availableLegacyRank[banner.rank_by] ? banner.rank_by
      : visibleKeys.has("percent") && availableLegacyRank.percent ? "percent"
      : visibleKeys.has("fact") && availableLegacyRank.fact ? "fact"
      : visibleKeys.has("plan") && availableLegacyRank.plan ? "plan"
      : visibleKeys.has("difference") && availableLegacyRank.difference ? "difference"
      : availableLegacyRank.percent ? "percent"
      : availableLegacyRank.fact ? "fact"
      : availableLegacyRank.plan ? "plan"
      : "difference"
    );
    const legacyMiniTable = (): ReportTableSpec => {
      const sources: Record<ReportBannerColumnKey, string> = {
        percent: banner.region_percent_column,
        plan: banner.region_plan_column,
        fact: banner.region_fact_column,
        difference: TABLE_DIFFERENCE_COLUMN,
      };
      const labels: Record<ReportBannerColumnKey, string> = {
        percent: "Foizda", plan: "Reja", fact: "Amalda", difference: "Farq",
      };
      const valueColumns: ReportTableSpec["columns"] = [];
      for (const bannerColumn of bannerColumns) {
        if (bannerColumn.key === "difference") {
          if (!availableLegacyRank.difference) continue;
          valueColumns.push({
            column: TABLE_DIFFERENCE_COLUMN, calculation: "difference",
            plan_column: banner.region_plan_column, fact_column: banner.region_fact_column,
            label: bannerColumn.label || labels.difference, unit: banner.unit ?? "",
            decimal_places: null,
          });
          continue;
        }
        const source = sources[bannerColumn.key as ReportBannerColumnKey];
        if (!source) continue;
        valueColumns.push({
          column: source, label: bannerColumn.label || labels[bannerColumn.key as ReportBannerColumnKey],
          unit: bannerColumn.key === "percent" ? "%" : banner.unit ?? "",
          decimal_places: null,
        });
      }
      // Saralash mezoni ko'rinadigan ustunlar ichida bo'lmasa ham eski
      // natijani saqlash uchun uning manba ustunini jadvalga qo'shamiz.
      const rankColumn = sources[inferredLegacyRank];
      if (inferredLegacyRank === "difference" && !valueColumns.some((column) => column.calculation === "difference")) {
        valueColumns.push({
          column: TABLE_DIFFERENCE_COLUMN, calculation: "difference",
          plan_column: banner.region_plan_column, fact_column: banner.region_fact_column,
          label: labels.difference, unit: banner.unit ?? "", decimal_places: null,
        });
      } else if (rankColumn && !valueColumns.some((column) => column.column === rankColumn)) {
        valueColumns.push({
          column: rankColumn, label: labels[inferredLegacyRank],
          unit: inferredLegacyRank === "percent" ? "%" : banner.unit ?? "",
          decimal_places: null,
        });
      }
      const rankLabel = labels[inferredLegacyRank];
      return {
        title: `${rankLabel} eng past hududlar`, sheet: banner.sheet,
        columns: [
          { column: banner.region_column, label: "Hududlar nomi", unit: "", decimal_places: null },
          ...valueColumns,
        ],
        sort_by: rankColumn, filters: [], aggregate: "sum", direction: "worst",
        limit: banner.region_limit ?? 10, exclude_rows: [], row_labels: {},
        extra_rows: [], skip_totals: true,
      };
    };

    return (
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Field label="Banner sarlavhasi" className="col-span-2 sm:col-span-3">
          <Input className="h-9 text-xs" value={banner.title} onChange={(e) => patch("banners", i, { title: e.target.value })} />
        </Field>
        <Field label="Ko'rsatkich qatorlari">
          <Picker value={String(banner.row_count ?? 1)} onChange={(value) => patch("banners", i, { row_count: Number(value) })} options={[
            { value: "1", label: "1 qator (default)" },
            { value: "2", label: "2 qator" },
            { value: "3", label: "3 qator" },
            { value: "4", label: "4 qator" },
          ]} />
        </Field>
        <Field label="Asosiy varaq">
          <Picker value={banner.sheet ?? ""} onChange={(value) => patch("banners", i, {
            sheet: value,
            sheets: [...new Set([value, ...selectedSheets])],
          })} options={sheetOptions} />
        </Field>

        <Field label="Birlashtiriladigan varaqlar" className="col-span-2 sm:col-span-4">
          <div className="flex flex-wrap gap-2 rounded-[10px] border border-dashed p-2">
            {sheets.map((sourceSheet) => {
              const checked = selectedSheets.includes(sourceSheet.sheet_name);
              return <label key={sourceSheet.sheet_name} className="flex items-center gap-1.5 rounded-md border bg-background px-2 py-1.5 text-xs">
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={(event) => {
                    const next = event.target.checked
                      ? [...new Set([...selectedSheets, sourceSheet.sheet_name])]
                      : selectedSheets.filter((name) => name !== sourceSheet.sheet_name);
                    if (!next.length) return;
                    const primary = next.includes(banner.sheet ?? "") ? banner.sheet : next[0];
                    patch("banners", i, {
                      sheet: primary,
                      sheets: next,
                      columns: bannerColumns.map((item) => item.sheet && !next.includes(item.sheet)
                        ? { ...item, sheet: primary, row_column: "", row_value: "", column: "", plan_column: "", fact_column: "" }
                        : item),
                    });
                  }}
                />
                {sourceSheet.sheet_name}
              </label>;
            })}
          </div>
          <p className="mt-1 text-[10px] text-muted-foreground">Bir banner ichidagi har bir ko‘rsatkich uchun shu varaqlardan alohida manba tanlanadi.</p>
        </Field>

        {columnField("JAMI qatori ustuni", banner.total_row_column, (value) => patch("banners", i, { total_row_column: value }), false)}
        <Field label="JAMI qatori qiymati">
          <Input className="h-9 text-xs" value={banner.total_row_value} placeholder="Тошкент вилояти" onChange={(e) => patch("banners", i, { total_row_value: e.target.value })} />
        </Field>
        <Field label="Ko‘rinadigan ustunlar" className="col-span-2 sm:col-span-4">
          <div className="space-y-2 rounded-[12px] border border-dashed p-2">
            {bannerColumns.map((column, columnIndex) => {
              const columnSheet = column.sheet || banner.sheet;
              const columnNumeric = columnOptions(columnSheet, true);
              const bannerValueOptions = [
                ...columnNumeric,
                { value: TABLE_DIFFERENCE_COLUMN, label: "Hisoblangan: Farq (amalda − reja)" },
              ];
              const manual = column.source === "manual";
              return (
                <div key={column.key} className="flex flex-wrap gap-1.5 rounded-[10px] border bg-background/50 p-1.5">
                  <div className="min-w-[125px] flex-[0_1_150px]">
                    <Picker value={manual ? "manual" : "excel"} options={[
                      { value: "excel" as const, label: "Excel ustuni" },
                      { value: "manual" as const, label: "Qo‘lda kiritish" },
                    ]} onChange={(source) => setBannerColumns(bannerColumns.map((item, index) => index === columnIndex ? {
                      ...item,
                      source,
                      manual_value: source === "manual" ? (item.manual_value ?? 0) : null,
                    } : item))} />
                  </div>
                  {!manual && selectedSheets.length > 1 && <div className="min-w-[135px] flex-[1_1_170px]">
                    <Picker value={columnSheet ?? ""} options={sheetOptions.filter((option) => selectedSheets.includes(option.value))} onChange={(sheet) => setBannerColumns(bannerColumns.map((item, index) => index === columnIndex ? {
                      ...item, sheet, row_column: "", row_value: "", column: "", plan_column: "", fact_column: "",
                    } : item))} />
                  </div>}
                  <div className="min-w-[150px] flex-[1_1_210px]">
                    {manual ? <Input
                      className="h-9 text-xs"
                      type="number"
                      step="any"
                      value={column.manual_value ?? 0}
                      aria-label="Banner qo‘lda qiymati"
                      onChange={(event) => setBannerColumns(bannerColumns.map((item, index) => index === columnIndex ? { ...item, manual_value: Number(event.target.value) } : item))}
                    /> : <Picker
                      value={sourceOf(column)}
                      options={bannerValueOptions}
                      onChange={(source) => {
                        const sourceLabel = columnNumeric.find((option) => option.value === source)?.label ?? source;
                        setBannerColumns(bannerColumns.map((item, index) => index === columnIndex ? {
                          ...item,
                          source: "excel",
                          sheet: columnSheet,
                          column: source === TABLE_DIFFERENCE_COLUMN ? "" : source,
                          calculation: source === TABLE_DIFFERENCE_COLUMN ? "difference" : "source",
                          plan_column: source === TABLE_DIFFERENCE_COLUMN ? (item.plan_column || banner.plan_column) : "",
                          fact_column: source === TABLE_DIFFERENCE_COLUMN ? (item.fact_column || banner.fact_column) : "",
                          label: item.label || (source === TABLE_DIFFERENCE_COLUMN ? "Farq" : sourceLabel),
                        } : item));
                      }}
                    />}
                  </div>
                  {!manual && <div className="min-w-[130px] flex-[1_1_170px]"><Picker value={column.row_column || banner.total_row_column} onChange={(row_column) => setBannerColumns(bannerColumns.map((item, index) => index === columnIndex ? { ...item, row_column } : item))} options={columnOptions(columnSheet)} /></div>}
                  {!manual && <Input className="h-9 min-w-[130px] flex-[1_1_170px] text-xs" value={column.row_value || banner.total_row_value} placeholder="JAMI qatori" aria-label="Banner ustuni qator qiymati" onChange={(event) => setBannerColumns(bannerColumns.map((item, index) => index === columnIndex ? { ...item, row_value: event.target.value } : item))} />}
                  {!manual && column.calculation === "difference" && <>
                    <div className="min-w-[150px] flex-[1_1_190px]"><Picker value={column.plan_column || banner.plan_column} onChange={(plan_column) => setBannerColumns(bannerColumns.map((item, index) => index === columnIndex ? { ...item, plan_column } : item))} options={columnNumeric} /></div>
                    <div className="min-w-[150px] flex-[1_1_190px]"><Picker value={column.fact_column || banner.fact_column} onChange={(fact_column) => setBannerColumns(bannerColumns.map((item, index) => index === columnIndex ? { ...item, fact_column } : item))} options={columnNumeric} /></div>
                  </>}
                  <Input
                    className="h-9 min-w-[130px] flex-[1_1_180px] text-xs"
                    value={column.label}
                    aria-label="Banner ustuni nomi"
                    onChange={(event) => setBannerColumns(bannerColumns.map((item, index) => index === columnIndex ? { ...item, label: event.target.value } : item))}
                  />
                  <Input
                    className="h-9 min-w-[90px] flex-[0_1_120px] text-xs"
                    value={column.unit ?? (column.key === "percent" ? "%" : banner.unit ?? "")}
                    placeholder="O‘lchov birligi"
                    aria-label="Banner ustuni o‘lchov birligi"
                    onChange={(event) => setBannerColumns(bannerColumns.map((item, index) => index === columnIndex ? { ...item, unit: event.target.value } : item))}
                  />
                  <Input
                    className="h-9 w-[90px] text-xs"
                    type="number"
                    min={0}
                    max={6}
                    value={column.decimal_places ?? ""}
                    placeholder="Kasr"
                    aria-label="Banner ustuni kasr xonalari"
                    onChange={(event) => setBannerColumns(bannerColumns.map((item, index) => index === columnIndex ? {
                      ...item,
                      decimal_places: event.target.value === "" ? null : Math.max(0, Math.min(6, Number(event.target.value))),
                    } : item))}
                  />
                  <div className="min-w-[105px] flex-[0_1_130px]">
                    <Picker
                      value={column.value_format ?? "auto"}
                      options={[
                        { value: "auto" as const, label: "Aqlli format" },
                        { value: "raw" as const, label: "Asl qiymat" },
                      ]}
                      onChange={(value_format) => setBannerColumns(bannerColumns.map((item, index) => index === columnIndex ? { ...item, value_format } : item))}
                    />
                  </div>
                  <div className="ml-auto flex shrink-0">
                    <Button type="button" size="icon" variant="ghost" className="h-9 w-9" aria-label="Ustunni yuqoriga" disabled={columnIndex === 0} onClick={() => {
                      const next = [...bannerColumns];
                      [next[columnIndex - 1], next[columnIndex]] = [next[columnIndex], next[columnIndex - 1]];
                      setBannerColumns(next);
                    }}><MSIcon name="arrow_upward" className="h-3.5 w-3.5" /></Button>
                    <Button type="button" size="icon" variant="ghost" className="h-9 w-9" aria-label="Ustunni pastga" disabled={columnIndex === bannerColumns.length - 1} onClick={() => {
                      const next = [...bannerColumns];
                      [next[columnIndex], next[columnIndex + 1]] = [next[columnIndex + 1], next[columnIndex]];
                      setBannerColumns(next);
                    }}><MSIcon name="arrow_downward" className="h-3.5 w-3.5" /></Button>
                    <Button type="button" size="icon" variant="ghost" className="h-9 w-9 text-destructive" aria-label="Banner ustunini olib tashlash" disabled={bannerColumns.length <= 1} onClick={() => setBannerColumns(bannerColumns.filter((_, index) => index !== columnIndex))}><MSIcon name="close" className="h-3.5 w-3.5" /></Button>
                  </div>
                </div>
              );
            })}
            <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs" disabled={bannerColumns.length >= 10} onClick={addBannerColumn}><MSIcon name="add" className="mr-1 h-3.5 w-3.5" />Ustun qo&apos;shish ({bannerColumns.length}/10)</Button>
            <p className="text-[10px] text-muted-foreground">Bitta qatorda 1–10 ta ustun. Har biri Excelning alohida varaq/qatoridan yoki qo‘lda kiritilgan qiymatdan olinishi mumkin.</p>
          </div>
        </Field>
        {needsPlan && columnField("Umumiy reja", banner.plan_column, (value) => patch("banners", i, { plan_column: value }))}
        {needsFact && columnField("Umumiy amalda", banner.fact_column, (value) => patch("banners", i, { fact_column: value }))}
        {needsPercent && columnField("Umumiy foiz", banner.percent_column, (value) => patch("banners", i, { percent_column: value }))}
        <Field label="Birlik">
          <Input className="h-9 text-xs" value={banner.unit ?? ""} onChange={(e) => patch("banners", i, { unit: e.target.value })} />
        </Field>
        <Field label="Raqam o‘lchami">
          <Input className="h-9 text-xs" type="number" min={14} max={64} value={banner.value_font_size ?? 26} onChange={(event) => patch("banners", i, { value_font_size: Math.max(14, Math.min(64, Number(event.target.value) || 26)) })} />
        </Field>
        <Field label="Raqam qalinligi">
          <Picker value={banner.value_font_weight ?? "black"} onChange={(value) => patch("banners", i, { value_font_weight: value })} options={[
            { value: "medium" as const, label: "Medium" },
            { value: "semibold" as const, label: "Semibold" },
            { value: "bold" as const, label: "Bold" },
            { value: "extrabold" as const, label: "Extrabold" },
            { value: "black" as const, label: "Black" },
          ]} />
        </Field>
        <Field label="Label joylashuvi">
          <Picker value={banner.label_position ?? "bottom"} onChange={(value) => patch("banners", i, { label_position: value })} options={[
            { value: "top" as const, label: "Raqam ustida" },
            { value: "bottom" as const, label: "Raqam ostida" },
          ]} />
        </Field>
        <Field label="Label o‘lchami">
          <Input className="h-9 text-xs" type="number" min={8} max={24} value={banner.label_font_size ?? 10} onChange={(event) => patch("banners", i, { label_font_size: Math.max(8, Math.min(24, Number(event.target.value) || 10)) })} />
        </Field>

        <Field label="Sohalar kesimi (ixtiyoriy)" className="col-span-2 sm:col-span-4">
          <div className="space-y-2 rounded-[12px] border border-dashed p-2">
            <label className="flex items-center gap-2 text-xs font-medium">
              <input type="checkbox" checked={banner.sectors.length > 0} onChange={(event) => {
                if (!event.target.checked) patch("banners", i, { sectors: [] });
                else addSector();
              }} />
              Banner ichida ochiladigan bo‘limni ko‘rsatish
            </label>
            {banner.sectors.length > 0 && <>
              <Input
                className="h-9 text-xs"
                value={banner.sectors_title ?? "Sohalar kesimida"}
                placeholder="Bo‘lim nomi"
                aria-label="Sohalar bo‘limi nomi"
                onChange={(event) => patch("banners", i, { sectors_title: event.target.value })}
              />
              <div className="rounded-[10px] border bg-background/50 p-2">
                <p className="mb-1.5 text-[11px] font-medium">Bo‘limda ko‘rinadigan ustunlar</p>
                <div className="flex flex-wrap gap-x-3 gap-y-1.5">
                  {bannerColumns.map((column) => {
                    const checked = sectorColumnKeys.includes(column.key);
                    return <label key={column.key} className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => patch("banners", i, {
                          sector_columns: checked
                            ? sectorColumnKeys.filter((key) => key !== column.key)
                            : [...sectorColumnKeys, column.key],
                        })}
                      />
                      {column.label || column.key}
                    </label>;
                  })}
                </div>
              </div>
            </>}
            {banner.sectors.map((sector, sectorIndex) => (
              <div key={sectorIndex} className="flex flex-wrap gap-1.5 rounded-[10px] border bg-background/50 p-2">
                <Input className="h-9 min-w-[150px] flex-1 text-xs" value={sector.label} placeholder="Soha nomi" onChange={(e) => patch("banners", i, { sectors: banner.sectors.map((item, index) => index === sectorIndex ? { ...item, label: e.target.value } : item) })} />
                <div className="min-w-[130px] flex-1"><Picker value={sector.sheet || banner.sheet || ""} onChange={(value) => patch("banners", i, { sectors: banner.sectors.map((item, index) => index === sectorIndex ? { ...item, sheet: value, row_column: "", plan_column: "", fact_column: "", percent_column: "" } : item) })} options={sheetOptions} /></div>
                <div className="min-w-[130px] flex-1"><Picker value={sector.row_column ?? ""} onChange={(value) => patch("banners", i, { sectors: banner.sectors.map((item, index) => index === sectorIndex ? { ...item, row_column: value } : item) })} options={columnOptions(sector.sheet || banner.sheet)} /></div>
                <Input className="h-9 min-w-[130px] flex-1 text-xs" value={sector.row_value ?? ""} placeholder="JAMI qatori qiymati" onChange={(event) => patch("banners", i, { sectors: banner.sectors.map((item, index) => index === sectorIndex ? { ...item, row_value: event.target.value } : item) })} />
                {bannerColumns.filter((column) => column.calculation !== "difference" && column.source !== "manual").map((column) => <div key={column.key} className="min-w-[150px] flex-1"><Picker value={sector.values?.[column.key] ?? ({ plan: sector.plan_column, fact: sector.fact_column, percent: sector.percent_column }[column.key] ?? "")} onChange={(value) => patch("banners", i, { sectors: banner.sectors.map((item, index) => index === sectorIndex ? { ...item, values: { ...(item.values ?? {}), [column.key]: value } } : item) })} options={columnOptions(sector.sheet || banner.sheet, true)} /></div>)}
                <Button type="button" size="icon" variant="ghost" className="h-9 w-9 text-destructive" aria-label="Sohani olib tashlash" onClick={() => patch("banners", i, { sectors: banner.sectors.filter((_, index) => index !== sectorIndex) })}><MSIcon name="close" className="h-4 w-4" /></Button>
              </div>
            ))}
            {banner.sectors.length > 0 && <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs" onClick={addSector}><MSIcon name="add" className="mr-1 h-3.5 w-3.5" />Soha qo&apos;shish</Button>}
            <p className="text-[10px] text-muted-foreground">Har bir qatorda faqat ko‘rinadigan ko‘rsatkichlar uchun manba ustunlari tanlanadi.</p>
          </div>
        </Field>

        <Field label="Banner ostidagi mini jadval" className="col-span-2 sm:col-span-4">
          <div className="space-y-2 rounded-[12px] border border-dashed p-2">
            <label className="flex items-center gap-2 text-xs">
              <input type="checkbox" checked={Boolean(banner.mini_table || banner.region_column)} onChange={(event) => {
                if (!event.target.checked) {
                  patch("banners", i, {
                    mini_table: null, region_column: "", region_plan_column: "",
                    region_fact_column: "", region_percent_column: "",
                  });
                  return;
                }
                patch("banners", i, { mini_table: defaultMiniTable() });
              }} />
              Mini jadvalni ko‘rsatish
            </label>
            {!banner.mini_table && banner.region_column && (
              <div className="space-y-2 rounded-[10px] bg-amber-500/10 p-2 text-[11px] text-muted-foreground">
                <span className="block">Bu eski hudud jadvali. Ustunlar, limit va saralash mezoni saqlangan holda yangi formatga o‘tkaziladi.</span>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="min-w-[180px] flex-1">
                    <Picker value={inferredLegacyRank} onChange={(rank_by) => patch("banners", i, { rank_by })} options={([
                      ["percent", "Foiz"], ["plan", "Reja"], ["fact", "Amalda"], ["difference", "Farq"],
                    ] as const).filter(([value]) => availableLegacyRank[value]).map(([value, label]) => ({ value, label }))} />
                  </div>
                  <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs" onClick={() => patch("banners", i, { mini_table: legacyMiniTable(), rank_by: inferredLegacyRank, region_column: "", region_plan_column: "", region_fact_column: "", region_percent_column: "" })}>Yangi formatga o‘tkazish</Button>
                </div>
              </div>
            )}
            {banner.mini_table && tableFields(banner.mini_table, (value) => patch("banners", i, { mini_table: { ...banner.mini_table!, ...value } }))}
          </div>
        </Field>
      </div>
    );
  }

  /** «kpis» blokining formasi — blokning AYNAN ostida chiziladi. */
  function kpiForm(i: number) {
    const kpi = current.kpis[i];
    if (!kpi) return null;
    const manual = kpi.source === "manual";
    return (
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
      <DecimalPlacesField
        value={kpi.decimal_places}
        onChange={(value) => patch("kpis", i, { decimal_places: value })}
      />
      <ValueFormatField
        value={kpi.value_format}
        onChange={(value) => patch("kpis", i, { value_format: value })}
      />

      {!manual && (
        <RowScopeFields
          value={kpi}
          rowCount={sheetOf(kpi.sheet)?.row_count}
          onChange={(v) => patch("kpis", i, v)}
        />
      )}
    </div>
    );
  }

  /** «charts» blokining formasi — blokning AYNAN ostida chiziladi. */
  function chartForm(i: number) {
    const chart = current.charts[i];
    if (!chart) return null;
    return (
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
      <DecimalPlacesField
        value={chart.decimal_places}
        onChange={(value) => patch("charts", i, { decimal_places: value })}
      />
      <ValueFormatField
        value={chart.value_format}
        onChange={(value) => patch("charts", i, { value_format: value })}
      />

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
    );
  }

  /** «highlights» blokining formasi — blokning AYNAN ostida chiziladi. */
  function highlightForm(i: number) {
    const h = current.highlights[i];
    if (!h) return null;
    return (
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
      <DecimalPlacesField
        value={h.decimal_places}
        onChange={(value) => patch("highlights", i, { decimal_places: value })}
      />
      <ValueFormatField
        value={h.value_format}
        onChange={(value) => patch("highlights", i, { value_format: value })}
      />

      <RowScopeFields
        value={h}
        rowCount={sheetOf(h.sheet)?.row_count}
        onChange={(v) => patch("highlights", i, v)}
      />
    </div>
    );
  }

  /** «tables» blokining formasi — blokning AYNAN ostida chiziladi.
   *
   *  Mini jadval — oddiy jadval: ustunlar ro'yxati va tartiblash. Ajratib
   *  qo'yilgan «reja/amalda/foiz» maydonlari yo'q, shuning uchun forma ham
   *  bitta ustunlar ro'yxatidan iborat. */
  function tableFields(
    t: ReportTableSpec,
    updateTable: (value: Partial<ReportTableSpec>) => void,
  ) {
    const cols = t.columns ?? [];
    const sourceSheet = sheetOf(t.sheet);
    const resetSourceSheet = (sheetName: string) => {
      const nextSheet = sheetOf(sheetName);
      const label = nextSheet?.columns.find((column) => column.type !== "number")?.name
        ?? nextSheet?.columns[0]?.name
        ?? "";
      const values = (nextSheet?.columns ?? [])
        .filter((column) => column.type === "number")
        .slice(0, 3)
        .map((column) => ({ column: column.name, label: "", unit: "", decimal_places: null }));
      updateTable({
        sheet: sheetName,
        columns: label ? [{ column: label, label: "", unit: "", decimal_places: null }, ...values] : [],
        sort_by: values[0]?.column ?? "",
        filters: [],
        include_rows: [],
        exclude_rows: [],
        row_labels: {},
        row_from: null,
        row_to: null,
      });
    };
    const numericNames = new Set(
      (sheetOf(t.sheet)?.columns ?? [])
        .filter((c) => c.type === "number")
        .map((c) => c.name),
    );
    cols.forEach((column) => {
      if (column.calculation === "difference") numericNames.add(column.column);
    });
    // Nomlar ustunidagi qiymatlar — «qaysi qator» tanlovlari uchun. Bir
    // ro'yxat uch joyda ishlatiladi: chiqarib tashlash, nomini o'zgartirish
    // va (bilvosita) qo'lda qator qo'shish.
    const rowOptions = valueOptions(t.sheet, cols[0]?.column ?? "");
    const drill = t.drilldown;
    const drillSheet = sheetOf(drill?.sheet ?? t.sheet);
    const drillColumns = drill?.columns ?? [];
    const drillNumeric = new Set(
      (drillSheet?.columns ?? []).filter((column) => column.type === "number").map((column) => column.name),
    );
    const patchDrill = (value: Partial<NonNullable<ReportTableSpec["drilldown"]>>) => {
      if (!drill) return;
      updateTable({ drilldown: { ...drill, ...value } });
    };
    const inferredColumnGroups = (() => {
      const grouped = new Map<string, NonNullable<ReportTableDrilldownSpec["groups"]>[number]>();
      for (const column of drillSheet?.columns ?? []) {
        if (column.type !== "number") continue;
        const parts = column.name.split(" · ").map((part) => part.trim()).filter(Boolean);
        if (parts.length < 2) continue;
        const label = parts.slice(0, -1).join(" · ");
        const leaf = parts.at(-1) ?? column.name;
        if (/^(jami|жами|умумий|total)$/i.test(label)) continue;
        const group = grouped.get(label) ?? { label, columns: [] };
        group.columns.push({
          column: column.name,
          label: leaf,
          unit: "",
          decimal_places: null,
        });
        grouped.set(label, group);
      }
      return [...grouped.values()].filter((group) => group.columns.length > 0);
    })();
    const setCols = (next: ReportTableSpec["columns"]) =>
      updateTable({
        columns: next,
        // Tartiblash ustuni ro'yxatdan chiqib ketgan bo'lsa tartib bekor
        // qilinadi — aks holda backend uni jimgina tashlab yuborardi.
        sort_by: next.some((c) => c.column === t.sort_by) ? t.sort_by : "",
        filters: (t.filters ?? []).filter((filter) =>
          next.some((column) => column.column === filter.column),
        ),
        aggregate: next.some((column) => column.calculation === "difference")
          && t.aggregate === "count" ? "sum" : t.aggregate,
      });
    return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      <Field label="Excel manbasi" className="col-span-2 sm:col-span-4">
        <div className="grid grid-cols-2 gap-2 rounded-[12px] border border-dashed p-2 sm:grid-cols-4">
          <Field label="Varaq">
            <Picker
              value={t.sheet ?? ""}
              onChange={resetSourceSheet}
              options={sheetOptions}
            />
          </Field>
          <Field label="Qator nomi ustuni">
            <Picker
              value={cols[0]?.column ?? ""}
              onChange={(column) => setCols([
                { column, label: cols[0]?.label ?? "", unit: "", decimal_places: null },
                ...cols.slice(1),
              ])}
              options={columnOptions(t.sheet)}
            />
          </Field>
          <RowScopeFields
            value={t}
            rowCount={sourceSheet?.row_count}
            onChange={(value) => updateTable(value)}
          />
          <p className="col-span-2 text-[10px] text-muted-foreground sm:col-span-4">
            Varaq, qator nomi ustuni va qator oralig‘ini tanlang; pastdagi
            qatorlar hamda ko‘rsatkich ustunlari aynan shu Excel kataklaridan olinadi.
          </p>
        </div>
      </Field>
      <Field label="Sarlavha" className="col-span-2">
        <Input
          className="h-9 text-xs"
          value={t.title}
          onChange={(e) => updateTable({ title: e.target.value })}
        />
      </Field>
      <Field label="Nechta qator">
        <Input
          className="h-9 text-xs"
          type="number"
          min={1}
          max={1000}
          value={t.limit ?? 5}
          onChange={(e) =>
            updateTable({
              limit: Math.max(1, Math.min(1000, Number(e.target.value) || 5)),
            })
          }
        />
      </Field>
      <Field label="Tartiblash ustuni">
        <Picker
          value={t.sort_by ?? ""}
          onChange={(v) => updateTable({ sort_by: v })}
          options={[
            { value: "", label: "— jadvaldagi tartib —" },
            ...cols
              .slice(1)
              .filter((c) => numericNames.has(c.column))
              .map((c) => ({ value: c.column, label: c.label || c.column })),
          ]}
        />
      </Field>
      <Field label="Yo'nalish (rang)">
        <Picker
          value={t.direction}
          onChange={(v) => updateTable({ direction: v })}
          options={[
            { value: "best" as const, label: "Kattadan kichikka (yashil)" },
            {
              value: "ascending_green" as const,
              label: "Kichikdan kattaga (yashil)",
            },
            { value: "worst" as const, label: "Kichikdan kattaga (qizil)" },
            {
              value: "descending_red" as const,
              label: "Kattadan kichikka (qizil)",
            },
          ]}
        />
      </Field>
      <Field label="Jamlash">
        {/* Bir nom bir necha qatorda uchrasa raqamlar shu usulda birlashadi. */}
        <Picker
          value={cols.some((column) => column.calculation === "difference") && t.aggregate === "count" ? "sum" : t.aggregate}
          onChange={(v) => updateTable({ aggregate: v })}
          options={cols.some((column) => column.calculation === "difference")
            ? AGGREGATES.filter((option) => option.value !== "count")
            : AGGREGATES}
        />
      </Field>
      <Field label={`Filtrlar (${t.filters?.length ?? 0})`} className="col-span-2 sm:col-span-4">
        <div className="space-y-1.5 rounded-[10px] border border-dashed p-2">
          {(t.filters ?? []).map((filter, filterIndex) => {
            const numeric = numericNames.has(filter.column);
            return (
              <div key={filterIndex} className="flex flex-wrap gap-1.5">
                <div className="min-w-[140px] flex-1">
                  <Picker value={filter.column} onChange={(column) => updateTable({ filters: (t.filters ?? []).map((item, index) => index === filterIndex ? { ...item, column, operator: numericNames.has(column) ? "gte" : "contains", value: numericNames.has(column) ? 0 : "" } : item) })} options={cols.map((column) => ({ value: column.column, label: column.label || column.column }))} />
                </div>
                <div className="min-w-[160px] flex-1">
                  <Picker value={filter.operator} onChange={(operator) => updateTable({ filters: (t.filters ?? []).map((item, index) => index === filterIndex ? { ...item, operator } : item) })} options={numeric ? [
                    { value: "gt" as const, label: "Katta (>)" },
                    { value: "gte" as const, label: "Katta yoki teng (≥)" },
                    { value: "lt" as const, label: "Kichik (<)" },
                    { value: "lte" as const, label: "Kichik yoki teng (≤)" },
                    { value: "eq" as const, label: "Teng (=)" },
                    { value: "ne" as const, label: "Teng emas (≠)" },
                  ] : [
                    { value: "contains" as const, label: "Matnni o‘z ichiga oladi" },
                    { value: "eq" as const, label: "Teng" },
                    { value: "ne" as const, label: "Teng emas" },
                  ]} />
                </div>
                <Input className="h-9 min-w-[120px] flex-1 text-xs" type={numeric ? "number" : "text"} value={String(filter.value)} placeholder={numeric ? "Masalan: 100" : "Qiymat"} onChange={(event) => updateTable({ filters: (t.filters ?? []).map((item, index) => index === filterIndex ? { ...item, value: numeric ? Number(event.target.value) : event.target.value } : item) })} />
                <Button type="button" size="icon" variant="ghost" className="h-9 w-9 shrink-0 text-destructive" aria-label="Filtrni olib tashlash" onClick={() => updateTable({ filters: (t.filters ?? []).filter((_, index) => index !== filterIndex) })}><MSIcon name="close" className="h-3.5 w-3.5" /></Button>
              </div>
            );
          })}
          <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs" disabled={!cols.length || (t.filters?.length ?? 0) >= 8} onClick={() => {
            const column = cols.find((item) => numericNames.has(item.column))?.column ?? cols[0]?.column;
            if (!column) return;
            updateTable({ filters: [...(t.filters ?? []), { column, operator: numericNames.has(column) ? "gte" : "contains", value: numericNames.has(column) ? 0 : "" }] });
          }}><MSIcon name="filter_alt" className="mr-1 h-3.5 w-3.5" />Filtr qo&apos;shish</Button>
          <p className="text-[10px] text-muted-foreground">Barcha filtrlar bir vaqtda ishlaydi. Foiz uchun 100% ni oddiy 100 ko‘rinishida kiriting.</p>
        </div>
      </Field>
      {/* Ustunlar — jadvalning o'zagi. Birinchisi nomlar ustuni, qolganlari
          ko'rsatiladigan ustunlar; har birining o'z o'lchov birligi bor. */}
      <Field
        label={`Ustunlar · birinchisi — nomlar ustuni (${cols.length})`}
        className="col-span-2 sm:col-span-4"
      >
        <div className="space-y-1.5">
          {cols.map((c, ci) => (
            <div key={ci} className="flex flex-wrap items-center gap-1.5">
              <span className="w-16 shrink-0 text-[10px] font-semibold uppercase text-muted-foreground">
                {ci === 0 ? "Nomlar" : `${ci + 1}-ustun`}
              </span>
              <div className="min-w-[140px] flex-1">
                {c.calculation === "difference" ? (
                  <div className="flex h-9 items-center rounded-md border border-input bg-muted/40 px-2 text-xs font-semibold">Hisoblangan: Farq</div>
                ) : (
                  <Picker
                    value={c.column}
                    onChange={(v) =>
                      setCols(cols.map((x, xi) => (xi === ci ? { ...x, column: v } : x)))
                    }
                    options={columnOptions(t.sheet, ci > 0)}
                  />
                )}
              </div>
              {c.calculation === "difference" && (
                <>
                  <div className="min-w-[140px] flex-1">
                    <Picker value={c.plan_column ?? ""} onChange={(plan_column) => setCols(cols.map((x, xi) => xi === ci ? { ...x, plan_column } : x))} options={columnOptions(t.sheet, true)} />
                  </div>
                  <div className="min-w-[140px] flex-1">
                    <Picker value={c.fact_column ?? ""} onChange={(fact_column) => setCols(cols.map((x, xi) => xi === ci ? { ...x, fact_column } : x))} options={columnOptions(t.sheet, true)} />
                  </div>
                </>
              )}
              <Input
                className="h-9 min-w-[120px] flex-1 text-xs"
                value={c.label ?? ""}
                placeholder={c.column || "sarlavha"}
                onChange={(e) =>
                  setCols(
                    cols.map((x, xi) => (xi === ci ? { ...x, label: e.target.value } : x)),
                  )
                }
              />
              {ci > 0 && numericNames.has(c.column) && (
                <div className="min-w-[170px] flex-1">
                  <Picker
                    value={c.value_format ?? "auto"}
                    onChange={(value) =>
                      setCols(cols.map((x, xi) =>
                        xi === ci ? { ...x, value_format: value === "raw" ? "raw" : "auto" } : x,
                      ))
                    }
                    options={[
                      { value: "auto", label: "Aqlli format" },
                      { value: "raw", label: "Aniq qiymat" },
                    ]}
                  />
                </div>
              )}
              <Input
                className="h-9 min-w-[110px] flex-1 text-xs"
                value={c.unit ?? ""}
                placeholder="O'lchov birligi"
                aria-label={`${ci + 1}-ustun o'lchov birligi`}
                onChange={(e) =>
                  setCols(
                    cols.map((x, xi) => (xi === ci ? { ...x, unit: e.target.value } : x)),
                  )
                }
              />
              <Input
                className="h-9 w-[110px] shrink-0 text-xs"
                type="number"
                min={0}
                max={6}
                step={1}
                value={c.decimal_places ?? ""}
                placeholder={numericNames.has(c.column) ? "Kasr xonasi" : "—"}
                disabled={!numericNames.has(c.column)}
                aria-label={`${ci + 1}-ustun kasr xonalari`}
                onChange={(e) => {
                  const value =
                    e.target.value === ""
                      ? null
                      : Math.max(
                          0,
                          Math.min(6, Math.trunc(Number(e.target.value) || 0)),
                        );
                  setCols(
                    cols.map((x, xi) =>
                      xi === ci ? { ...x, decimal_places: value } : x,
                    ),
                  );
                }}
              />
              <Button
                type="button"
                size="icon"
                variant="ghost"
                className="h-8 w-8 shrink-0"
                aria-label="Yuqoriga"
                disabled={ci <= 1}
                onClick={() => {
                  const next = [...cols];
                  [next[ci - 1], next[ci]] = [next[ci], next[ci - 1]];
                  setCols(next);
                }}
              >
                <MSIcon name="arrow_upward" className="h-3.5 w-3.5" />
              </Button>
              <Button
                type="button"
                size="icon"
                variant="ghost"
                className="h-8 w-8 shrink-0 text-destructive"
                aria-label="Ustunni olib tashlash"
                disabled={cols.length <= 2}
                onClick={() => setCols(cols.filter((_, xi) => xi !== ci))}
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
            disabled={cols.length >= 6}
            onClick={() => {
              const free = columnOptions(t.sheet, true)
                .map((o) => o.value)
                .filter((v) => !cols.some((x) => x.column === v));
              if (!free.length) return;
              setCols([
                ...cols,
                { column: free[0], label: "", unit: "", decimal_places: null },
              ]);
            }}
          >
            <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
            Ustun qo&apos;shish
          </Button>
          <Button
            type="button"
            size="sm"
            variant="secondary"
            className="ml-1 h-7 px-2 text-xs"
            disabled={cols.length >= 6 || cols.some((column) => column.calculation === "difference")}
            onClick={() => {
              const numeric = columnOptions(t.sheet, true).map((option) => option.value);
              const plan = cols.find((column) => /reja|режа|plan|prognoz/i.test(`${column.label ?? ""} ${column.column}`))?.column ?? numeric[0] ?? "";
              const fact = cols.find((column) => /amalda|амалда|fakt|fact|факт/i.test(`${column.label ?? ""} ${column.column}`))?.column ?? numeric.find((column) => column !== plan) ?? plan;
              if (!plan || !fact) return;
              setCols([...cols, {
                column: TABLE_DIFFERENCE_COLUMN,
                calculation: "difference",
                plan_column: plan,
                fact_column: fact,
                label: "Farq",
                unit: "",
                decimal_places: null,
              }]);
            }}
          >
            <MSIcon name="difference" className="mr-1 h-3.5 w-3.5" />
            Farq ustuni
          </Button>
          <p className="text-[10px] text-muted-foreground">
            Oddiy ustunlar Excel kataklaridan olinadi. «Farq» ustuni tanlangan
            amalda qiymatidan reja qiymatini ayirib hisoblanadi va uni ham
            filtrlash yoki tartiblash mumkin.
          </p>
        </div>
      </Field>

      {/* Qatorlarni jadvaldan chiqarib tashlash (masalan «Jami»). */}
      {/* Qatorlar: chiqarib tashlash, nomini o'zgartirish va qo'lda qo'shish.
          Uchalasi ham qiymatlarga tegmaydi — fayldagi qator o'z kataklari
          bilan qoladi, faqat ko'rinadigan nomi yoki ro'yxatdagi o'rni
          o'zgaradi. */}
      <Field label="Exceldan olinadigan qatorlar" className="col-span-2 sm:col-span-4">
        <div className="space-y-2">
          {(t.include_rows ?? []).length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {(t.include_rows ?? []).map((name, ri) => (
                <button
                  key={`${name}-${ri}`}
                  type="button"
                  title="Tanlovdan olib tashlash"
                  onClick={() =>
                    updateTable({
                      include_rows: (t.include_rows ?? []).filter((_, xi) => xi !== ri),
                    })
                  }
                  className="rounded-full border border-primary/30 bg-primary/5 px-2.5 py-1 text-[11px] text-primary hover:bg-primary/10"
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
              updateTable({
                include_rows: [...(t.include_rows ?? []), v],
                limit: Math.max(t.limit ?? 0, (t.include_rows?.length ?? 0) + 1),
              });
            }}
            options={[
              { value: "", label: "— Excel qatorini qo‘shish —" },
              ...rowOptions.filter((o) => !(t.include_rows ?? []).includes(o.value)),
            ]}
          />
          {(t.exclude_rows ?? []).length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {(t.exclude_rows ?? []).map((name, ri) => (
                <button
                  key={`${name}-${ri}`}
                  type="button"
                  title="Qaytarish"
                  onClick={() =>
                    updateTable({
                      exclude_rows: (t.exclude_rows ?? []).filter((_, xi) => xi !== ri),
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
              updateTable({
                exclude_rows: [...(t.exclude_rows ?? []), v],
              });
            }}
            options={[
              { value: "", label: "— qatorni chiqarib tashlash —" },
              ...rowOptions.filter(
                (o) => !(t.exclude_rows ?? []).includes(o.value),
              ),
            ]}
          />

          {/* Nomini o'zgartirish: chapda fayldagi nom, o'ngda ko'rinadigani. */}
          {Object.entries(t.row_labels ?? {}).map(([from, to]) => (
            <div key={from} className="flex flex-wrap items-center gap-1.5">
              <span
                className="min-w-[120px] flex-1 truncate rounded-md border border-input bg-muted/40 px-2 py-1.5 text-[11px] text-muted-foreground"
                title={from}
              >
                {from}
              </span>
              <MSIcon name="arrow_forward" className="h-3.5 w-3.5 text-muted-foreground" />
              <Input
                className="h-9 min-w-[140px] flex-1 text-xs"
                value={to}
                placeholder="ko'rinadigan nom"
                onChange={(e) =>
                  updateTable({
                    row_labels: { ...(t.row_labels ?? {}), [from]: e.target.value },
                  })
                }
              />
              <Button
                type="button"
                size="icon"
                variant="ghost"
                className="h-8 w-8 shrink-0 text-destructive"
                aria-label="Nomni qaytarish"
                onClick={() => {
                  const next = { ...(t.row_labels ?? {}) };
                  delete next[from];
                  updateTable({ row_labels: next });
                }}
              >
                <MSIcon name="close" className="h-3.5 w-3.5" />
              </Button>
            </div>
          ))}
          <Picker
            value=""
            onChange={(v) => {
              if (!v) return;
              updateTable({
                row_labels: { ...(t.row_labels ?? {}), [v]: v },
              });
            }}
            options={[
              { value: "", label: "— qator nomini o'zgartirish —" },
              ...rowOptions.filter((o) => !(t.row_labels ?? {})[o.value]),
            ]}
          />

          {/* Qo'lda qator: har bir ustun uchun qiymat odam tomonidan
              kiritiladi va jadvalda «qo'lda» deb belgilanadi. */}
          {(t.extra_rows ?? []).map((r, ri) => (
            <div
              key={ri}
              className="flex flex-wrap items-center gap-1.5 rounded-[10px] border border-dashed p-1.5"
            >
              <Input
                className="h-9 min-w-[120px] flex-1 text-xs"
                value={r.name}
                placeholder="Qator nomi"
                onChange={(e) =>
                  updateTable({
                    extra_rows: (t.extra_rows ?? []).map((x, xi) =>
                      xi === ri ? { ...x, name: e.target.value } : x,
                    ),
                  })
                }
              />
              {cols.slice(1).map((c) => (
                <Input
                  key={c.column}
                  className="h-9 w-28 text-xs"
                  type={numericNames.has(c.column) ? "number" : "text"}
                  value={String(r.values?.[c.column] ?? "")}
                  placeholder={c.label || c.column}
                  onChange={(e) =>
                    updateTable({
                      extra_rows: (t.extra_rows ?? []).map((x, xi) =>
                        xi === ri
                          ? {
                              ...x,
                              values: {
                                ...(x.values ?? {}),
                                [c.column]: numericNames.has(c.column)
                                  ? Number(e.target.value)
                                  : e.target.value,
                              },
                            }
                          : x,
                      ),
                    })
                  }
                />
              ))}
              <Button
                type="button"
                size="icon"
                variant="ghost"
                className="h-8 w-8 shrink-0 text-destructive"
                aria-label="Qatorni o'chirish"
                onClick={() =>
                  updateTable({
                    extra_rows: (t.extra_rows ?? []).filter((_, xi) => xi !== ri),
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
              updateTable({
                extra_rows: [...(t.extra_rows ?? []), { name: "", values: {} }],
              })
            }
          >
            <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
            Qator qo&apos;shish (qo&apos;lda)
          </Button>
          <p className="text-[10px] text-muted-foreground">
            Qo&apos;lda qo&apos;shilgan qator jadvalda &laquo;qo&apos;lda&raquo;
            deb belgilanadi — uning raqamlari fayldan emas, siz kiritganingizdan
            keladi.
          </p>
        </div>
      </Field>

      <Field label="Qator tafsilotlari" className="col-span-2 sm:col-span-4">
        <div className="space-y-3 rounded-[12px] border border-dashed p-3">
          <label className="flex items-center gap-2 text-xs font-medium">
            <input
              type="checkbox"
              checked={Boolean(drill)}
              onChange={(event) => {
                if (!event.target.checked) {
                  updateTable({ drilldown: null });
                  return;
                }
                const sourceSheet = sheetOf(t.sheet) ?? firstSheet;
                const textColumns = (sourceSheet?.columns ?? []).filter((column) => column.type !== "number");
                const numberColumns = (sourceSheet?.columns ?? []).filter((column) => column.type === "number");
                const parentColumn = textColumns[0]?.name ?? sourceSheet?.columns[0]?.name ?? "";
                const childColumn = textColumns.find((column) => column.name !== parentColumn)?.name ?? parentColumn;
                updateTable({
                  drilldown: {
                    title: "Tafsilotlar",
                    mode: "rows",
                    sheet: sourceSheet?.sheet_name ?? t.sheet ?? "",
                    parent_column: parentColumn,
                    columns: [
                      { column: childColumn, label: "", unit: "", decimal_places: null },
                      ...numberColumns.slice(0, 3).map((column) => ({ column: column.name, label: "", unit: "", decimal_places: null })),
                    ],
                    groups: [],
                    sort_by: "",
                    aggregate: "sum",
                    direction: "best",
                    limit: 20,
                    skip_totals: true,
                  },
                });
              }}
            />
            Qator bosilganda unga bog&apos;liq ichki qatorlarni ochish
          </label>
          <p className="text-[10px] text-muted-foreground">
            Bog&apos;lovchi ustundagi qiymat asosiy qator nomiga teng bo&apos;lsa,
            o&apos;sha Excel qatorlari ichki ro&apos;yxatda ko&apos;rsatiladi.
          </p>
          {drill && (
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <Field label="Ichki bo'lim nomi" className="col-span-2">
                <Input className="h-9 text-xs" value={drill.title} onChange={(event) => patchDrill({ title: event.target.value })} />
              </Field>
              <Field label="Ma'lumot joylashuvi">
                <Picker
                  value={drill.mode ?? "rows"}
                  onChange={(mode) => patchDrill({
                    mode,
                    columns: mode === "rows" ? drill.columns : [],
                    groups: mode === "column_groups"
                      ? ((drill.groups?.length ?? 0) > 0 ? drill.groups : inferredColumnGroups)
                      : [],
                    aggregate: mode === "column_groups" ? "first" : drill.aggregate,
                    sort_by: "",
                  })}
                  options={[
                    { value: "rows" as const, label: "Alohida qatorlarda" },
                    { value: "column_groups" as const, label: "Bitta qatordagi ustun guruhlari" },
                  ]}
                />
              </Field>
              {sheets.length > 1 && (
                <Field label="Ichki qatorlar varag'i">
                  <Picker
                    value={drill.sheet ?? t.sheet ?? ""}
                    onChange={(sheet) => {
                      const nextSheet = sheetOf(sheet);
                      const nextGroups = new Map<string, NonNullable<ReportTableDrilldownSpec["groups"]>[number]>();
                      for (const column of nextSheet?.columns ?? []) {
                        if (column.type !== "number") continue;
                        const parts = column.name.split(" · ").map((part) => part.trim()).filter(Boolean);
                        if (parts.length < 2) continue;
                        const label = parts.slice(0, -1).join(" · ");
                        if (/^(jami|жами|умумий|total)$/i.test(label)) continue;
                        const group = nextGroups.get(label) ?? { label, columns: [] };
                        group.columns.push({ column: column.name, label: parts.at(-1) ?? column.name, unit: "", decimal_places: null });
                        nextGroups.set(label, group);
                      }
                      patchDrill({
                        sheet,
                        parent_column: "",
                        columns: [],
                        groups: drill.mode === "column_groups" ? [...nextGroups.values()] : [],
                        sort_by: "",
                      });
                    }}
                    options={sheetOptions}
                  />
                </Field>
              )}
              <Field label="Ota bilan bog'lovchi ustun">
                <Picker value={drill.parent_column} onChange={(parent_column) => patchDrill({ parent_column })} options={columnOptions(drill.sheet ?? t.sheet)} />
              </Field>
              <Field label="Nechta ichki qator">
                <Input className="h-9 text-xs" type="number" min={1} max={1000} value={drill.limit ?? 20} onChange={(event) => patchDrill({ limit: Math.max(1, Math.min(1000, Number(event.target.value) || 20)) })} />
              </Field>
              <Field label="Jamlash">
                <Picker value={drill.aggregate} onChange={(aggregate) => patchDrill({ aggregate })} options={AGGREGATES} />
              </Field>
              {(drill.mode ?? "rows") === "rows" && <Field label="Tartiblash ustuni">
                <Picker
                  value={drill.sort_by ?? ""}
                  onChange={(sort_by) => patchDrill({ sort_by })}
                  options={[{ value: "", label: "— Excel tartibi —" }, ...drillColumns.slice(1).filter((column) => drillNumeric.has(column.column) || column.calculation === "difference").map((column) => ({ value: column.column, label: column.label || column.column }))]}
                />
              </Field>}
              {(drill.mode ?? "rows") === "rows" && <Field label="Tartib yo'nalishi">
                <Picker value={drill.direction} onChange={(direction) => patchDrill({ direction })} options={[{ value: "best" as const, label: "Kattadan kichikka" }, { value: "worst" as const, label: "Kichikdan kattaga" }]} />
              </Field>}
              {(drill.mode ?? "rows") === "rows" && <Field label={`Ichki ustunlar (${drillColumns.length})`} className="col-span-2 sm:col-span-4">
                <div className="space-y-1.5">
                  {drillColumns.map((column, columnIndex) => (
                    <div key={columnIndex} className="flex flex-wrap items-center gap-1.5">
                      <span className="w-16 shrink-0 text-[10px] font-semibold uppercase text-muted-foreground">{columnIndex === 0 ? "Nomlar" : `${columnIndex + 1}-ustun`}</span>
                      <div className="min-w-[150px] flex-1">
                        {column.calculation === "difference" ? (
                          <div className="flex h-9 items-center rounded-md border border-input bg-muted/40 px-2 text-xs font-semibold">Hisoblangan: Farq</div>
                        ) : (
                          <Picker
                            value={column.column}
                            onChange={(name) => patchDrill({ columns: drillColumns.map((entry, index) => index === columnIndex ? { ...entry, column: name } : entry) })}
                            options={columnOptions(drill.sheet ?? t.sheet, columnIndex > 0)}
                          />
                        )}
                      </div>
                      {column.calculation === "difference" && (
                        <>
                          <div className="min-w-[140px] flex-1"><Picker value={column.plan_column ?? ""} onChange={(plan_column) => patchDrill({ columns: drillColumns.map((entry, index) => index === columnIndex ? { ...entry, plan_column } : entry) })} options={columnOptions(drill.sheet ?? t.sheet, true)} /></div>
                          <div className="min-w-[140px] flex-1"><Picker value={column.fact_column ?? ""} onChange={(fact_column) => patchDrill({ columns: drillColumns.map((entry, index) => index === columnIndex ? { ...entry, fact_column } : entry) })} options={columnOptions(drill.sheet ?? t.sheet, true)} /></div>
                        </>
                      )}
                      <Input className="h-9 min-w-[120px] flex-1 text-xs" value={column.label ?? ""} placeholder={column.column || "Sarlavha"} onChange={(event) => patchDrill({ columns: drillColumns.map((entry, index) => index === columnIndex ? { ...entry, label: event.target.value } : entry) })} />
                      {columnIndex > 0 && <Input className="h-9 w-28 text-xs" value={column.unit ?? ""} placeholder="Birlik" onChange={(event) => patchDrill({ columns: drillColumns.map((entry, index) => index === columnIndex ? { ...entry, unit: event.target.value } : entry) })} />}
                      {columnIndex > 0 && <Input className="h-9 w-24 text-xs" type="number" min={0} max={6} value={column.decimal_places ?? ""} placeholder="Kasr" onChange={(event) => patchDrill({ columns: drillColumns.map((entry, index) => index === columnIndex ? { ...entry, decimal_places: event.target.value === "" ? null : Math.max(0, Math.min(6, Number(event.target.value) || 0)) } : entry) })} />}
                      {columnIndex > 0 && (
                        <div className="min-w-[140px] flex-1"><Picker value={column.value_format ?? "auto"} onChange={(value_format) => patchDrill({ columns: drillColumns.map((entry, index) => index === columnIndex ? { ...entry, value_format } : entry) })} options={[{ value: "auto" as const, label: "Aqlli format" }, { value: "raw" as const, label: "Aniq qiymat" }]} /></div>
                      )}
                      <Button type="button" size="icon" variant="ghost" className="h-8 w-8" disabled={columnIndex <= 1} aria-label="Ichki ustunni yuqoriga ko'chirish" onClick={() => {
                        const next = [...drillColumns];
                        [next[columnIndex - 1], next[columnIndex]] = [next[columnIndex], next[columnIndex - 1]];
                        patchDrill({ columns: next });
                      }}><MSIcon name="arrow_upward" className="h-3.5 w-3.5" /></Button>
                      <Button type="button" size="icon" variant="ghost" className="h-8 w-8 text-destructive" disabled={drillColumns.length <= 2} aria-label="Ichki ustunni olib tashlash" onClick={() => patchDrill({ columns: drillColumns.filter((_, index) => index !== columnIndex), sort_by: drill.sort_by === column.column ? "" : drill.sort_by })}><MSIcon name="close" className="h-3.5 w-3.5" /></Button>
                    </div>
                  ))}
                  <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs" disabled={drillColumns.length >= 6} onClick={() => {
                    const used = new Set(drillColumns.map((column) => column.column));
                    const available = columnOptions(drill.sheet ?? t.sheet, true).find((option) => !used.has(option.value));
                    if (available) patchDrill({ columns: [...drillColumns, { column: available.value, label: "", unit: "", decimal_places: null }] });
                  }}><MSIcon name="add" className="mr-1 h-3.5 w-3.5" />Ichki ustun qo&apos;shish</Button>
                  <Button type="button" size="sm" variant="secondary" className="ml-1 h-7 px-2 text-xs" disabled={drillColumns.length >= 6 || drillColumns.some((column) => column.calculation === "difference")} onClick={() => {
                    const numeric = columnOptions(drill.sheet ?? t.sheet, true).map((option) => option.value);
                    const plan = drillColumns.find((column) => /reja|режа|plan|prognoz/i.test(`${column.label ?? ""} ${column.column}`))?.column ?? numeric[0] ?? "";
                    const fact = drillColumns.find((column) => /amalda|амалда|fakt|fact|факт/i.test(`${column.label ?? ""} ${column.column}`))?.column ?? numeric.find((column) => column !== plan) ?? plan;
                    if (plan && fact) patchDrill({ columns: [...drillColumns, { column: TABLE_DIFFERENCE_COLUMN, calculation: "difference", plan_column: plan, fact_column: fact, label: "Farq", unit: "", decimal_places: null }] });
                  }}><MSIcon name="difference" className="mr-1 h-3.5 w-3.5" />Farq ustuni</Button>
                </div>
              </Field>}
              {drill.mode === "column_groups" && (
                <Field label={`Ustun guruhlari (${drill.groups?.length ?? 0})`} className="col-span-2 sm:col-span-4">
                  <div className="space-y-2">
                    <div className="flex flex-wrap gap-1.5">
                      <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs" disabled={!inferredColumnGroups.length} onClick={() => patchDrill({ groups: inferredColumnGroups })}>
                        <MSIcon name="auto_fix_high" className="mr-1 h-3.5 w-3.5" />Guruhlangan sarlavhalardan avtomatik olish
                      </Button>
                      <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs" onClick={() => patchDrill({ groups: [...(drill.groups ?? []), { label: "", columns: [] }] })}>
                        <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />Soha qo&apos;shish
                      </Button>
                    </div>
                    {(drill.groups ?? []).map((group, groupIndex) => (
                      <div key={groupIndex} className="space-y-1.5 rounded-[10px] border border-dashed p-2">
                        <div className="flex items-center gap-1.5">
                          <Input className="h-9 flex-1 text-xs" value={group.label} placeholder="Masalan: Investitsiya loyihalari" onChange={(event) => patchDrill({ groups: (drill.groups ?? []).map((entry, index) => index === groupIndex ? { ...entry, label: event.target.value } : entry) })} />
                          <Button type="button" size="icon" variant="ghost" className="h-8 w-8 text-destructive" aria-label="Sohani olib tashlash" onClick={() => patchDrill({ groups: (drill.groups ?? []).filter((_, index) => index !== groupIndex) })}><MSIcon name="close" className="h-3.5 w-3.5" /></Button>
                        </div>
                        {group.columns.map((column, columnIndex) => (
                          <div key={columnIndex} className="flex flex-wrap items-center gap-1.5 pl-2">
                            <div className="min-w-[180px] flex-1">
                              {column.calculation === "difference" ? <div className="flex h-9 items-center rounded-md border border-input bg-muted/40 px-2 text-xs font-semibold">Hisoblangan: Farq</div> : <Picker value={column.column} onChange={(name) => patchDrill({ groups: (drill.groups ?? []).map((entry, index) => index === groupIndex ? { ...entry, columns: entry.columns.map((value, valueIndex) => valueIndex === columnIndex ? { ...value, column: name } : value) } : entry) })} options={columnOptions(drill.sheet ?? t.sheet, true)} />}
                            </div>
                            {column.calculation === "difference" && <>
                              <div className="min-w-[140px] flex-1"><Picker value={column.plan_column ?? ""} onChange={(plan_column) => patchDrill({ groups: (drill.groups ?? []).map((entry, index) => index === groupIndex ? { ...entry, columns: entry.columns.map((value, valueIndex) => valueIndex === columnIndex ? { ...value, plan_column } : value) } : entry) })} options={columnOptions(drill.sheet ?? t.sheet, true)} /></div>
                              <div className="min-w-[140px] flex-1"><Picker value={column.fact_column ?? ""} onChange={(fact_column) => patchDrill({ groups: (drill.groups ?? []).map((entry, index) => index === groupIndex ? { ...entry, columns: entry.columns.map((value, valueIndex) => valueIndex === columnIndex ? { ...value, fact_column } : value) } : entry) })} options={columnOptions(drill.sheet ?? t.sheet, true)} /></div>
                            </>}
                            <Input className="h-9 min-w-[110px] flex-1 text-xs" value={column.label ?? ""} placeholder="Reja / Amalda / Foizda" onChange={(event) => patchDrill({ groups: (drill.groups ?? []).map((entry, index) => index === groupIndex ? { ...entry, columns: entry.columns.map((value, valueIndex) => valueIndex === columnIndex ? { ...value, label: event.target.value } : value) } : entry) })} />
                            <Input className="h-9 w-24 text-xs" value={column.unit ?? ""} placeholder="Birlik" onChange={(event) => patchDrill({ groups: (drill.groups ?? []).map((entry, index) => index === groupIndex ? { ...entry, columns: entry.columns.map((value, valueIndex) => valueIndex === columnIndex ? { ...value, unit: event.target.value } : value) } : entry) })} />
                            <Button type="button" size="icon" variant="ghost" className="h-8 w-8 text-destructive" aria-label="Guruh ustunini olib tashlash" onClick={() => patchDrill({ groups: (drill.groups ?? []).map((entry, index) => index === groupIndex ? { ...entry, columns: entry.columns.filter((_, valueIndex) => valueIndex !== columnIndex) } : entry) })}><MSIcon name="close" className="h-3.5 w-3.5" /></Button>
                          </div>
                        ))}
                        <Button type="button" size="sm" variant="ghost" className="h-7 px-2 text-xs" disabled={group.columns.length >= 5} onClick={() => {
                          const used = new Set(group.columns.map((column) => column.column));
                          const option = columnOptions(drill.sheet ?? t.sheet, true).find((item) => !used.has(item.value));
                          if (option) patchDrill({ groups: (drill.groups ?? []).map((entry, index) => index === groupIndex ? { ...entry, columns: [...entry.columns, { column: option.value, label: "", unit: "", decimal_places: null }] } : entry) });
                        }}><MSIcon name="add" className="mr-1 h-3.5 w-3.5" />Qiymat ustuni</Button>
                        <Button type="button" size="sm" variant="ghost" className="ml-1 h-7 px-2 text-xs" disabled={group.columns.length >= 5 || group.columns.some((column) => column.calculation === "difference")} onClick={() => {
                          const numeric = columnOptions(drill.sheet ?? t.sheet, true).map((option) => option.value);
                          const plan = group.columns.find((column) => /reja|режа|plan|prognoz/i.test(`${column.label ?? ""} ${column.column}`))?.column ?? numeric[0] ?? "";
                          const fact = group.columns.find((column) => /amalda|амалда|fakt|fact|факт/i.test(`${column.label ?? ""} ${column.column}`))?.column ?? numeric.find((column) => column !== plan) ?? plan;
                          if (plan && fact) patchDrill({ groups: (drill.groups ?? []).map((entry, index) => index === groupIndex ? { ...entry, columns: [...entry.columns, { column: TABLE_DIFFERENCE_COLUMN, calculation: "difference", plan_column: plan, fact_column: fact, label: "Farq", unit: "", decimal_places: null }] } : entry) });
                        }}><MSIcon name="difference" className="mr-1 h-3.5 w-3.5" />Farq ustuni</Button>
                      </div>
                    ))}
                    <p className="text-[10px] text-muted-foreground">Har bir soha bitta ochiladigan ichki qator bo‘ladi. Uning Reja, Amalda va Foizda ustunlarini shu yerdan tanlang.</p>
                  </div>
                </Field>
              )}
              <RowScopeFields value={drill} rowCount={drillSheet?.row_count} onChange={(value) => patchDrill(value)} />
            </div>
          )}
        </div>
      </Field>
    </div>
    );
  }

  function tableForm(i: number) {
    const table = current.tables[i];
    if (!table) return null;
    return tableFields(table, (value) => patch("tables", i, value));
  }


  /** «notes» blokining formasi — blokning AYNAN ostida chiziladi. */
  function noteForm(i: number) {
    const n = current.notes[i];
    if (!n) return null;
    return (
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
    );
  }

  /** Blok turi → ikonka va o'zbekcha nomi (tahrirlash panelining sarlavhasi). */
  const BLOCK_META: Record<
    ReportBlockKind,
    { icon: string; label: string; form: (i: number) => React.ReactNode }
  > = {
    banners: { icon: "view_agenda", label: "Davr banneri", form: bannerForm },
    kpis: { icon: "donut_small", label: "Ko'rsatkich", form: kpiForm },
    charts: { icon: "bar_chart", label: "Diagramma", form: chartForm },
    highlights: { icon: "leaderboard", label: "Reyting", form: highlightForm },
    tables: { icon: "table_chart", label: "Mini jadval", form: tableForm },
    notes: { icon: "sticky_note_2", label: "Izoh", form: noteForm },
  };

  /**
   * Blokning ostidagi tahrirlash qatori.
   *
   * Yopiq holatda — bitta ingichka panel (tahrirlash / ko'chirish / o'chirish),
   * ochilganda esa AYNAN shu blokning formasi shu yerda ochiladi. Ilgari
   * formalar sahifaning pastida turardi va foydalanuvchi kartochka bilan
   * forma o'rtasida scroll qilib yurishga majbur edi.
   */
  function blockEditor(kind: ReportBlockKind, index: number) {
    const meta = BLOCK_META[kind];
    const total = current[kind].length;
    const open = openBlock?.kind === kind && openBlock.index === index;
    if (index >= total) return null;
    const dragged = dragging?.kind === kind && dragging.index === index;
    const dropTarget = !!dragging && dragging.kind === kind && !dragged;
    return (
      <div
        // Tashlash zonasi butun panel: kichkina tutqichga aniq tushirishga
        // majburlash sudrashni asabiy qiladi.
        onDragOver={(e) => {
          if (dropTarget) e.preventDefault();
        }}
        onDrop={(e) => {
          if (!dropTarget) return;
          e.preventDefault();
          reorder(kind, dragging.index, index);
          setDragging(null);
        }}
        className={cn(
          "rounded-[12px] border transition-all",
          open ? "border-[#4F6BED]/50 bg-[#4F6BED]/[0.04]" : "border-border/60 bg-muted/20",
          dragged && "opacity-40",
          dropTarget && "border-[#4F6BED] border-dashed bg-[#4F6BED]/[0.06]",
        )}
      >
        <div className="flex items-center gap-1 px-2 py-1.5">
          {/* Sudrash tutqichi — faqat shu joydan ushlanadi, aks holda forma
              ichidagi matnni belgilash ham sudrashni boshlab yuborardi. */}
          <span
            draggable={total > 1}
            onDragStart={(e) => {
              setDragging({ kind, index });
              e.dataTransfer.effectAllowed = "move";
            }}
            onDragEnd={() => setDragging(null)}
            title={total > 1 ? "Ushlab tartibini o'zgartiring" : undefined}
            aria-label="Tartibini o'zgartirish"
            className={cn(
              "flex h-6 w-5 items-center justify-center rounded text-muted-foreground",
              total > 1 ? "cursor-grab active:cursor-grabbing hover:bg-muted" : "opacity-30",
            )}
          >
            <MSIcon name="drag_indicator" className="h-4 w-4" />
          </span>
          <MSIcon name={meta.icon} className="h-3.5 w-3.5 text-muted-foreground" />
          <span className="text-[11px] font-semibold text-muted-foreground">
            {meta.label} #{index + 1}
          </span>
          <div className="ml-auto flex items-center gap-0.5">
            <Button
              type="button"
              size="sm"
              variant={open ? "default" : "ghost"}
              className="h-7 px-2 text-[11px]"
              onClick={() => setOpenBlock(open ? null : { kind, index })}
            >
              <MSIcon name={open ? "expand_less" : "edit"} className="mr-1 h-3.5 w-3.5" />
              {open ? "Yopish" : "Tahrirlash"}
            </Button>
            <Button
              type="button"
              size="icon"
              variant="ghost"
              className="h-7 w-7"
              aria-label="Yuqoriga"
              disabled={index === 0}
              onClick={() => {
                // Ochiq forma blok bilan BIRGA ko'chadi — aks holda u
                // qo'shni blokning formasiga aylanib qolardi.
                if (open) setOpenBlock({ kind, index: index - 1 });
                move(kind, index, -1);
              }}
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
              onClick={() => {
                if (open) setOpenBlock({ kind, index: index + 1 });
                move(kind, index, 1);
              }}
            >
              <MSIcon name="arrow_downward" className="h-3.5 w-3.5" />
            </Button>
            <Button
              type="button"
              size="icon"
              variant="ghost"
              className="h-7 w-7 text-destructive"
              aria-label="O'chirish"
              onClick={() => {
                setOpenBlock(null);
                removeAt(kind, index);
              }}
            >
              <MSIcon name="delete" className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
        {open && (
          <div className="space-y-2.5 border-t px-2.5 py-2.5">
            {/* Shu elementning O'Z promti — u faqat shu blokni qayta yozadi,
                qolganlariga tegmaydi. Qo'lda sozlashdan tezroq yo'l. */}
            {askBlockAi && (
              <div className="space-y-1.5 rounded-[10px] border border-dashed border-[#4F6BED]/40 bg-[#4F6BED]/[0.05] p-2">
                <div className="flex items-center gap-1.5">
                  <MSIcon name="auto_awesome" className="h-3.5 w-3.5 text-[#4F6BED]" />
                  <span className="text-[11px] font-semibold text-[#4F6BED]">
                    Shu elementni AI bilan o&apos;zgartirish
                  </span>
                </div>
                <Textarea
                  rows={2}
                  className="text-xs"
                  value={blockPrompt[`${kind}:${index}`] ?? ""}
                  disabled={blockBusy !== null || busy !== null}
                  placeholder={`Masalan: ${
                    kind === "charts"
                      ? "buni gorizontal ustunli qilib, faqat 10 ta hududni ko'rsat"
                      : kind === "tables"
                        ? "ustunlarni Tuman, Reja, Amalda qilib almashtir va amalda bo'yicha tartibla"
                        : "sarlavhani qisqartir va boshqa ustundan hisobla"
                  }`}
                  onChange={(e) =>
                    setBlockPrompt((prev) => ({
                      ...prev,
                      [`${kind}:${index}`]: e.target.value,
                    }))
                  }
                />
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    className="h-7 px-2 text-xs"
                    disabled={
                      !(blockPrompt[`${kind}:${index}`] ?? "").trim() ||
                      blockBusy !== null ||
                      busy !== null
                    }
                    onClick={() => void askBlock(kind, index)}
                  >
                    {blockBusy === `${kind}:${index}`
                      ? "Qayta yozilmoqda..."
                      : "Qayta yozdirish"}
                  </Button>
                  <span className="text-[10px] text-muted-foreground">
                    Faqat shu element o&apos;zgaradi — qolgan bloklar joyida qoladi.
                  </span>
                </div>
              </div>
            )}
            {meta.form(index)}
          </div>
        )}
      </div>
    );
  }

  /** Ta'rifda bor, lekin hisoblangan dashboardda YO'Q bloklar.
   *
   *  Bunday blok bo'lishi mumkin: hozirgina qo'shilgan (hali hisoblanmagan)
   *  yoki jadvaldan hech narsa chiqmagan. Ular preview ostida chiqa olmaydi,
   *  shuning uchun alohida ro'yxatda beriladi — aks holda tahrirlab ham,
   *  o'chirib ham bo'lmasdi. */
  const orphanBlocks = (
    ["banners", "kpis", "notes", "tables", "charts", "highlights"] as ReportBlockKind[]
  ).flatMap((kind) => {
    const shown = new Set(
      ((preview?.[kind] ?? []) as { index?: number }[]).map((b, i) => b.index ?? i),
    );
    return current[kind]
      .map((_, i) => i)
      .filter((i) => !shown.has(i))
      .map((i) => ({ kind, index: i }));
  });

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
          {/* Har bir blokning formasi AYNAN o'sha blok ostida ochiladi —
              tahrirlash uchun sahifaning pastiga tushish kerak emas. */}
          {preview && (
            <ReportDashboard
              data={preview}
              renderBlockEditor={blockEditor}
              isBlockOpen={(kind, index) =>
                openBlock?.kind === kind && openBlock.index === index
              }
            />
          )}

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

          {orphanBlocks.length > 0 && (
            <div className="space-y-2">
              <Label className="text-xs">
                Hali hisoblanmagan / dashboardda ko&apos;rinmayotgan elementlar
              </Label>
              {orphanBlocks.map(({ kind, index }) => (
                <div key={`${kind}-${index}`}>{blockEditor(kind, index)}</div>
              ))}
            </div>
          )}

          <p className="text-[11px] text-muted-foreground">
            Har bir blokning ostidagi <b>Tahrirlash</b> tugmasi o&apos;sha
            blokning formasini shu yerda ochadi. Tahrirlagandan keyin{" "}
            <b>Qayta hisoblash</b> tugmasi natijani shu yerda ko&apos;rsatadi. Saqlangan ko&apos;rinish keyin o&apos;zgarmaydi:
            xodim har safar yangi fayl yuklaganda aynan shu elementlar yangi
            raqamlar bilan qayta hisoblanadi.
          </p>
        </>
      )}
    </div>
  );
}
