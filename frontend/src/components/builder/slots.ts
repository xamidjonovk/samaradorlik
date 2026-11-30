/** Element shapes and slot colours for the manual builder. */
import type {
  CellSpec, FilterOp, RankingElement, SlotGridElement, SpecSlot, TableColumn,
  TableElement, TicketElement,
} from "@/shared/types/grid";
import { refRowCount } from "./gridRef";

export type ElementKind =
  | "banner" | "banner_table" | "table_best" | "table_worst" | "ticket" | "ranking";

/** Uzbek Latin, matching the names these elements have always had. */
export const ELEMENT_LABELS: Record<ElementKind, string> = {
  banner: "Banner",
  banner_table: "Banner uchun jadval",
  table_best: "Mini jadval (yashil)",
  table_worst: "Mini jadval (qizil)",
  ticket: "Ko'rsatkich",
  ranking: "Eng yaxshi/past",
};

export const ELEMENT_HINTS: Record<ElementKind, string> = {
  banner: "Ustun va qator soni tanlanadi, har bir maydonga bitta qiymat",
  banner_table: "Banner ostidagi jadval — ustunlar va amallar",
  table_best: "Yashil jadval: ustun nomlari yoziladi, qatorlar amaldan chiqadi",
  table_worst: "Qizil jadval: ustun nomlari yoziladi, qatorlar amaldan chiqadi",
  ticket: "Bitta qiymat — o'lcham tanlanmaydi",
  ranking: "Nomlar va qiymatlar oralig'i, reyting",
};

/**
 * Slot colours.
 *
 * Each slot gets its own so the circle above it and the range it painted in
 * the grid read as the same thing. A 4-row banner reaches a couple of dozen
 * slots, so these are picked to stay distinguishable at that count and to
 * carry white text — the grid paints the range and writes the value on top.
 */
export const SLOT_COLORS = [
  "#4F6BED", "#10B981", "#F59E0B", "#F43F5E", "#A855F7", "#06B6D4",
  "#EC4899", "#84CC16", "#F97316", "#6366F1", "#14B8A6", "#EF4444",
  "#8B5CF6", "#22C55E", "#EAB308", "#0EA5E9",
];

export const slotColor = (index: number) => SLOT_COLORS[index % SLOT_COLORS.length];

/** Which actions a position accepts.
 *
 *  A slot holds ONE number, so a ranking cannot go in it — it returns a list.
 *  That is what the Eng yaxshi/past element is for, and the picker says so
 *  rather than greying a button with no explanation. */
/** Offered as datalist hints. Free text either way — these are just the ones
 *  that come up, and the two with a scale word are the ones worth showing
 *  because they change the rendered number. */
export const UNIT_HINTS = [
  "so'm", "ming so'm", "mln so'm", "mlrd so'm", "%", "dona", "ta", "kg", "tonna", "gektar",
];

export const SLOT_ACTIONS = [
  { value: "cell", label: "Katakdagi qiymat", forRange: false },
  { value: "min", label: "Eng past ko'rsatkich", forRange: true },
  { value: "max", label: "Eng yuqori ko'rsatkich", forRange: true },
  { value: "avg", label: "O'rtacha arifmetik", forRange: true },
] as const;

export const RANK_ACTIONS = [
  { value: "bottom", label: "Eng past ko'rsatkichlar reytingi" },
  { value: "top", label: "Eng yuqori ko'rsatkichlar reytingi" },
] as const;

/**
 * What a TABLE COLUMN can do with its range, and how many rows each answer
 * produces. The row count is shown next to every action because it is the
 * thing the user is really choosing — the table's height is never typed.
 */
export const TABLE_ACTIONS = [
  { value: "list", label: "Butun oraliq", rows: "oraliqdagi qatorlar soni", forRange: true },
  { value: "filter", label: "Filtr", rows: "shartga mos qatorlar", forRange: true },
  { value: "top", label: "Eng yuqori N ta", rows: "N qator", forRange: true },
  { value: "bottom", label: "Eng past N ta", rows: "N qator", forRange: true },
  { value: "avg", label: "O'rtacha arifmetik", rows: "1 qator", forRange: true },
  { value: "max", label: "Eng yuqori ko'rsatkich", rows: "1 qator", forRange: true },
  { value: "min", label: "Eng past ko'rsatkich", rows: "1 qator", forRange: true },
  { value: "cell", label: "Katakdagi qiymat", rows: "1 qator", forRange: false },
] as const;

export const FILTER_OPS: { value: FilterOp; label: string }[] = [
  { value: "gt", label: "dan katta bo'lsa" },
  { value: "lt", label: "dan kichik bo'lsa" },
  { value: "eq", label: "ga teng bo'lsa" },
];

export const RANKING_ACTIONS = ["top", "bottom"] as const;

/** Actions that decide WHICH ROWS survive rather than merely reading them.
 *  A table may hold at most one — see tableProblem. */
export const isRowSelecting = (action: string): boolean =>
  action === "top" || action === "bottom" || action === "filter";

/** Mirror the backend's bounds so the editor cannot build what spec.py
 *  rejects. MAX_GRID_* are a sanity bound and nothing more — a typed 500 would
 *  build 250 000 slot editors and hang the browser before anyone saw it. */
export const MAX_TABLE_COLS = 8;
export const MAX_GRID_COLS = 12;
export const MAX_GRID_ROWS = 24;

/** How many rows this column will produce — the same arithmetic compute does.
 *  A filter's count depends on the data, so it is computed in TableEditor
 *  where the workbook is at hand; here it falls back to the range height. */
export const columnRowCount = (source: TableColumn["source"]): number => {
  if (source.action === "top" || source.action === "bottom") return source.limit ?? 0;
  if (source.action === "list" || source.action === "filter") {
    return refRowCount(source.sheet, source.ref);
  }
  return source.ref ? 1 : 0;
};

export const emptySlot = (index: number): SpecSlot => ({
  label: { mode: "text", text: "" },
  value: { sheet: "", ref: "", action: "min" },
  color: slotColor(index),
  unit: "",
});

export const newSlotGrid = (cols: number, rows: number): SlotGridElement => ({
  title: "",
  cols,
  rows,
  slots: Array.from({ length: cols * rows }, (_, i) => emptySlot(i)),
});

export const newTableColumn = (index: number): TableColumn => ({
  label: "",
  source: { sheet: "", ref: "", action: "list" },
  color: slotColor(index),
  unit: "",
});

export const newTable = (cols: number, direction: "best" | "worst"): TableElement => ({
  title: "",
  direction,
  columns: Array.from({ length: cols }, (_, i) => newTableColumn(i)),
});

export const newTicket = (): TicketElement => ({ title: "", slot: emptySlot(0) });

export const newRanking = (): RankingElement => ({
  title: "",
  names: { sheet: "", ref: "", action: "list" },
  values: { sheet: "", ref: "", action: "bottom", limit: 3 },
  direction: "worst",
  limit: 3,
  color: slotColor(0),
  unit: "",
});

/** A slot is only usable when it has BOTH a label and a datum. The asymmetry
 *  is the point: a heading is the user's words, a number is the file's. */
export const slotComplete = (slot: SpecSlot): boolean => {
  const hasValue = Boolean(slot.value.sheet && slot.value.ref);
  const hasLabel = slot.label.mode === "text"
    ? Boolean(slot.label.text.trim())
    : Boolean(slot.label.source.sheet && slot.label.source.ref);
  return hasValue && hasLabel;
};

/** A column is usable once it is named and pointed at a range. */
export const columnComplete = (column: TableColumn): boolean =>
  Boolean(column.label.trim() && column.source.sheet && column.source.ref);

/**
 * The two rules that keep a ranking column from pairing one file row's name
 * with another file row's figure. Mirrors backend _validate_table, so the
 * editor can say it before a save is attempted rather than after.
 */
export const tableProblem = (table: TableElement): string | null => {
  const drivers = table.columns.filter((c) => isRowSelecting(c.source.action));
  if (drivers.length > 1) {
    return "Bitta jadvalda faqat bitta qator tanlovchi ustun (reyting yoki "
      + "filtr) bo'lishi mumkin — har biri o'z qatorlar to'plamini talab qiladi";
  }
  if (drivers.length === 1) {
    const driver = drivers[0];
    const height = (c: TableColumn) => refRowCount(c.source.sheet, c.source.ref);
    const want = height(driver);
    for (const column of table.columns) {
      if (column.source.action !== "list" || !column.source.ref) continue;
      if (height(column) !== want) {
        return `«${column.label || "?"}» ustunida ${height(column)} qator, qator `
          + `tanlovchi ustun «${driver.label || "?"}» esa ${want} qatordan tanlaydi. `
          + "Qatorlar o'rni bo'yicha juftlanadi, shuning uchun oraliqlar teng "
          + "bo'lishi kerak";
      }
    }
  }
  for (const column of table.columns) {
    if (column.source.action !== "filter") continue;
    if (!column.source.op) return `«${column.label || "?"}»: filtr shartini tanlang`;
    if (!String(column.source.operand ?? "").trim()) {
      return `«${column.label || "?"}»: filtr qiymatini kiriting`;
    }
  }
  return null;
};

export const specIsEmpty = (spec: CellSpec): boolean =>
  !spec.banners.length && !spec.kpis.length && !spec.tables.length && !spec.highlights.length;
