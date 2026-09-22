"use client";

/**
 * One slot: a label and a datum.
 *
 * The datum must come from the grid; the label may be typed or read from a
 * cell. That asymmetry is deliberate — a heading is the user's words, a
 * number is the file's, and nothing in this product lets a figure be typed.
 *
 * When a RANGE is selected the action picker appears, and the resulting value
 * is computed here from the grid already in memory. The point is that the
 * user verifies the number by eye before saving, rather than discovering it
 * after a round trip.
 */
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { MSIcon } from "@/components/ui/ms-icon";
import { cn } from "@/lib/utils";
import type { GridSheet, GridWorkbook, SpecSlot } from "@/shared/types/grid";
import { formatUzValue } from "@/lib/numberFormat";
import { cellAt, numbersIn } from "./gridRef";
import { SLOT_ACTIONS, UNIT_HINTS } from "./slots";

/** Mirrors backend compute.resolve for the four single-value actions. */
export function previewValue(
  workbook: GridWorkbook, source: SpecSlot["value"],
): number | string | null {
  const sheet: GridSheet | undefined = workbook.sheets.find((s) => s.name === source.sheet);
  if (!sheet || !source.ref) return null;

  const [from, to] = source.ref.split(":");
  const parse = (s: string) => {
    const m = /^([A-Z]+)(\d+)$/.exec(s || "");
    if (!m) return null;
    let col = 0;
    for (const ch of m[1]) col = col * 26 + (ch.charCodeAt(0) - 64);
    return { r: Number(m[2]), c: col };
  };
  const a = parse(from);
  const b = parse(to ?? from);
  if (!a || !b) return null;

  if (source.action === "cell") return cellAt(sheet, a.r, a.c) as string | number | null;

  const range = {
    sheet: sheet.name,
    r1: Math.min(a.r, b.r), c1: Math.min(a.c, b.c),
    r2: Math.max(a.r, b.r), c2: Math.max(a.c, b.c),
  };
  const values = numbersIn(sheet, range);
  // An empty range yields nothing, never 0 — same rule as the backend, so the
  // preview cannot promise a figure the result will refuse to render.
  if (!values.length) return null;
  if (source.action === "min") return Math.min(...values);
  if (source.action === "max") return Math.max(...values);
  if (source.action === "avg") return values.reduce((s, v) => s + v, 0) / values.length;
  return null;
}

type Props = {
  slot: SpecSlot;
  index: number;
  workbook: GridWorkbook;
  armed: "value" | "label" | null;
  onArm: (what: "value" | "label" | null) => void;
  onChange: (next: SpecSlot) => void;
};

export function SlotEditor({
  slot, index, workbook, armed, onArm, onChange,
}: Props) {
  const isRange = slot.value.ref.includes(":");
  const value = previewValue(workbook, slot.value);
  const actions = SLOT_ACTIONS.filter((a) => a.forRange === isRange);

  return (
    <div className={cn(
      "rounded-[10px] border p-2 space-y-1.5",
      armed && "ring-2 ring-offset-1",
    )} style={armed ? { borderColor: slot.color, boxShadow: `0 0 0 2px ${slot.color}33` } : undefined}>
      <div className="flex items-center gap-1.5">
        <span
          className="inline-block h-3 w-3 shrink-0 rounded-full"
          style={{ background: slot.color }}
          aria-hidden
        />
        <span className="text-[10px] font-medium text-muted-foreground">
          {index + 1}-maydon
        </span>
      </div>

      {/* Label — typed, or read from a cell. */}
      <div className="flex items-center gap-1">
        {slot.label.mode === "text" ? (
          <Input
            className="h-7 text-xs"
            placeholder="Nomi"
            value={slot.label.text}
            onChange={(e) => onChange({ ...slot, label: { mode: "text", text: e.target.value } })}
          />
        ) : (
          <div className="flex-1 truncate rounded-[6px] bg-muted px-2 py-1 text-xs">
            {slot.label.source.ref || "—"}
          </div>
        )}
        <Button
          type="button" size="sm" variant={armed === "label" ? "default" : "secondary"}
          className="h-7 px-2 text-[11px]"
          onClick={() => {
            if (slot.label.mode === "text") {
              onChange({ ...slot, label: { mode: "ref", source: { sheet: "", ref: "", action: "cell" } } });
              onArm("label");
            } else {
              onChange({ ...slot, label: { mode: "text", text: "" } });
              onArm(null);
            }
          }}
          title="Nomni jadvaldan olish"
        >
          <MSIcon name={slot.label.mode === "text" ? "table" : "edit"} className="h-3.5 w-3.5" />
        </Button>
      </div>

      {/* Datum — always from the grid. */}
      <Button
        type="button" size="sm"
        variant={armed === "value" ? "default" : "secondary"}
        className="h-7 w-full justify-start px-2 text-[11px]"
        onClick={() => onArm(armed === "value" ? null : "value")}
      >
        <MSIcon name="ads_click" className="mr-1 h-3.5 w-3.5" />
        {slot.value.ref
          ? `${slot.value.sheet}!${slot.value.ref}`
          : "Jadvaldan tanlang"}
      </Button>

      {/* The unit. Typed, like the label — and shown in the box below, because
          a scale word ("mlrd so'm") divides the figure by a billion and a
          silent rescale is the one thing this editor must never do. */}
      <Input
        className="h-7 text-xs"
        placeholder="Birlik (ixtiyoriy)"
        list="builder-unit-hints"
        value={slot.unit ?? ""}
        onChange={(e) => onChange({ ...slot, unit: e.target.value })}
      />

      {isRange && (
        <select
          className="h-7 w-full rounded-[6px] border bg-background px-1 text-[11px]"
          value={slot.value.action}
          onChange={(e) => onChange({
            ...slot,
            value: { ...slot.value, action: e.target.value as SpecSlot["value"]["action"] },
          })}
        >
          {actions.map((a) => (
            <option key={a.value} value={a.value}>{a.label}</option>
          ))}
        </select>
      )}

      <div className="truncate rounded-[6px] bg-muted/60 px-2 py-1 text-right text-xs font-medium tabular-nums">
        {value === null
          ? <span className="text-muted-foreground">—</span>
          : typeof value === "number"
            ? formatUzValue(value, slot.unit, 1)
            : String(value)}
      </div>
    </div>
  );
}

export default SlotEditor;
