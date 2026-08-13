"use client";

/**
 * «Topshiriq manbalari» — per-source rollup on the dashboard.
 *
 * Every cell is a link, not a number: the source name opens all of its tasks,
 * a bucket cell opens just that bucket. Backend and client share one bucket
 * vocabulary (`TaskSourceBucket`), so a cell that reads "7" always opens
 * seven rows.
 *
 * Row order is the admin's drag-and-drop order from /admin/task-sources —
 * the API already returns the rows sorted, so this component never re-sorts.
 */

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { tasksApi } from "@hokimiyat/shared/api";
import type { TaskSourceStat, TaskSourceBucket } from "@hokimiyat/shared/types";

import { MSIcon } from "@/components/ui/ms-icon";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

// Glassmorphic shell: a soft colour wash behind a blurred, semi-transparent
// surface. The wash is what makes the glass read as glass — a flat white card
// with `backdrop-blur` has nothing to refract.
const CARD =
  "relative overflow-hidden rounded-[24px] border border-white/50 dark:border-white/10 " +
  "bg-gradient-to-br from-white/80 via-white/60 to-white/40 " +
  "dark:from-white/[.10] dark:via-white/[.06] dark:to-white/[.03] " +
  "backdrop-blur-2xl shadow-[0_20px_60px_-24px_rgba(20,24,60,.45)]";

// Column order matches the ask: jami → bajarilgan → jarayonda → yangi →
// muddati o'tgan. Each carries its own accent so a leader can scan a column
// without reading the header again.
const COLUMNS: {
  key: Exclude<TaskSourceBucket, "total"> | "total";
  label: string;
  text: string;
  bg: string;
}[] = [
  {
    key: "total",
    label: "Jami",
    text: "text-[#343C6A] dark:text-foreground",
    bg: "bg-white/60 dark:bg-white/10 ring-1 ring-inset ring-[#343C6A]/15 dark:ring-white/15",
  },
  {
    key: "completed",
    label: "Bajarilgan",
    text: "text-[#047857] dark:text-[#34D399]",
    bg: "bg-gradient-to-b from-[#059669]/20 to-[#059669]/10 ring-1 ring-inset ring-[#059669]/30",
  },
  {
    key: "in_review",
    label: "Tekshiruvda",
    text: "text-[#B45309] dark:text-[#FBBF24]",
    bg: "bg-gradient-to-b from-[#F59E0B]/20 to-[#F59E0B]/10 ring-1 ring-inset ring-[#F59E0B]/30",
  },
  {
    key: "in_progress",
    label: "Jarayonda",
    text: "text-[#1D4ED8] dark:text-[#60A5FA]",
    bg: "bg-gradient-to-b from-[#2563EB]/20 to-[#2563EB]/10 ring-1 ring-inset ring-[#2563EB]/30",
  },
  {
    key: "new",
    label: "Yangi",
    text: "text-[#6D28D9] dark:text-[#A78BFA]",
    bg: "bg-gradient-to-b from-[#7C3AED]/20 to-[#7C3AED]/10 ring-1 ring-inset ring-[#7C3AED]/30",
  },
  {
    key: "overdue",
    label: "Muddati o'tgan",
    text: "text-[#BE123C] dark:text-[#FB7185]",
    bg: "bg-gradient-to-b from-[#BE123C]/20 to-[#BE123C]/10 ring-1 ring-inset ring-[#BE123C]/30",
  },
];

function detailHref(row: TaskSourceStat, bucket: TaskSourceBucket) {
  // The "Boshqa" row has no id — its drill-down is keyed by the literal
  // "none", which the detail page translates back into "no source".
  const id = row.source_id ?? "none";
  return `/dashboard/task-sources/${id}?bucket=${bucket}`;
}

export function TaskSourceStatsTable() {
  const { data, isLoading } = useQuery({
    queryKey: ["tasks", "source-stats"],
    queryFn: () =>
      tasksApi.sourceStats().then((r) => r.data.items as TaskSourceStat[]),
  });

  if (isLoading) return <Skeleton className="h-72 rounded-[24px]" />;

  const rows = data ?? [];
  if (rows.length === 0) return null;

  // Footer totals let the table stand alone as a summary — otherwise the
  // reader has to add five columns in their head to sanity-check it.
  const totals = rows.reduce(
    (acc, r) => ({
      total: acc.total + r.total,
      completed: acc.completed + r.completed,
      in_review: acc.in_review + r.in_review,
      in_progress: acc.in_progress + r.in_progress,
      new: acc.new + r.new,
      overdue: acc.overdue + r.overdue,
    }),
    { total: 0, completed: 0, in_review: 0, in_progress: 0, new: 0, overdue: 0 },
  );

  return (
    <Card className={CARD}>
      {/* Colour blobs behind the glass — they are what the blur refracts. */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 -left-16 h-64 w-64 rounded-full bg-[#396AFF]/25 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-28 -right-10 h-64 w-64 rounded-full bg-[#7C3AED]/20 blur-3xl"
      />

      <CardContent className="relative p-5 sm:p-7">
        <div className="flex items-center gap-3 mb-5 flex-wrap">
          <span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-[#396AFF] to-[#7C3AED] shadow-[0_8px_20px_-8px_rgba(57,106,255,.9)]">
            <MSIcon name="source" className="h-6 w-6 text-white" />
          </span>
          <span className="text-xl sm:text-2xl font-extrabold tracking-tight text-[#343C6A] dark:text-foreground">
            Topshiriqlar
          </span>
          <span className="ml-auto rounded-full border border-white/60 dark:border-white/10 bg-white/50 dark:bg-white/10 px-3 py-1.5 text-[13px] font-medium text-muted-foreground backdrop-blur-sm">
            Raqamni bosing — topshiriqlar ochiladi
          </span>
        </div>

        <div className="overflow-x-auto -mx-1 px-1">
          <table className="w-full min-w-[720px] border-separate border-spacing-y-2.5">
            <thead>
              <tr>
                <th className="text-left text-[13px] font-bold uppercase tracking-wide text-muted-foreground pb-2 pl-4">
                  Topshiriq manbaasi
                </th>
                {COLUMNS.map((c) => (
                  <th
                    key={c.key}
                    className={cn(
                      "text-center text-[13px] font-bold uppercase tracking-wide pb-2 px-2",
                      c.text,
                    )}
                  >
                    {c.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.source_id ?? "none"} className="group">
                  <td className="rounded-l-[16px] border-y border-l border-white/50 dark:border-white/10 bg-white/45 dark:bg-white/[.06] group-hover:bg-white/75 dark:group-hover:bg-white/[.12] backdrop-blur-md transition-colors py-3.5 pl-4 pr-3">
                    <Link
                      href={detailHref(row, "total")}
                      prefetch={false}
                      className="flex items-center gap-2.5 min-w-0 text-[16px] font-bold text-[#343C6A] dark:text-foreground hover:text-[#396AFF] hover:underline underline-offset-4"
                    >
                      <span
                        className="h-7 w-1.5 rounded-full bg-gradient-to-b from-[#396AFF] to-[#7C3AED] shrink-0"
                        aria-hidden="true"
                      />
                      <span className="truncate">{row.source_name}</span>
                    </Link>
                  </td>
                  {COLUMNS.map((c, i) => {
                    const value = row[c.key];
                    return (
                      <td
                        key={c.key}
                        className={cn(
                          "border-y border-white/50 dark:border-white/10 bg-white/45 dark:bg-white/[.06] group-hover:bg-white/75 dark:group-hover:bg-white/[.12] backdrop-blur-md transition-colors text-center px-2 py-3.5",
                          i === COLUMNS.length - 1 &&
                            "rounded-r-[16px] border-r pr-4",
                        )}
                      >
                        {value === 0 ? (
                          <span className="inline-flex min-w-[52px] justify-center text-xl font-bold tabular-nums text-muted-foreground/40">
                            0
                          </span>
                        ) : (
                          <Link
                            href={detailHref(row, c.key)}
                            prefetch={false}
                            className={cn(
                              "inline-flex min-w-[52px] justify-center rounded-2xl px-3.5 py-1.5 text-xl font-black tabular-nums shadow-sm backdrop-blur-sm transition-transform hover:scale-110",
                              c.bg,
                              c.text,
                            )}
                          >
                            {value}
                          </Link>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <td className="rounded-l-[16px] border-y border-l border-white/60 dark:border-white/15 bg-gradient-to-r from-[#396AFF]/12 to-transparent backdrop-blur-md pl-4 pr-3 py-3.5 text-[14px] font-extrabold uppercase tracking-wide text-[#343C6A] dark:text-foreground">
                  Jami
                </td>
                {COLUMNS.map((c, i) => (
                  <td
                    key={c.key}
                    className={cn(
                      "border-y border-white/60 dark:border-white/15 bg-gradient-to-r from-[#396AFF]/12 to-transparent backdrop-blur-md px-2 py-3.5 text-center text-2xl font-black tabular-nums",
                      i === COLUMNS.length - 1 &&
                        "rounded-r-[16px] border-r pr-4",
                      c.text,
                    )}
                  >
                    {totals[c.key]}
                  </td>
                ))}
              </tr>
            </tfoot>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}
