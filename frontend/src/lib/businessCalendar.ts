import type { Holiday, WorkConfig } from "@hokimiyat/shared/types";

export const DEFAULT_WORK_CONFIG: WorkConfig = {
  work_start_hour: 9,
  work_end_hour: 18,
  work_days: [0, 1, 2, 3, 4],
  timezone: "Asia/Tashkent",
};

// JS Date.getDay(): 0=Sun..6=Sat. Backend: 0=Mon..6=Sun. Convert.
export function jsDayToBackend(jsDay: number): number {
  return (jsDay + 6) % 7;
}

export function ymd(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

// Uzbek (latin) month names. Hardcoded so output is readable and consistent
// regardless of the browser's ICU/CLDR data — some runtimes render uz-UZ short
// months as "M01".."M12" via toLocaleDateString.
export const UZ_MONTHS = [
  "yanvar", "fevral", "mart", "aprel", "may", "iyun",
  "iyul", "avgust", "sentyabr", "oktyabr", "noyabr", "dekabr",
] as const;

/** Format a date with a human-readable Uzbek month, e.g. "29-iyun", "29-iyun, 2026 14:05". */
export function formatUzDate(
  input: Date | string | number,
  opts: { year?: boolean; time?: boolean } = {},
): string {
  const d = input instanceof Date ? input : new Date(input);
  if (Number.isNaN(d.getTime())) return "—";
  let out = `${d.getDate()}-${UZ_MONTHS[d.getMonth()]}`;
  if (opts.year) out += `, ${d.getFullYear()}`;
  if (opts.time) {
    out += ` ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  }
  return out;
}

export interface HolidayIndex {
  fixed: Map<string, Holiday>; // YYYY-MM-DD
  recurring: Map<string, Holiday>; // MM-DD
}

export function indexHolidays(holidays: Holiday[]): HolidayIndex {
  const fixed = new Map<string, Holiday>();
  const recurring = new Map<string, Holiday>();
  for (const h of holidays) {
    if (h.is_recurring) {
      const mmdd = h.holiday_date.slice(5); // "MM-DD"
      recurring.set(mmdd, h);
    } else {
      fixed.set(h.holiday_date, h);
    }
  }
  return { fixed, recurring };
}

export function holidayFor(date: Date, idx: HolidayIndex): Holiday | null {
  const key = ymd(date);
  const f = idx.fixed.get(key);
  if (f) return f;
  const r = idx.recurring.get(key.slice(5));
  return r ?? null;
}

export function isWorkDay(date: Date, cfg: WorkConfig, idx: HolidayIndex): boolean {
  const backendDay = jsDayToBackend(date.getDay());
  if (!cfg.work_days.includes(backendDay)) return false;
  if (holidayFor(date, idx)) return false;
  return true;
}

/**
 * Business days between two dates (inclusive start day if work day, exclusive end).
 * Returns negative if `to` is before `from`.
 */
export function businessDaysBetween(
  from: Date,
  to: Date,
  cfg: WorkConfig,
  idx: HolidayIndex,
): number {
  const a = new Date(from.getFullYear(), from.getMonth(), from.getDate());
  const b = new Date(to.getFullYear(), to.getMonth(), to.getDate());
  if (a.getTime() === b.getTime()) return 0;
  const forward = b > a;
  const step = forward ? 1 : -1;
  let count = 0;
  const cur = new Date(a);
  while (cur.getTime() !== b.getTime()) {
    cur.setDate(cur.getDate() + step);
    if (isWorkDay(cur, cfg, idx)) count += step;
  }
  return count;
}

export function businessDaysUntil(
  deadline: Date,
  cfg: WorkConfig,
  idx: HolidayIndex,
  now: Date = new Date(),
): number {
  return businessDaysBetween(now, deadline, cfg, idx);
}
