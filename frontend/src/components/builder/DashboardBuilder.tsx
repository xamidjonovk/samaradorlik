"use client";

/**
 * Build a dashboard by picking cells. No prompts, no model.
 *
 * The flow, as Jamshid specified it: pick an element type, pick its size, and
 * every data slot lights up in its own colour. Click a slot, then click a cell
 * or drag a range in the grid below; for a range, choose what to do with it.
 * The selection is painted in the slot's colour so the element and the sheet
 * read as one picture.
 *
 * THREE SHAPES OF ELEMENT, and the differences decide which actions exist:
 *   slot grid — Banner, Ko'rsatkich. A grid of slots, each ONE label and ONE
 *               number, so only the single-value actions fit.
 *   table     — Mini jadval, and a banner's own table. A list of COLUMNS: the
 *               user names each one and gives it a range and an action, and
 *               the ROW COUNT falls out of the action. See TableEditor.
 *   ranking   — Eng yaxshi/past. Two ranges, names and values, and a count.
 *
 * LAYOUT: the constructor on top, the sheet underneath. Side by side, the
 * sheet had roughly a third of the width — and the sheet is the thing being
 * read while a range is dragged.
 */
import { useCallback, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { MSIcon } from "@/components/ui/ms-icon";
import { cn } from "@/lib/utils";
import type {
  CellSpec, GridRange, GridWorkbook, RankingElement, SlotGridElement, SpecSlot,
  TableElement, TicketElement,
} from "@/shared/types/grid";
import { rangeRef, rangesRef, refToRanges } from "./gridRef";
import { SheetGrid, type PaintedRange } from "./SheetGrid";
import { SlotEditor } from "./SlotEditor";
import { TableEditor } from "./TableEditor";
import {
  ELEMENT_HINTS, ELEMENT_LABELS, type ElementKind, MAX_GRID_COLS, MAX_GRID_ROWS,
  newRanking, newSlotGrid, newTable, newTicket, RANK_ACTIONS, slotColor,
  slotComplete, UNIT_HINTS,
} from "./slots";

type Armed =
  | { kind: "slot"; path: string; index: number; what: "value" | "label" }
  | { kind: "table"; path: string; index: number }
  | { kind: "rank"; path: string; field: "names" | "values" }
  | null;

type Props = {
  workbook: GridWorkbook;
  spec: CellSpec;
  onChange: (next: CellSpec) => void;
};

/** Where a table lives: `tables:2`, or `mini:0` for banner 0's own table. */
const tableAt = (spec: CellSpec, path: string): TableElement | null => {
  const [bucket, idxRaw] = path.split(":");
  const idx = Number(idxRaw);
  if (bucket === "tables") return spec.tables[idx] ?? null;
  if (bucket === "mini") return spec.banners[idx]?.mini_table ?? null;
  return null;
};

const putTable = (spec: CellSpec, path: string, table: TableElement | null) => {
  const [bucket, idxRaw] = path.split(":");
  const idx = Number(idxRaw);
  if (bucket === "tables") {
    if (table) spec.tables[idx] = table;
    else spec.tables.splice(idx, 1);
  } else if (bucket === "mini" && spec.banners[idx]) {
    spec.banners[idx].mini_table = table;
  }
};

function CollapseToggle({ folded, onClick }: { folded: boolean; onClick: () => void }) {
  return (
    <Button
      type="button" size="sm" variant="ghost" className="h-7 px-1"
      onClick={onClick}
      title={folded ? "Ochish" : "Yig'ish"}
    >
      <MSIcon
        name="expand_more"
        className={cn("h-4 w-4 transition-transform", folded && "-rotate-90")}
      />
    </Button>
  );
}

export function DashboardBuilder({ workbook, spec, onChange }: Props) {
  const [sheetName, setSheetName] = useState(workbook.sheet_names[0] ?? "");
  const [armed, setArmed] = useState<Armed>(null);
  const [adding, setAdding] = useState<ElementKind | null>(null);
  const [size, setSize] = useState({ cols: 3, rows: 2 });
  const [tableCols, setTableCols] = useState(3);
  /**
   * Which elements are folded away, by path.
   *
   * VIEW STATE, deliberately not in the spec: a filled banner runs to a couple
   * of dozen slot editors and the page becomes unusable, but the definition
   * does not change because someone tidied it up.
   */
  const [collapsed, setCollapsed] = useState<Set<string>>(() => new Set());
  const toggleCollapsed = useCallback((path: string) => {
    setCollapsed((current) => {
      const next = new Set(current);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  }, []);

  /** Every bound range, in its slot's colour — a finished element has many. */
  const painted = useMemo<PaintedRange[]>(() => {
    const out: PaintedRange[] = [];
    const pushSource = (
      source: { sheet: string; ref: string }, color: string, label: string,
    ) => {
      if (!source.sheet || !source.ref) return;
      // One entry per PART: a union of B5, B7 and B11 must paint three cells,
      // not the block from B5 to B11 that nobody selected.
      for (const range of refToRanges(source.sheet, source.ref)) {
        out.push({ range, color, label });
      }
    };
    const pushSlot = (slot: SpecSlot, label: string) =>
      pushSource(slot.value, slot.color, label);
    const pushTable = (table: TableElement | null | undefined, label: string) =>
      (table?.columns ?? []).forEach((c, j) =>
        pushSource(c.source, c.color, `${label}, ${c.label || j + 1}`));

    spec.banners.forEach((b, i) => {
      b.slots.forEach((s, j) => pushSlot(s, `Banner ${i + 1}, ${j + 1}`));
      pushTable(b.mini_table, `Banner ${i + 1} jadvali`);
    });
    spec.tables.forEach((t, i) => pushTable(t, `Jadval ${i + 1}`));
    spec.kpis.forEach((k, i) => pushSlot(k.slot, `Ko'rsatkich ${i + 1}`));
    spec.highlights.forEach((h, i) => {
      pushSource(h.names, h.color, `Reyting ${i + 1}: nomlar`);
      pushSource(h.values, h.color, `Reyting ${i + 1}: qiymatlar`);
    });
    return out;
  }, [spec]);

  const applySelection = useCallback((
    range: GridRange, mode: "replace" | "add" = "replace",
  ) => {
    if (!armed) return;
    const next: CellSpec = JSON.parse(JSON.stringify(spec));

    /**
     * The ref this click produces for a target that already holds one.
     *
     * Ctrl APPENDS, which is how a union gets built, and only within the same
     * sheet: parts of a ref address one sheet, so a Ctrl+click on another one
     * replaces rather than silently mixing two sheets into one column.
     */
    const refFor = (current: { sheet: string; ref: string }) =>
      mode === "add" && current.ref && current.sheet === range.sheet
        ? rangesRef([...refToRanges(range.sheet, current.ref), range])
        : rangeRef(range);

    const ref = rangeRef(range);
    const [bucket, idxRaw] = armed.path.split(":");
    const idx = Number(idxRaw);

    if (armed.kind === "slot") {
      const slots: SpecSlot[] =
        bucket === "banners" ? next.banners[idx].slots : [next.kpis[idx].slot];
      const slot = slots[armed.index];
      if (armed.what === "value") {
        const next_ref = refFor(slot.value);
        const single = next_ref === ref && !ref.includes(":");
        slot.value = {
          ...slot.value,
          sheet: range.sheet, ref: next_ref,
          action: single ? "cell" : (slot.value.action === "cell" ? "min" : slot.value.action),
        };
      } else {
        // A heading is ONE cell. A range would be several headings pretending
        // to be one, so only the first is taken.
        slot.label = { mode: "ref", source: { sheet: range.sheet, ref: ref.split(":")[0], action: "cell" } };
      }
    } else if (armed.kind === "table") {
      const table = tableAt(next, armed.path);
      const column = table?.columns[armed.index];
      if (!table || !column) return;
      const next_ref = refFor(column.source);
      // ONE part covering ONE cell. A union of two cells is not a single cell:
      // it has a minimum and a mean, and `cell` would drop one of them.
      const single = next_ref === ref && !ref.includes(":");
      const action = single
        ? "cell"
        : (column.source.action === "cell" ? "list" : column.source.action);
      column.source = {
        ...column.source,
        sheet: range.sheet, ref: next_ref, action,
        ...(action === "top" || action === "bottom"
          ? { limit: column.source.limit ?? 3 } : {}),
      };
      putTable(next, armed.path, table);
    } else {
      const element: RankingElement = next.highlights[idx];
      if (armed.field === "names") {
        element.names = { sheet: range.sheet, ref: refFor(element.names), action: "list" };
      } else {
        element.values = {
          sheet: range.sheet, ref: refFor(element.values),
          action: element.values.action === "top" ? "top" : "bottom",
          limit: element.limit,
        };
      }
    }
    onChange(next);
    // Adding keeps the target armed: a union is built click by click, and
    // re-arming between every one of them would make it unusable.
    if (mode !== "add") setArmed(null);
  }, [armed, spec, onChange]);

  const activeColor = useMemo(() => {
    if (!armed) return null;
    const [bucket, idxRaw] = armed.path.split(":");
    const idx = Number(idxRaw);
    if (armed.kind === "rank") return spec.highlights[idx]?.color ?? slotColor(0);
    if (armed.kind === "table") {
      return tableAt(spec, armed.path)?.columns[armed.index]?.color ?? slotColor(0);
    }
    const slots = bucket === "banners" ? spec.banners[idx]?.slots : [spec.kpis[idx]?.slot];
    return slots?.[armed.index]?.color ?? slotColor(0);
  }, [armed, spec]);

  const add = (kind: ElementKind) => {
    const next: CellSpec = JSON.parse(JSON.stringify(spec));
    if (kind === "banner") next.banners.push(newSlotGrid(size.cols, size.rows));
    else if (kind === "banner_table") {
      if (!next.banners.length) return;
      next.banners[next.banners.length - 1].mini_table = newTable(tableCols, "best");
    }
    else if (kind === "table_best") next.tables.push(newTable(tableCols, "best"));
    else if (kind === "table_worst") next.tables.push(newTable(tableCols, "worst"));
    else if (kind === "ticket") next.kpis.push(newTicket());
    else if (kind === "ranking") next.highlights.push(newRanking());
    onChange(next);
    setAdding(null);
  };

  const updateSlot = (bucket: "banners" | "kpis", idx: number, slotIndex: number, slot: SpecSlot) => {
    const next: CellSpec = JSON.parse(JSON.stringify(spec));
    if (bucket === "kpis") next.kpis[idx].slot = slot;
    else next.banners[idx].slots[slotIndex] = slot;
    onChange(next);
  };

  const removeAt = (bucket: keyof CellSpec, idx: number) => {
    const next: CellSpec = JSON.parse(JSON.stringify(spec));
    (next[bucket] as unknown[]).splice(idx, 1);
    onChange(next);
    setArmed(null);
  };

  const renderTable = (table: TableElement, path: string, kindLabel: string) => (
    <TableEditor
      table={table}
      workbook={workbook}
      kindLabel={kindLabel}
      collapsed={collapsed.has(path)}
      onToggleCollapse={() => toggleCollapsed(path)}
      armedColumn={armed?.kind === "table" && armed.path === path ? armed.index : null}
      onArm={(index) => setArmed(index === null ? null : { kind: "table", path, index })}
      onChange={(t) => {
        const next: CellSpec = JSON.parse(JSON.stringify(spec));
        putTable(next, path, t);
        onChange(next);
      }}
      onRemove={() => {
        const next: CellSpec = JSON.parse(JSON.stringify(spec));
        putTable(next, path, null);
        onChange(next);
        setArmed(null);
      }}
    />
  );

  /** A banner shows every slot as its own labelled figure. */
  const renderBanner = (element: SlotGridElement, idx: number) => {
    const path = `banners:${idx}`;
    const folded = collapsed.has(path);
    const done = element.slots.filter(slotComplete).length;

    return (
      <div className="rounded-[12px] border p-3 space-y-2">
        <div className="flex items-center gap-2">
          <CollapseToggle folded={folded} onClick={() => toggleCollapsed(path)} />
          <Input
            className="h-7 flex-1 text-xs"
            placeholder="Element sarlavhasi"
            value={element.title}
            onChange={(e) => {
              const next: CellSpec = JSON.parse(JSON.stringify(spec));
              next.banners[idx].title = e.target.value;
              onChange(next);
            }}
          />
          <span className="text-[10px] text-muted-foreground">
            {element.cols}×{element.rows}
          </span>
          <Button type="button" size="sm" variant="ghost" className="h-7 px-1.5"
            onClick={() => removeAt("banners", idx)}>
            <MSIcon name="delete" className="h-3.5 w-3.5" />
          </Button>
        </div>

        {folded ? (
          // Enough to recognise it without opening it — and the warning stays
          // visible, because one hidden inside a folded block is one nobody
          // reads.
          <div className="text-[10px] text-muted-foreground">
            Banner · {done}/{element.slots.length} maydon to&apos;ldirilgan
          </div>
        ) : (
          <div className="grid gap-1.5" style={{ gridTemplateColumns: `repeat(${element.cols}, minmax(0, 1fr))` }}>
            {element.slots.map((slot, j) => (
              <SlotEditor
                key={j} slot={slot} index={j} workbook={workbook}
                armed={
                  armed?.kind === "slot" && armed.path === path && armed.index === j
                    ? armed.what : null
                }
                onArm={(what) => setArmed(what ? { kind: "slot", path, index: j, what } : null)}
                onChange={(s) => updateSlot("banners", idx, j, s)}
              />
            ))}
          </div>
        )}

        {done < element.slots.length && (
          <div className="text-[11px] text-amber-600 dark:text-amber-400">
            To&apos;ldirilmagan maydon bor — element dashboardga chiqmaydi
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="space-y-4">
      {/* Suggestions for every unit input on the page. Free text either way —
          the list only saves typing on the ones that come up. */}
      <datalist id="builder-unit-hints">
        {UNIT_HINTS.map((u) => <option key={u} value={u} />)}
      </datalist>

      {/* ── the constructor ──────────────────────────────────────────── */}
      <div className="space-y-3">
        <div className="rounded-[12px] border border-dashed p-2 space-y-2">
          <div className="text-[11px] font-medium text-muted-foreground">Element qo&apos;shish</div>
          <div className="flex flex-wrap gap-1">
            {(Object.keys(ELEMENT_LABELS) as ElementKind[]).map((kind) => (
              <Button
                key={kind} type="button" size="sm"
                variant={adding === kind ? "default" : "secondary"}
                className="h-7 px-2 text-[11px]"
                title={ELEMENT_HINTS[kind]}
                onClick={() => {
                  // A ticket holds one datum and a ranking has no size to
                  // choose, so neither asks for one.
                  if (kind === "ticket" || kind === "ranking") add(kind);
                  else setAdding(adding === kind ? null : kind);
                }}
              >
                <MSIcon name="add" className="mr-1 h-3.5 w-3.5" />
                {ELEMENT_LABELS[kind]}
              </Button>
            ))}
          </div>

          {adding === "banner" && (
            <div className="flex flex-wrap items-center gap-2 rounded-[8px] bg-muted/60 p-2">
              {/* Typed, not a row of buttons: Jamshid asked to choose the count
                  freely, and a fixed strip silently caps it at whatever fits. */}
              <label className="text-[11px]">Ustun:</label>
              <Input
                className="h-7 w-16 text-xs" type="number" min={1} max={MAX_GRID_COLS}
                value={size.cols}
                onChange={(e) => setSize((s) => ({
                  ...s, cols: Math.max(1, Math.min(MAX_GRID_COLS, Number(e.target.value) || 1)),
                }))}
              />
              <label className="text-[11px]">Qator:</label>
              <Input
                className="h-7 w-16 text-xs" type="number" min={1} max={MAX_GRID_ROWS}
                value={size.rows}
                onChange={(e) => setSize((s) => ({
                  ...s, rows: Math.max(1, Math.min(MAX_GRID_ROWS, Number(e.target.value) || 1)),
                }))}
              />
              <Button type="button" size="sm" className="ml-auto h-7 px-3 text-[11px]"
                onClick={() => add("banner")}>
                Qo&apos;shish ({size.cols}×{size.rows} maydon)
              </Button>
            </div>
          )}

          {adding && adding !== "banner" && (
            <div className="flex flex-wrap items-center gap-2 rounded-[8px] bg-muted/60 p-2">
              <label className="text-[11px]">Ustunlar soni:</label>
              <Input
                className="h-7 w-16 text-xs" type="number" min={1} max={8}
                value={tableCols}
                onChange={(e) => setTableCols(Math.max(1, Math.min(8, Number(e.target.value) || 1)))}
              />
              <span className="text-[10px] text-muted-foreground">
                Qatorlar soni har bir ustun amalidan kelib chiqadi
              </span>
              <Button type="button" size="sm" className="ml-auto h-7 px-3 text-[11px]"
                onClick={() => add(adding)}>
                Qo&apos;shish
              </Button>
            </div>
          )}
        </div>

        {spec.banners.map((b, i) => (
          <div key={`b${i}`} className="space-y-2">
            {renderBanner(b, i)}
            {b.mini_table && (
              <div className="ml-3 border-l-2 pl-2">
                {renderTable(b.mini_table, `mini:${i}`, "Banner uchun jadval")}
              </div>
            )}
          </div>
        ))}

        {spec.tables.map((t, i) => (
          <div key={`t${i}`}>{renderTable(t, `tables:${i}`, "Mini jadval")}</div>
        ))}

        {spec.kpis.map((k: TicketElement, i) => (
          <div key={`k${i}`} className="rounded-[12px] border p-3 space-y-2">
            <div className="flex items-center gap-2">
              <CollapseToggle
                folded={collapsed.has(`kpis:${i}`)}
                onClick={() => toggleCollapsed(`kpis:${i}`)}
              />
              <Input className="h-7 flex-1 text-xs" placeholder="Ko'rsatkich nomi"
                value={k.title}
                onChange={(e) => {
                  const next: CellSpec = JSON.parse(JSON.stringify(spec));
                  next.kpis[i].title = e.target.value;
                  onChange(next);
                }} />
              <Button type="button" size="sm" variant="ghost" className="h-7 px-1.5"
                onClick={() => removeAt("kpis", i)}>
                <MSIcon name="delete" className="h-3.5 w-3.5" />
              </Button>
            </div>
            {collapsed.has(`kpis:${i}`) ? (
              <div className="text-[10px] text-muted-foreground">
                Ko&apos;rsatkich · {k.slot.value.ref
                  ? `${k.slot.value.sheet}!${k.slot.value.ref}`
                  : "katak tanlanmagan"}
              </div>
            ) : (
              <SlotEditor
                slot={k.slot} index={0} workbook={workbook}
                armed={armed?.kind === "slot" && armed.path === `kpis:${i}` ? armed.what : null}
                onArm={(what) => setArmed(what ? { kind: "slot", path: `kpis:${i}`, index: 0, what } : null)}
                onChange={(s) => updateSlot("kpis", i, 0, s)}
              />
            )}
          </div>
        ))}

        {spec.highlights.map((h: RankingElement, i) => (
          <div key={`h${i}`} className="rounded-[12px] border p-3 space-y-2">
            <div className="flex items-center gap-2">
              <CollapseToggle
                folded={collapsed.has(`highlights:${i}`)}
                onClick={() => toggleCollapsed(`highlights:${i}`)}
              />
              <Input className="h-7 flex-1 text-xs" placeholder="Reyting sarlavhasi"
                value={h.title}
                onChange={(e) => {
                  const next: CellSpec = JSON.parse(JSON.stringify(spec));
                  next.highlights[i].title = e.target.value;
                  onChange(next);
                }} />
              <Button type="button" size="sm" variant="ghost" className="h-7 px-1.5"
                onClick={() => removeAt("highlights", i)}>
                <MSIcon name="delete" className="h-3.5 w-3.5" />
              </Button>
            </div>

            {collapsed.has(`highlights:${i}`) && (
              <div className="text-[10px] text-muted-foreground">
                Eng yaxshi/past · {h.limit} qator ·{" "}
                {h.values.ref || "oraliq tanlanmagan"}
                {h.unit ? ` · ${h.unit}` : ""}
              </div>
            )}

            {!collapsed.has(`highlights:${i}`) && (<>
            <Button type="button" size="sm"
              variant={armed?.kind === "rank" && armed.path === `highlights:${i}` && armed.field === "names" ? "default" : "secondary"}
              className="h-7 w-full justify-start px-2 text-[11px]"
              onClick={() => setArmed({ kind: "rank", path: `highlights:${i}`, field: "names" })}>
              <MSIcon name="ads_click" className="mr-1 h-3.5 w-3.5" />
              Nomlar: {h.names.ref || "oraliqni tanlang"}
            </Button>

            <Button type="button" size="sm"
              variant={armed?.kind === "rank" && armed.path === `highlights:${i}` && armed.field === "values" ? "default" : "secondary"}
              className="h-7 w-full justify-start px-2 text-[11px]"
              onClick={() => setArmed({ kind: "rank", path: `highlights:${i}`, field: "values" })}>
              <MSIcon name="ads_click" className="mr-1 h-3.5 w-3.5" />
              Qiymatlar: {h.values.ref || "oraliqni tanlang"}
            </Button>

            <div className="flex items-center gap-1.5">
              <select className="h-7 flex-1 rounded-[6px] border bg-background px-1 text-[11px]"
                value={h.values.action}
                onChange={(e) => {
                  const next: CellSpec = JSON.parse(JSON.stringify(spec));
                  const action = e.target.value as "top" | "bottom";
                  next.highlights[i].values.action = action;
                  next.highlights[i].direction = action === "top" ? "best" : "worst";
                  onChange(next);
                }}>
                {RANK_ACTIONS.map((a) => (
                  <option key={a.value} value={a.value}>{a.label}</option>
                ))}
              </select>
              <Input className="h-7 w-16 text-xs" type="number" min={2} max={20}
                value={h.limit}
                onChange={(e) => {
                  const next: CellSpec = JSON.parse(JSON.stringify(spec));
                  const n = Math.max(2, Math.min(20, Number(e.target.value) || 2));
                  next.highlights[i].limit = n;
                  next.highlights[i].values.limit = n;
                  onChange(next);
                }} />
            </div>

            {/* One unit for the element, not per figure: a ranking reads one
                range, so every number in it counts the same thing. */}
            <Input
              className="h-7 text-xs"
              placeholder="Birlik (ixtiyoriy)"
              list="builder-unit-hints"
              value={h.unit ?? ""}
              onChange={(e) => {
                const next: CellSpec = JSON.parse(JSON.stringify(spec));
                next.highlights[i].unit = e.target.value;
                onChange(next);
              }} />
            </>)}
          </div>
        ))}
      </div>

      {/* ── the sheet, underneath ─────────────────────────────────────── */}
      <div className="space-y-2 border-t pt-3">
        {armed && (
          <div className="sticky top-0 z-10 rounded-[8px] bg-[#4F6BED]/10 px-3 py-2 text-xs text-[#4F6BED]">
            Jadvaldan katak yoki oraliqni tanlang. <b>Ctrl</b> — bir-biridan
            ajralgan kataklarni qo&apos;shish, <b>Shift</b> bilan bosish — oxirgi
            katakdan shu katakkacha, <b>Shift</b> + g&apos;ildirak — yon tomonga
            surish. Chetga olib borilsa jadval o&apos;zi suriladi.
          </div>
        )}
        {workbook.note && (
          <div className="rounded-[8px] bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
            {workbook.note}
          </div>
        )}
        <SheetGrid
          workbook={workbook}
          sheetName={sheetName}
          onSheetChange={setSheetName}
          painted={painted}
          activeColor={activeColor}
          onSelect={applySelection}
        />
      </div>
    </div>
  );
}

export default DashboardBuilder;
