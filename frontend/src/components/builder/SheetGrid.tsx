"use client";

/**
 * The uploaded sheet, drawn exactly as it sits in the file.
 *
 * Both halves of the new flow look at this: the admin compares it with the
 * template before confirming, and the employee picks cells out of it to build
 * the dashboard. So it must show what the file shows — the merged banner row,
 * the blank spacers, the real row numbers and column letters. The normalised
 * parse would have tidied away precisely the things a person checks for.
 *
 * Click selects a cell; drag selects a rectangle. Ranges already assigned to
 * a slot stay painted in that slot's colour, because a finished element has
 * several of them and the user needs to see which is which.
 *
 * THREE WAYS TO REACH A CELL THAT IS NOT ON SCREEN, because a wide sheet shows
 * five columns and the range wanted twelve:
 *
 * - dragging near an edge scrolls the grid, and keeps scrolling while the
 *   pointer stays there
 * - Shift+click selects from the last cell clicked to this one, so the sheet
 *   can be scrolled by any means in between
 * - Shift+wheel scrolls sideways
 *
 * Ctrl (or Cmd) while selecting ADDS to what the target already holds rather
 * than replacing it — the way a union of cells gets built.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import type { GridRange, GridSheet, GridWorkbook } from "@/shared/types/grid";
import { cellAt, colLetter, display, inRange, makeRange, mergeMap } from "./gridRef";

export interface PaintedRange {
  range: GridRange;
  color: string;
  /** Shown in the corner of the first cell, so a range says whose it is. */
  label?: string;
}

type Props = {
  workbook: GridWorkbook;
  sheetName?: string;
  onSheetChange?: (name: string) => void;
  /** Ranges already bound to slots, each in its slot's colour. */
  painted?: PaintedRange[];
  /** null while nothing is armed — the grid is then read-only. */
  activeColor?: string | null;
  /** `mode` is "add" when Ctrl/Cmd was held: append to the target's ref. */
  onSelect?: (range: GridRange, mode: "replace" | "add") => void;
};

export function SheetGrid({
  workbook, sheetName, onSheetChange, painted = [], activeColor = null, onSelect,
}: Props) {
  const sheets = workbook.sheets ?? [];
  const sheet: GridSheet | undefined =
    sheets.find((s) => s.name === sheetName) ?? sheets[0];

  const [anchor, setAnchor] = useState<{ r: number; c: number } | null>(null);
  const [hover, setHover] = useState<{ r: number; c: number } | null>(null);
  const dragging = useRef(false);
  const adding = useRef(false);
  /** Where the last selection started — what Shift+click extends from. */
  const lastCell = useRef<{ r: number; c: number } | null>(null);
  const scroller = useRef<HTMLDivElement | null>(null);
  const velocity = useRef({ x: 0, y: 0 });
  const frame = useRef<number | null>(null);

  const merges = useMemo(() => (sheet ? mergeMap(sheet) : new Map()), [sheet]);

  // Cells swallowed by a merge above or to the left are not drawn at all —
  // drawing them would split the banner row the admin is checking.
  const covered = useMemo(() => {
    const set = new Set<string>();
    if (!sheet) return set;
    for (const range of merges.values()) {
      for (let r = range.r1; r <= range.r2; r++) {
        for (let c = range.c1; c <= range.c2; c++) {
          if (r !== range.r1 || c !== range.c1) set.add(`${r}:${c}`);
        }
      }
    }
    return set;
  }, [sheet, merges]);

  const live: GridRange | null = useMemo(() => {
    if (!sheet || !anchor) return null;
    const to = hover ?? anchor;
    return makeRange(sheet.name, anchor.r, anchor.c, to.r, to.c);
  }, [sheet, anchor, hover]);

  const stopScrolling = useCallback(() => {
    velocity.current = { x: 0, y: 0 };
    if (frame.current !== null) {
      cancelAnimationFrame(frame.current);
      frame.current = null;
    }
  }, []);

  const finish = useCallback(() => {
    if (live && onSelect) onSelect(live, adding.current ? "add" : "replace");
    dragging.current = false;
    adding.current = false;
    stopScrolling();
    setAnchor(null);
    setHover(null);
  }, [live, onSelect, stopScrolling]);

  /**
   * Keep scrolling while the pointer sits near an edge during a drag.
   *
   * The alternative is what this replaces: the selection simply stops at the
   * last visible column, and the user gets a range that looks deliberate.
   */
  const edgeScroll = useCallback((event: React.MouseEvent) => {
    if (!dragging.current) return;
    const box = scroller.current?.getBoundingClientRect();
    if (!box) return;
    const MARGIN = 48;
    const SPEED = 18;
    const speed = (distance: number) =>
      distance >= MARGIN ? 0 : Math.ceil(((MARGIN - distance) / MARGIN) * SPEED);

    velocity.current = {
      x: speed(event.clientX - box.left) * -1 || speed(box.right - event.clientX),
      y: speed(event.clientY - box.top) * -1 || speed(box.bottom - event.clientY),
    };

    if (frame.current === null) {
      const step = () => {
        const el = scroller.current;
        const { x, y } = velocity.current;
        if (!el || !dragging.current || (x === 0 && y === 0)) {
          frame.current = null;
          return;
        }
        el.scrollLeft += x;
        el.scrollTop += y;
        frame.current = requestAnimationFrame(step);
      };
      frame.current = requestAnimationFrame(step);
    }
  }, []);

  // Shift+wheel scrolls sideways. Registered natively because React's wheel
  // handler cannot preventDefault on a passive listener, and without that the
  // page scrolls instead of the sheet.
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const onWheel = (event: WheelEvent) => {
      if (!event.shiftKey || event.deltaY === 0) return;
      event.preventDefault();
      el.scrollLeft += event.deltaY;
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, []);

  // The drag now survives leaving the container — that is the point of
  // edge-scrolling — so the release has to be caught wherever it happens, or
  // a mouse-up outside the grid would leave it selecting forever.
  useEffect(() => {
    if (!anchor) return;
    const onUp = () => finish();
    window.addEventListener("mouseup", onUp);
    return () => window.removeEventListener("mouseup", onUp);
  }, [anchor, finish]);

  useEffect(() => stopScrolling, [stopScrolling]);

  if (!sheet) {
    return (
      <div className="rounded-[12px] border border-dashed p-6 text-center text-sm text-muted-foreground">
        Faylda varaq topilmadi
      </div>
    );
  }

  if (sheet.error) {
    return (
      <div className="rounded-[12px] border border-destructive/40 bg-destructive/5 p-4 text-sm">
        <div className="font-medium">«{sheet.name}» varag&apos;ini o&apos;qib bo&apos;lmadi</div>
        <div className="mt-1 text-muted-foreground">{sheet.error}</div>
      </div>
    );
  }

  const armed = Boolean(activeColor);

  return (
    <div className="space-y-2">
      {sheets.length > 1 && (
        <div className="flex flex-wrap gap-1">
          {sheets.map((s) => (
            <button
              key={s.name}
              type="button"
              onClick={() => onSheetChange?.(s.name)}
              className={cn(
                "rounded-[8px] border px-2.5 py-1 text-xs transition-colors",
                s.name === sheet.name
                  ? "border-[#4F6BED] bg-[#4F6BED]/10 font-medium text-[#4F6BED]"
                  : "border-border hover:bg-muted",
              )}
            >
              {s.name}
            </button>
          ))}
        </div>
      )}

      {sheet.truncated && (
        // Saying so rather than presenting a capped sheet as the whole file.
        <div className="rounded-[8px] bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
          Varaq katta: {sheet.n_rows} qatordan {sheet.rows} tasi va{" "}
          {sheet.n_cols} ustundan {sheet.cols} tasi ko&apos;rsatilmoqda.
        </div>
      )}

      <div
        ref={scroller}
        className="max-h-[60vh] overflow-auto rounded-[12px] border"
        onMouseMove={edgeScroll}
        // NOT finishing on leave any more: the pointer crosses the edge all
        // the time while edge-scrolling, and ending the selection there was
        // what made a wide range impossible to drag in the first place.
        onMouseUp={finish}
      >
        <table className="border-collapse text-xs" style={{ userSelect: armed ? "none" : "auto" }}>
          <thead className="sticky top-0 z-10 bg-muted">
            <tr>
              <th className="sticky left-0 z-20 w-10 border bg-muted px-1 py-0.5" />
              {Array.from({ length: sheet.cols }, (_, i) => (
                <th key={i} className="border bg-muted px-2 py-0.5 font-medium text-muted-foreground">
                  {colLetter(i + 1)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Array.from({ length: sheet.rows }, (_, ri) => {
              const row = ri + 1;
              return (
                <tr key={row}>
                  <th className="sticky left-0 z-10 border bg-muted px-1 py-0.5 text-right font-normal text-muted-foreground">
                    {row}
                  </th>
                  {Array.from({ length: sheet.cols }, (_, ci) => {
                    const col = ci + 1;
                    if (covered.has(`${row}:${col}`)) return null;

                    const merged = merges.get(`${row}:${col}`);
                    const value = cellAt(sheet, row, col);
                    const fmt = sheet.formats[`${colLetter(col)}${row}`];

                    const paint = painted.find((p) =>
                      p.range.sheet === sheet.name && inRange(p.range, row, col));
                    const selecting = live && inRange(live, row, col);

                    return (
                      <td
                        key={col}
                        colSpan={merged ? merged.c2 - merged.c1 + 1 : undefined}
                        rowSpan={merged ? merged.r2 - merged.r1 + 1 : undefined}
                        onMouseDown={armed ? (event) => {
                          adding.current = event.ctrlKey || event.metaKey;
                          const from = event.shiftKey && lastCell.current
                            ? lastCell.current
                            : { r: row, c: col };
                          // Shift extends from the last click, so the sheet can
                          // be scrolled by any means in between; it is not a
                          // drag, so it commits on mouse-up without tracking.
                          dragging.current = !event.shiftKey;
                          if (!event.shiftKey) lastCell.current = { r: row, c: col };
                          setAnchor(from);
                          setHover({ r: row, c: col });
                        } : undefined}
                        onMouseEnter={armed && dragging.current
                          ? () => setHover({ r: row, c: col })
                          : undefined}
                        className={cn(
                          "border px-2 py-0.5 whitespace-nowrap",
                          typeof value === "number" && "text-right tabular-nums",
                          armed && "cursor-cell",
                        )}
                        style={
                          selecting
                            ? { background: activeColor ?? undefined, color: "#fff" }
                            : paint
                              ? { background: paint.color, color: "#fff" }
                              : undefined
                        }
                        title={paint?.label}
                      >
                        {display(value, fmt)}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default SheetGrid;
