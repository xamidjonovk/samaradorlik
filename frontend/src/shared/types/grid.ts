/** The uploaded sheet as it sits in the file — see backend grid.py. */

export type GridValue = string | number | boolean | null;

export interface GridSheet {
  name: string;
  /** The TRUE size in the file, so the UI can say what it is not showing. */
  n_rows: number;
  n_cols: number;
  /** What was actually returned, after the cap. */
  rows: number;
  cols: number;
  truncated: boolean;
  /** Row-major. Numbers stay numbers; blank cells are null. */
  values: GridValue[][];
  /**
   * Sparse: only cells whose number_format is not "General". Presentation is
   * the client's job — a percent cell arrives as 0.927 with "0.0%", because
   * formatting server-side would mean the number the user picks and the
   * number compute() reads had both passed through a lossy string.
   */
  formats: Record<string, string>;
  merges: string[];
  error: string | null;
}

export interface GridWorkbook {
  sheets: GridSheet[];
  sheet_names: string[];
  truncated: boolean;
  /** Sheets the parser could not read. Silence here looks like an ignored instruction. */
  note: string | null;
}

/** A rectangular selection, 1-based and inclusive, already normalised. */
export interface GridRange {
  sheet: string;
  r1: number;
  c1: number;
  r2: number;
  c2: number;
}

export type SlotAction = "cell" | "min" | "max" | "avg";
export type RankAction = "top" | "bottom";
export type FilterOp = "gt" | "lt" | "eq";
export type SourceAction = SlotAction | RankAction | "list" | "filter";

export interface SpecSource {
  sheet: string;
  /**
   * One rectangle, or a UNION of them: "B5", "B4:B12", "B5,B7,B11".
   *
   * Districts worth showing are rarely adjacent, and dragging one rectangle
   * over them drags in the rows between. The parts are stored in file order;
   * see backend grid.parse_parts, which also refuses parts of different
   * widths — ragged rows would make "one value per row" mean something
   * different per part.
   */
  ref: string;
  action: SourceAction;
  limit?: number;
  /** `filter` only: the comparison and the value to compare against. */
  op?: FilterOp;
  operand?: string;
}

export type SpecLabel =
  | { mode: "text"; text: string }
  | { mode: "ref"; source: SpecSource };

export interface SpecSlot {
  label: SpecLabel;
  value: SpecSource;
  color: string;
  /**
   * Unit of measurement — TYPED, like the label. A unit is the user's word
   * for what the file's number counts, so it follows the same rule: headings
   * and units are theirs, figures are the file's.
   *
   * It may carry a SCALE ("mlrd so'm"), which makes the renderer divide by
   * 1e9. That changes the number on screen, so the editor shows the formatted
   * result live rather than letting a typed unit rescale things quietly.
   */
  unit?: string;
}

export interface SlotGridElement {
  title: string;
  cols: number;
  rows: number;
  slots: SpecSlot[];
  mini_table?: TableElement | null;
}

/**
 * One column of a Mini jadval.
 *
 * The label is TYPED — a heading is the user's words — and the range plus the
 * action are what produce the rows. Nobody is asked how many rows the table
 * has, because the action already says: an aggregate gives one, a top-N gives
 * N, a whole range gives however many rows were dragged.
 */
export interface TableColumn {
  label: string;
  source: SpecSource;
  color: string;
  /** Per COLUMN, not per cell — see SpecSlot.unit for the scale caveat. */
  unit?: string;
}

export interface TableElement {
  title: string;
  direction: "best" | "worst";
  columns: TableColumn[];
}

export interface TicketElement {
  title: string;
  slot: SpecSlot;
}

export interface RankingElement {
  title: string;
  names: SpecSource;
  values: SpecSource;
  direction: "best" | "worst";
  limit: number;
  color: string;
  /** One unit for the whole element — a ranking is ONE range of figures,
   *  unlike a banner where each slot is its own kind of number. */
  unit?: string;
}

export interface CellSpec {
  version: number;
  banners: SlotGridElement[];
  kpis: TicketElement[];
  tables: TableElement[];
  highlights: RankingElement[];
}

export const EMPTY_SPEC: CellSpec = {
  version: 3,
  banners: [],
  kpis: [],
  tables: [],
  highlights: [],
};
