"use client";

/**
 * Shared pieces for the three permission tabs (roles, departments, users).
 *
 * The catalog runs to ~90 permissions across 17 categories, which is far too
 * much for one flat table. Every tab therefore gets the same treatment: a
 * search box, collapsible category sections, and one set of tri-state controls.
 */

import {
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { MSIcon } from "@/components/ui/ms-icon";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import type { PermissionEntry } from "@/lib/permissionsApi";

// ---------------------------------------------------------------------------
// Category labels
// ---------------------------------------------------------------------------

/**
 * Display names for catalog categories. The `category` column is inconsistent
 * — some rows already hold an Uzbek phrase, others a bare slug — so this maps
 * everything to one style. Unknown categories fall through to the raw value,
 * which keeps a newly seeded category visible instead of blank.
 */
const CATEGORY_LABELS: Record<string, string> = {
  nav: "Yon menyu",
  admin: "Administrator",
  task: "Topshiriqlar",
  Muammolar: "Muammolar",
  "AI Hokimlik": "AI Hokimlik",
  initiative: "Tashabbuslar",
  dashboard: "Dashboard",
  majlis: "Majlislar",
  blocker: "To'siqlar",
  report: "Hisobotlar",
  report_template: "Hisobot shablonlari",
  startup: "Startaplar",
  staff: "Xodimlar",
  org_tree: "Tashkiliy daraxt",
  region: "Hudud tahlili",
  recurrence: "Takrorlanuvchi",
  virtual_office: "Virtual ofis",
};

export function categoryLabel(category: string): string {
  return CATEGORY_LABELS[category] ?? category;
}

/**
 * Sidebar permissions first — they are what an admin reaches for most often —
 * then the rest alphabetically by display label.
 */
function categoryRank(category: string): [number, string] {
  return [category === "nav" ? 0 : 1, categoryLabel(category)];
}

export function groupByCategory(
  perms: PermissionEntry[],
): Array<[string, PermissionEntry[]]> {
  const map = new Map<string, PermissionEntry[]>();
  for (const p of perms) {
    const list = map.get(p.category) ?? [];
    list.push(p);
    map.set(p.category, list);
  }
  return Array.from(map.entries()).sort((a, b) => {
    const [ra, la] = categoryRank(a[0]);
    const [rb, lb] = categoryRank(b[0]);
    return ra - rb || la.localeCompare(lb, "uz");
  });
}

// ---------------------------------------------------------------------------
// Search
// ---------------------------------------------------------------------------

/**
 * Filter by permission key, Uzbek label or category name. Matching is
 * case-insensitive and accent-naive, which is fine for this catalog.
 */
export function filterPermissions(
  perms: PermissionEntry[],
  query: string,
): PermissionEntry[] {
  const q = query.trim().toLowerCase();
  if (!q) return perms;
  return perms.filter(
    (p) =>
      p.key.toLowerCase().includes(q) ||
      p.label_uz.toLowerCase().includes(q) ||
      categoryLabel(p.category).toLowerCase().includes(q),
  );
}

export function SearchBox({
  value,
  onChange,
  resultCount,
}: {
  value: string;
  onChange: (v: string) => void;
  resultCount: number;
}) {
  return (
    <div className="relative flex-1 min-w-[200px]">
      <MSIcon
        name="search"
        className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground text-[18px] pointer-events-none"
      />
      <Input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="Ruxsat nomi yoki kaliti bo'yicha qidirish..."
        className="pl-9 pr-16 h-9"
        aria-label="Ruxsatlarni qidirish"
      />
      {value && (
        <span className="absolute right-2.5 top-1/2 -translate-y-1/2 text-xs text-muted-foreground tabular-nums">
          {resultCount}
        </span>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Collapsible category section
// ---------------------------------------------------------------------------

/**
 * Tracks which categories are open. Everything starts collapsed except the
 * sidebar group, so the page opens as a short list of headings rather than a
 * ninety-row wall. A live search overrides this and expands every match.
 */
export function useCollapsedCategories(initialOpen: string[] = ["nav"]) {
  const [open, setOpen] = useState<Set<string>>(new Set(initialOpen));

  const toggle = (category: string) =>
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(category)) next.delete(category);
      else next.add(category);
      return next;
    });

  const openAll = (categories: string[]) => setOpen(new Set(categories));
  const collapseAll = () => setOpen(new Set());

  return { open, toggle, openAll, collapseAll };
}

export function CategorySection({
  category,
  count,
  isOpen,
  onToggle,
  columns,
  bulkCells,
  children,
}: {
  category: string;
  count: number;
  isOpen: boolean;
  onToggle: () => void;
  /** Total table columns, so the header row can span the full width. */
  columns: number;
  /**
   * Optional per-column bulk controls, rendered inside the category header
   * aligned with the columns they act on. The roles tab uses this to toggle a
   * whole category for one role; tabs without such an action omit it and the
   * heading simply spans the table.
   */
  bulkCells?: ReactNode[];
  children: ReactNode;
}) {
  const hasBulk = !!bulkCells?.length;

  return (
    <>
      <tr className="border-t border-border bg-muted/40">
        <td className="p-0" colSpan={hasBulk ? 1 : columns}>
          <button
            type="button"
            onClick={onToggle}
            aria-expanded={isOpen}
            className="flex w-full items-center gap-2 px-3 py-2 text-left transition-colors hover:bg-muted/70"
          >
            <MSIcon
              name={isOpen ? "expand_more" : "chevron_right"}
              className="text-[18px] text-muted-foreground"
            />
            <span className="text-xs font-semibold uppercase tracking-wide">
              {categoryLabel(category)}
            </span>
            <span className="rounded-full bg-background px-1.5 py-0.5 text-[11px] font-medium text-muted-foreground tabular-nums">
              {count}
            </span>
          </button>
        </td>
        {bulkCells}
      </tr>
      {isOpen && children}
    </>
  );
}

// ---------------------------------------------------------------------------
// Permission label cell
// ---------------------------------------------------------------------------

export function PermissionCell({ perm }: { perm: PermissionEntry }) {
  return (
    <td className="px-3 py-2 align-top">
      <div className="font-medium leading-tight">{perm.label_uz}</div>
      {/* The table is fixed-layout, so a long key must wrap rather than push
          the column wider than its share. */}
      <div className="mt-0.5 break-all font-mono text-[11px] text-muted-foreground">
        {perm.key}
      </div>
    </td>
  );
}

// ---------------------------------------------------------------------------
// Tri-state override control
// ---------------------------------------------------------------------------

export type OverrideState = "default" | "grant" | "deny";

const STATE_STYLES: Record<OverrideState, string> = {
  default: "bg-primary text-primary-foreground border-primary",
  grant: "bg-emerald-600 text-white border-emerald-600",
  deny: "bg-destructive text-destructive-foreground border-destructive",
};

export function TriStateControl({
  value,
  onChange,
  defaultLabel = "Default",
}: {
  value: OverrideState;
  onChange: (s: OverrideState) => void;
  /** Roles tab says "Default"; the department tab says "Rolga ko'ra". */
  defaultLabel?: string;
}) {
  const options: Array<[OverrideState, string]> = [
    ["default", defaultLabel],
    ["grant", "Ruxsat"],
    ["deny", "Inkor"],
  ];

  return (
    <div className="inline-flex overflow-hidden rounded-md border border-input">
      {options.map(([state, label], i) => (
        <button
          key={state}
          type="button"
          onClick={() => onChange(state)}
          aria-pressed={value === state}
          className={cn(
            "px-2.5 py-1 text-xs font-medium transition-colors",
            i > 0 && "border-l border-input",
            value === state
              ? STATE_STYLES[state]
              : "bg-background text-muted-foreground hover:bg-muted",
          )}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Shared chrome
// ---------------------------------------------------------------------------

export function EmptyState({ message }: { message: string }) {
  return (
    <div className="flex h-32 items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
      {message}
    </div>
  );
}

export function LoadingState() {
  return (
    <div className="flex h-32 items-center justify-center text-sm text-muted-foreground">
      Yuklanmoqda...
    </div>
  );
}

export function NoSearchResults({ query }: { query: string }) {
  return (
    <div className="flex h-24 items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
      &laquo;{query}&raquo; bo&apos;yicha ruxsat topilmadi
    </div>
  );
}

/** Expand-all / collapse-all pair, shown beside the search box. */
export function CollapseControls({
  onExpandAll,
  onCollapseAll,
}: {
  onExpandAll: () => void;
  onCollapseAll: () => void;
}) {
  return (
    <div className="flex shrink-0 items-center gap-1">
      <button
        type="button"
        onClick={onExpandAll}
        className="rounded px-2 py-1 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
      >
        Hammasini ochish
      </button>
      <button
        type="button"
        onClick={onCollapseAll}
        className="rounded px-2 py-1 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
      >
        Yopish
      </button>
    </div>
  );
}

/**
 * Sticky toolbar holding search, collapse controls and the save button.
 * Stays put while a long category list scrolls underneath it.
 *
 * It publishes its own height as `--perm-toolbar-h` on the wrapper, so the
 * sticky table header below can offset itself by exactly that much. Measuring
 * beats a hard-coded offset here because the toolbar wraps to a second line on
 * narrow windows, and a stale offset would let rows scroll into view above the
 * header.
 */
export function Toolbar({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement | null>(null);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    // Write the variable on the scroll container that wraps both the toolbar
    // and the table, so the sticky <thead> inside can read it.
    const host = el.closest<HTMLElement>("[data-perm-panel]") ?? el.parentElement;
    if (!host) return;
    // offsetHeight, not contentRect.height — the latter excludes the toolbar's
    // bottom border, which would leave a 1px gap for rows to show through.
    const sync = () =>
      host.style.setProperty("--perm-toolbar-h", `${el.offsetHeight}px`);

    sync(); // before first paint, so the header never starts at offset 0
    const observer = new ResizeObserver(sync);
    observer.observe(el);
    return () => {
      observer.disconnect();
      host.style.removeProperty("--perm-toolbar-h");
    };
  }, []);

  return (
    <div
      ref={ref}
      className="sticky top-0 z-20 flex flex-wrap items-center gap-2 border-b bg-background py-2"
    >
      {children}
    </div>
  );
}

/**
 * Wrapper each tab puts around its toolbar + table. Carries the measured
 * toolbar height for the sticky header below it.
 */
export function PermissionPanel({ children }: { children: ReactNode }) {
  return (
    <div data-perm-panel className="space-y-3">
      {children}
    </div>
  );
}

/** Hook wiring search text to the filtered + grouped catalog. */
export function useFilteredCatalog(catalog: PermissionEntry[], query: string) {
  return useMemo(() => {
    const filtered = filterPermissions(catalog, query);
    return { filtered, groups: groupByCategory(filtered) };
  }, [catalog, query]);
}
