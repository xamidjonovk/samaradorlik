/** A1 addressing, mirroring backend grid.py. */
import type { GridRange, GridSheet, GridValue } from "@/shared/types/grid";

export function colLetter(col: number): string {
  let out = "";
  let n = col;
  while (n > 0) {
    const rem = (n - 1) % 26;
    out = String.fromCharCode(65 + rem) + out;
    n = Math.floor((n - 1) / 26);
  }
  return out;
}

export function a1(row: number, col: number): string {
  return `${colLetter(col)}${row}`;
}

export function rangeRef(range: GridRange): string {
  const start = a1(range.r1, range.c1);
  return range.r1 === range.r2 && range.c1 === range.c2
    ? start
    : `${start}:${a1(range.r2, range.c2)}`;
}

/** "B12" → {r: 12, c: 2}. Null for anything that is not one A1 address. */
export function parseA1(address: string): { r: number; c: number } | null {
  const m = /^([A-Z]+)(\d+)$/.exec(address || "");
  if (!m) return null;
  let c = 0;
  for (const ch of m[1]) c = c * 26 + (ch.charCodeAt(0) - 64);
  return { r: Number(m[2]), c };
}

/** "B4:B12" → the normalised range. One PART; see refToRanges for a union. */
export function refToRange(sheet: string, ref: string): GridRange | null {
  const [from, to] = (ref || "").split(":");
  const a = parseA1(from);
  const b = parseA1(to ?? from);
  if (!a || !b) return null;
  return makeRange(sheet, a.r, a.c, b.r, b.c);
}

/**
 * "B5,B7,B11" → its parts, in file order. Mirrors backend grid.parse_parts.
 *
 * Unparseable parts are DROPPED rather than failing the whole ref: this drives
 * painting and previews, and a half-readable ref should still show the half it
 * can. Validation is the backend's job and it refuses rather than guesses.
 */
export function refToRanges(sheet: string, ref: string): GridRange[] {
  return (ref || "")
    .split(",")
    .map((part) => refToRange(sheet, part.trim()))
    .filter((r): r is GridRange => r !== null)
    .sort((a, b) => a.r1 - b.r1 || a.c1 - b.c1);
}

/** The canonical text of a set of ranges — what gets stored. */
export function rangesRef(ranges: GridRange[]): string {
  return [...ranges]
    .sort((a, b) => a.r1 - b.r1 || a.c1 - b.c1)
    .map(rangeRef)
    .join(",");
}

/** How many VALUES a ref yields — every cell of every part, not its rows.
 *  "D3:O3" is one row and twelve values. Mirrors backend grid.ref_size. */
export function refRowCount(sheet: string, ref: string): number {
  return refToRanges(sheet, ref)
    .reduce((n, r) => n + (r.r2 - r.r1 + 1) * (r.c2 - r.c1 + 1), 0);
}

/**
 * Every cell of a range, flattened in READING ORDER — left to right within a
 * row, then the next row. Mirrors backend grid.ref_values.
 *
 * It used to take the leftmost cell of each row, which is the same answer for
 * a vertical range and a wrong one for anything else: a header row selected
 * across D3:O3 came back as D3 alone while the dashboard rendered completely
 * with eleven names missing.
 */
export function rowsIn(sheet: GridSheet, range: GridRange): GridValue[] {
  const out: GridValue[] = [];
  for (let r = range.r1; r <= range.r2; r++) {
    for (let c = range.c1; c <= range.c2; c++) out.push(cellAt(sheet, r, c));
  }
  return out;
}

/** The same across a whole ref, parts walked in order. */
export function rowsOfRef(sheet: GridSheet, ref: string): GridValue[] {
  return refToRanges(sheet.name, ref).flatMap((range) => rowsIn(sheet, range));
}

/** Numbers across a whole ref — parts walked in order, non-numbers skipped. */
export function numbersOfRef(sheet: GridSheet, ref: string): number[] {
  return refToRanges(sheet.name, ref).flatMap((range) => numbersIn(sheet, range));
}

export function isSingleCell(range: GridRange): boolean {
  return range.r1 === range.r2 && range.c1 === range.c2;
}

/** Normalised, so a drag upwards or leftwards behaves like one downwards. */
export function makeRange(
  sheet: string, ar: number, ac: number, br: number, bc: number,
): GridRange {
  return {
    sheet,
    r1: Math.min(ar, br), c1: Math.min(ac, bc),
    r2: Math.max(ar, br), c2: Math.max(ac, bc),
  };
}

export function inRange(range: GridRange, row: number, col: number): boolean {
  return row >= range.r1 && row <= range.r2 && col >= range.c1 && col <= range.c2;
}

export function cellAt(sheet: GridSheet, row: number, col: number): GridValue {
  return sheet.values[row - 1]?.[col - 1] ?? null;
}

/** Numbers in a range, in reading order. Non-numeric cells are SKIPPED — the
 *  same rule as the backend, so the preview cannot disagree with the result. */
export function numbersIn(sheet: GridSheet, range: GridRange): number[] {
  const out: number[] = [];
  for (let r = range.r1; r <= range.r2; r++) {
    for (let c = range.c1; c <= range.c2; c++) {
      const n = toNumber(cellAt(sheet, r, c));
      if (n !== null) out.push(n);
    }
  }
  return out;
}

/** Mirrors backend coerce_number: "1 234,5" and Uzbek formatting included. */
export function toNumber(value: GridValue): number | null {
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  if (typeof value !== "string") return null;
  const cleaned = value.replace(/\s/g, "").replace(",", ".").replace(/%$/, "");
  if (!cleaned) return null;
  const n = Number(cleaned);
  return Number.isFinite(n) ? n : null;
}

/** Excel's stored value as the file shows it. 0.927 with "0.0%" is "92,7%". */
export function display(value: GridValue, format?: string): string {
  if (value === null || value === undefined) return "";
  if (typeof value !== "number") return String(value);
  if (format && format.includes("%")) {
    const decimals = (format.split(".")[1]?.match(/0/g) || []).length;
    return `${(value * 100).toFixed(decimals).replace(".", ",")}%`;
  }
  return String(value).replace(".", ",");
}

/** {"A1:C1" → the range} so a merged banner row draws as one cell. */
export function mergeMap(sheet: GridSheet): Map<string, GridRange> {
  const out = new Map<string, GridRange>();
  for (const ref of sheet.merges) {
    const [from, to] = ref.split(":");
    const parse = (s: string) => {
      const m = /^([A-Z]+)(\d+)$/.exec(s);
      if (!m) return null;
      let col = 0;
      for (const ch of m[1]) col = col * 26 + (ch.charCodeAt(0) - 64);
      return { row: Number(m[2]), col };
    };
    const a = parse(from);
    const b = parse(to ?? from);
    if (!a || !b) continue;
    out.set(`${a.row}:${a.col}`, makeRange(sheet.name, a.row, a.col, b.row, b.col));
  }
  return out;
}
