"use client";

import { useMemo } from "react";
import { ymd } from "@/lib/businessCalendar";
import type { ActivityDay, StaffRange } from "@/lib/staffApi";

type Props = {
  days: ActivityDay[];
  range: StaffRange;
  compact?: boolean;
};

/** Five filled buckets plus a distinct empty state. */
function bucketOf(score: number, max: number): number {
  if (score <= 0) return 0;
  if (max <= 0) return 1;
  const ratio = score / max;
  if (ratio <= 0.25) return 1;
  if (ratio <= 0.5) return 2;
  if (ratio <= 0.75) return 3;
  if (ratio < 1) return 4;
  return 5;
}

// Empty is an outline, never the palest fill — "no data" must not read as
// "barely worked".
const BUCKET_CLASS = [
  "bg-transparent border border-slate-200 dark:border-slate-700",
  "bg-sky-100 dark:bg-sky-950",
  "bg-sky-300 dark:bg-sky-800",
  "bg-sky-500 dark:bg-sky-600",
  "bg-sky-700 dark:bg-sky-400",
  "bg-sky-900 dark:bg-sky-200",
];

export function ActivityHeatmap({ days, range, compact = false }: Props) {
  const { cells, max } = useMemo(() => {
    const byDay = new Map(days.map((d) => [d.day, d]));
    const out: { key: string; day: ActivityDay | null }[] = [];
    const today = new Date();
    for (let i = range - 1; i >= 0; i--) {
      const d = new Date(today);
      d.setDate(d.getDate() - i);
      // Local calendar day, not UTC: the backend buckets activity days via
      // `AT TIME ZONE 'Asia/Tashkent'`. `toISOString()` shifts to UTC first,
      // so between 00:00-04:59 Tashkent time it returns yesterday's date and
      // the newest day's cell would miss `byDay` and render as empty.
      const key = ymd(d);
      out.push({ key, day: byDay.get(key) ?? null });
    }
    return { cells: out, max: Math.max(0, ...days.map((d) => d.score)) };
  }, [days, range]);

  const size = compact ? "h-2 w-2" : "h-3 w-3";

  return (
    <div className="max-w-full overflow-x-auto">
      <div
        className="grid grid-flow-col gap-[3px]"
        style={{ gridTemplateRows: "repeat(7, minmax(0, 1fr))" }}
        role="img"
        aria-label={`So'nggi ${range} kunlik faollik`}
      >
        {cells.map(({ key, day }) => {
          const score = day?.score ?? 0;
          const title = day
            ? `${key}: ${score} ball, ${day.count} amal`
            : `${key}: ma'lumot yo'q`;
          return (
            <div
              key={key}
              title={title}
              className={`${size} rounded-[2px] ${BUCKET_CLASS[bucketOf(score, max)]}`}
            />
          );
        })}
      </div>
    </div>
  );
}
