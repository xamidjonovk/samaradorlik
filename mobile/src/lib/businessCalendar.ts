import type { Holiday, WorkConfig } from "@hokimiyat/shared/types";

export const DEFAULT_WORK_CONFIG: WorkConfig = {
  work_start_hour: 9,
  work_end_hour: 18,
  work_days: [0, 1, 2, 3, 4],
  timezone: "Asia/Tashkent",
};

export function jsDayToBackend(jsDay: number): number {
  return (jsDay + 6) % 7;
}

export function ymd(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export interface HolidayIndex {
  fixed: Map<string, Holiday>;
  recurring: Map<string, Holiday>;
}

export function indexHolidays(holidays: Holiday[]): HolidayIndex {
  const fixed = new Map<string, Holiday>();
  const recurring = new Map<string, Holiday>();
  for (const h of holidays) {
    if (h.is_recurring) {
      const mmdd = h.holiday_date.slice(5);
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
