"use client";

/**
 * A Mini jadval: a list of COLUMNS.
 *
 * The user names each column and gives it one range and one action. Nobody is
 * asked how many rows the table has, because the action already answers it —
 * an aggregate is one row, a top-N is N rows, a whole range is as many rows as
 * were dragged. The count is shown next to every column so the answer is
 * visible while it is being chosen, not after saving.
 *
 * A RANKING COLUMN DECIDES THE ORDER of the whole table: it picks which rows
 * of the file survive, and the other columns are read at those same positions,
 * so a name and a figure on one line always come from one line of the sheet.
 * That is why only one ranking column is allowed and why a whole-range column
 * must then span the same number of rows — tableProblem() says so here, in the
 * editor, rather than letting the save come back rejected.
 */
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { MSIcon } from "@/components/ui/ms-icon";
import { cn } from "@/lib/utils";
import type {
  FilterOp, GridWorkbook, SourceAction, TableColumn, TableElement,
} from "@/shared/types/grid";
import { formatUzValue } from "@/lib/numberFormat";
import {
  colLetter, numbersOfRef, rangesRef, refToRanges, rowsOfRef, toNumber,
} from "./gridRef";
import {
  FILTER_OPS, MAX_TABLE_COLS, newTableColumn, TABLE_ACTIONS, tableProblem,
  UNIT_HINTS,
} from "./slots";

/** The values this column will put on screen. Mirrors backend _column_cells.
 *
 *  It is the only honest way to show a row count for a filter: how many rows
 *  pass is a property of the data, not of the range. */
export function previewColumn(
  workbook: GridWorkbook, source: TableColumn["source"],
): (string | number)[] {
  const sheet = workbook.sheets.find((s) => s.name === source.sheet);
  if (!sheet || !refToRanges(sheet.name, source.ref).length) return [];

  if (source.action === "list") {
    return rowsOfRef(sheet, source.ref).map((v) => (v === null ? "" : (v as string | number)));
  }

  if (source.action === "filter") {
    const target = toNumber(source.operand ?? "");
    const wanted = String(source.operand ?? "").trim().toLowerCase();
    return rowsOfRef(sheet, source.ref)
      .filter((raw) => {
        if (raw === null) return false;
        const n = toNumber(raw);
        if (source.op === "eq") {
          return n !== null && target !== null
            ? n === target
            : String(raw).trim().toLowerCase() === wanted;
        }
        // A cell that is not a number has no "greater than" — skipped, never
        // read as zero, which would quietly pass or fail the test.
        if (n === null || target === null) return false;
        return source.op === "gt" ? n > target : n < target;
      })
      .map((v) => v as string | number);
  }

  const numbers = numbersOfRef(sheet, source.ref);
  if (source.action === "top" || source.action === "bottom") {
    const sorted = [...numbers].sort((a, b) => (source.action === "top" ? b - a : a - b));
    return sorted.slice(0, source.limit ?? 0);
  }
  if (source.action === "cell") {
    const first = refToRanges(sheet.name, source.ref)[0];
    const v = first ? sheet.values[first.r1 - 1]?.[first.c1 - 1] : null;
    return v === null || v === undefined ? [] : [v as string | number];
  }
  // An empty range yields nothing, never 0 — the same rule as the backend, so
  // the preview cannot promise a figure the result will refuse to render.
  if (!numbers.length) return [];
  if (source.action === "min") return [Math.min(...numbers)];
  if (source.action === "max") return [Math.max(...numbers)];
  if (source.action === "avg") return [numbers.reduce((a, b) => a + b, 0) / numbers.length];
  return [];
}

/** Mirrors ReportDashboard.TableBlock: `best` is green and rising, `worst`
 *  is red and falling. Nothing else about the two differs. */
const DIRECTIONS = [
  { value: "best", label: "O'sish (yashil)", icon: "trending_up", accent: "#10B981" },
  { value: "worst", label: "Pasayish (qizil)", icon: "trending_down", accent: "#F43F5E" },
] as const;

type Props = {
  table: TableElement;
  workbook: GridWorkbook;
  /** Which column is waiting for a click in the grid. */
  armedColumn: number | null;
  onArm: (index: number | null) => void;
  onChange: (next: TableElement) => void;
  onRemove: () => void;
  /** "Mini jadval" / "Banner uchun jadval" — the element type, not its colour:
   *  the colour is now chosen inside this editor and can change. */
  kindLabel: string;
  /** Folded away once it is filled in. A view preference, not part of the
   *  spec — the definition does not change because someone tidied the page. */
  collapsed?: boolean;
  onToggleCollapse?: () => void;
};

export function TableEditor({
  table, workbook, armedColumn, onArm, onChange, onRemove, kindLabel,
  collapsed = false, onToggleCollapse,
}: Props) {
  const problem = tableProblem(table);
  const filled = table.columns.filter((c) => c.label.trim() && c.source.ref).length;

  /**
   * Columns that produce a LIST of rows, and how many each will produce.
   *
   * An aggregate is left out on purpose: it deliberately gives one row beside
   * a long column, and warning about that every time would be noise. These
   * are the ones meant to line up row for row, so when they disagree the
   * table comes out with holes — which is what happened on Jamshid's screen,
   * and the only place to say so is here, before it is saved.
   */
  const listColumns = table.columns
    .filter((c) => c.source.ref
      && ["list", "filter", "top", "bottom"].includes(c.source.action))
    .map((c) => ({ label: c.label, n: previewColumn(workbook, c.source).length }));
  const ragged = listColumns.length > 1
    && new Set(listColumns.map((c) => c.n)).size > 1;

  const patch = (index: number, column: TableColumn) => {
    const columns = table.columns.map((c, i) => (i === index ? column : c));
    onChange({ ...table, columns });
  };

  const addColumn = () => {
    if (table.columns.length >= MAX_TABLE_COLS) return;
    onChange({ ...table, columns: [...table.columns, newTableColumn(table.columns.length)] });
  };

  const removeColumn = (index: number) => {
    onChange({ ...table, columns: table.columns.filter((_, i) => i !== index) });
    onArm(null);
  };

  return (
    <div className="rounded-[12px] border p-3 space-y-2">
      <div className="flex items-center gap-2">
        {onToggleCollapse && (
          <Button
            type="button" size="sm" variant="ghost" className="h-7 px-1"
            onClick={onToggleCollapse}
            title={collapsed ? "Ochish" : "Yig'ish"}
          >
            <MSIcon
              name="expand_more"
              className={cn("h-4 w-4 transition-transform", collapsed && "-rotate-90")}
            />
          </Button>
        )}
        <Input
          className="h-7 flex-1 text-xs"
          placeholder="Jadval sarlavhasi"
          value={table.title}
          onChange={(e) => onChange({ ...table, title: e.target.value })}
        />
        <Button type="button" size="sm" variant="ghost" className="h-7 px-1.5" onClick={onRemove}>
          <MSIcon name="delete" className="h-3.5 w-3.5" />
        </Button>
      </div>

      {/* Folded: enough to recognise the element without opening it, and the
          problem stays visible — a warning hidden inside a collapsed block is
          a warning nobody reads. */}
      {collapsed && (
        <>
          <div className="text-[10px] text-muted-foreground">
            {kindLabel} · {table.columns.length} ustun
            {filled < table.columns.length && ` · ${filled} tasi to'ldirilgan`}
            {" · "}
            {table.direction === "worst" ? "qizil" : "yashil"}
          </div>
          {problem && (
            <div className="rounded-[8px] bg-destructive/10 px-2 py-1.5 text-[11px] text-destructive">
              {problem}
            </div>
          )}
          {ragged && !problem && (
            <div className="rounded-[8px] bg-amber-50 px-2 py-1.5 text-[11px] text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
              Ustunlar uzunligi har xil — jadvalda bo&apos;sh kataklar bo&apos;ladi.
              Ochib, kataklarni Ctrl bilan tenglashtiring.
            </div>
          )}
        </>
      )}

      {!collapsed && (<>

      {/* The look, chosen here rather than fixed by whichever button added the
          element: a table added as green and then found to be about falling
          figures should not have to be rebuilt. It is also the ONLY way a
          banner's own table can be made red — that one is not added from the
          element strip, so it has no colour to be picked at birth. */}
      <div className="flex flex-wrap items-center gap-1">
        {DIRECTIONS.map((d) => (
          <Button
            key={d.value}
            type="button" size="sm"
            variant={table.direction === d.value ? "default" : "secondary"}
            className="h-7 px-2 text-[11px]"
            style={
              table.direction === d.value
                ? { background: d.accent, borderColor: d.accent, color: "#fff" }
                : undefined
            }
            onClick={() => onChange({ ...table, direction: d.value })}
          >
            <MSIcon name={d.icon} className="mr-1 h-3.5 w-3.5" />
            {d.label}
          </Button>
        ))}
      </div>

      <div className="text-[10px] text-muted-foreground">
        {kindLabel} — ustun nomini yozing va oraliq bilan amalni tanlang.
        Qatorlar soni amaldan kelib chiqadi.
      </div>

      {table.columns.map((column, i) => {
        const isRanking = column.source.action === "top" || column.source.action === "bottom";
        const isFilter = column.source.action === "filter";
        const parts = refToRanges(column.source.sheet, column.source.ref);
        // One part covering one cell. A union of two cells is NOT a single
        // cell: it has a minimum and a mean, and `cell` would drop one.
        const single = parts.length === 1
          && parts[0].r1 === parts[0].r2 && parts[0].c1 === parts[0].c2;
        const actions = TABLE_ACTIONS.filter((a) => a.forRange !== single);
        const preview = previewColumn(workbook, column.source);
        // Asked of the PREVIEW, not of the range: how many rows a filter keeps
        // is a property of the data.
        const rows = preview.length;

        return (
          <div
            key={i}
            className={cn("rounded-[10px] border p-2 space-y-1.5", armedColumn === i && "ring-2 ring-offset-1")}
            style={
              armedColumn === i
                ? { borderColor: column.color, boxShadow: `0 0 0 2px ${column.color}33` }
                : undefined
            }
          >
            <div className="flex items-center gap-1.5">
              <span
                className="inline-block h-3 w-3 shrink-0 rounded-full"
                style={{ background: column.color }}
                aria-hidden
              />
              <Input
                className="h-7 flex-1 text-xs"
                placeholder={`${i + 1}-ustun nomi`}
                value={column.label}
                onChange={(e) => patch(i, { ...column, label: e.target.value })}
              />
              {table.columns.length > 1 && (
                <Button
                  type="button" size="sm" variant="ghost" className="h-7 px-1.5"
                  onClick={() => removeColumn(i)}
                  title="Ustunni o'chirish"
                >
                  <MSIcon name="close" className="h-3.5 w-3.5" />
                </Button>
              )}
            </div>

            <Button
              type="button" size="sm"
              variant={armedColumn === i ? "default" : "secondary"}
              className="h-7 w-full justify-start px-2 text-[11px]"
              onClick={() => onArm(armedColumn === i ? null : i)}
            >
              <MSIcon name="ads_click" className="mr-1 h-3.5 w-3.5" />
              <span className="truncate">
                {column.source.ref
                  ? `${column.source.sheet}!${column.source.ref}`
                  : "Jadvaldan oraliqni tanlang"}
              </span>
            </Button>

            {armedColumn === i && (
              <div className="rounded-[6px] bg-[#4F6BED]/10 px-2 py-1 text-[10px] text-[#4F6BED]">
                Jadvaldan tanlang. <b>Ctrl</b> bosib turib qo&apos;shimcha katak
                yoki oraliq qo&apos;shiladi, <b>Shift</b> bilan bosilsa oxirgi
                katakkacha tanlanadi.
              </div>
            )}

            {/* Every part listed, each removable. A union is easy to build by
                mistake — one stray Ctrl+click — and "B5,B7,B11,C2" in a button
                is not something anyone can audit at a glance. */}
            {parts.length > 1 && (
              <div className="flex flex-wrap gap-1">
                {parts.map((part) => {
                  const text = part.r1 === part.r2 && part.c1 === part.c2
                    ? colLetter(part.c1) + part.r1
                    : `${colLetter(part.c1)}${part.r1}:${colLetter(part.c2)}${part.r2}`;
                  return (
                    <button
                      key={text}
                      type="button"
                      className="flex items-center gap-0.5 rounded-[6px] border px-1.5 py-0.5 text-[10px] hover:bg-muted"
                      onClick={() => patch(i, {
                        ...column,
                        source: {
                          ...column.source,
                          ref: rangesRef(parts.filter((q) => q !== part)),
                        },
                      })}
                      title="Bu bo'lakni olib tashlash"
                    >
                      {text}
                      <MSIcon name="close" className="h-3 w-3" />
                    </button>
                  );
                })}
              </div>
            )}

            {column.source.ref && (
              <div className="flex items-center gap-1.5">
                <select
                  className="h-7 min-w-0 flex-1 rounded-[6px] border bg-background px-1 text-[11px]"
                  value={column.source.action}
                  onChange={(e) => {
                    const action = e.target.value as SourceAction;
                    const limit = action === "top" || action === "bottom"
                      ? (column.source.limit ?? 3)
                      : undefined;
                    patch(i, {
                      ...column,
                      source: {
                        ...column.source, action,
                        ...(limit ? { limit } : {}),
                        ...(action === "filter"
                          ? { op: column.source.op ?? "gt", operand: column.source.operand ?? "" }
                          : {}),
                      },
                    });
                  }}
                >
                  {actions.map((a) => (
                    <option key={a.value} value={a.value}>{a.label}</option>
                  ))}
                </select>
                {isRanking && (
                  <Input
                    className="h-7 w-14 text-xs" type="number" min={2} max={20}
                    value={column.source.limit ?? 3}
                    onChange={(e) => {
                      const n = Math.max(2, Math.min(20, Number(e.target.value) || 2));
                      patch(i, { ...column, source: { ...column.source, limit: n } });
                    }}
                  />
                )}
              </div>
            )}

            {/* A filter picks WHICH ROWS survive, exactly as a ranking does —
                so the other columns are read at those same positions and a
                name never ends up beside somebody else's figure. */}
            {isFilter && (
              <div className="flex items-center gap-1.5">
                <Input
                  className="h-7 min-w-0 flex-1 text-xs"
                  placeholder="Qiymat"
                  value={column.source.operand ?? ""}
                  onChange={(e) => patch(i, {
                    ...column,
                    source: { ...column.source, operand: e.target.value },
                  })}
                />
                <select
                  className="h-7 min-w-0 flex-1 rounded-[6px] border bg-background px-1 text-[11px]"
                  value={column.source.op ?? "gt"}
                  onChange={(e) => patch(i, {
                    ...column,
                    source: { ...column.source, op: e.target.value as FilterOp },
                  })}
                >
                  {FILTER_OPS.map((o) => (
                    <option key={o.value} value={o.value}>{o.label}</option>
                  ))}
                </select>
              </div>
            )}

            {/* One unit for the whole column — a column is one kind of figure.
                Shown in the sample below, because a scale word ("mlrd so'm")
                divides every value in it by a billion. */}
            <Input
              className="h-7 text-xs"
              placeholder="Birlik (ixtiyoriy)"
              list="builder-unit-hints"
              value={column.unit ?? ""}
              onChange={(e) => patch(i, { ...column, unit: e.target.value })}
            />

            {column.source.ref && (
              <div className="flex items-center justify-between gap-2 text-[10px]">
                <span className="shrink-0 text-muted-foreground">{rows} qator</span>
                <span className="truncate text-right tabular-nums">
                  {preview.length === 0
                    ? <span className="text-muted-foreground">—</span>
                    : preview.slice(0, 3).map((v) =>
                        typeof v === "number"
                          ? formatUzValue(v, column.unit, 1)
                          : String(v)).join(" · ")}
                  {preview.length > 3 && " …"}
                </span>
              </div>
            )}
          </div>
        );
      })}

      {/* The table's real height, stated once. Columns disagree freely — the
          table is as long as its longest one and the short ones simply stop,
          because a blank cell is a cell nobody filled while a repeated value
          would be a figure the file never gave. */}
      {table.columns.some((c) => c.source.ref) && !problem && (
        <div className="text-[10px] text-muted-foreground">
          Jadval{" "}
          <span className="font-medium text-foreground">
            {Math.max(
              ...table.columns.map((c) => previewColumn(workbook, c.source).length),
              0,
            )} qator
          </span>{" "}
          bo&apos;ladi
        </div>
      )}

      {problem && (
        <div className="rounded-[8px] bg-destructive/10 px-2 py-1.5 text-[11px] text-destructive">
          {problem}
        </div>
      )}

      {ragged && !problem && (
        <div className="rounded-[8px] bg-amber-50 px-2 py-1.5 text-[11px] text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
          Ustunlar uzunligi har xil:{" "}
          {listColumns.map((c) => `«${c.label || "?"}» — ${c.n}`).join(", ")}.
          Jadval eng uzuniga qarab quriladi, kalta ustunlar pastdan bo&apos;sh
          qoladi. Teng bo&apos;lishi uchun <b>Ctrl</b> bosib turib har bir
          ustundan aynan kerakli kataklarni tanlang — masalan qiymatlar D, H, M
          ustunlaridan olingan bo&apos;lsa, nomlarni ham o&apos;sha
          ustunlardan.
        </div>
      )}

      {table.columns.length < MAX_TABLE_COLS && (
        <Button
          type="button" size="sm" variant="secondary"
          className="h-7 w-full px-2 text-[11px]"
          onClick={addColumn}
        >
          <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
          Ustun qo&apos;shish
        </Button>
      )}
      </>)}
    </div>
  );
}

export default TableEditor;
