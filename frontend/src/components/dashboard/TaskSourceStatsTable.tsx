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

const CARD =
  "bg-card rounded-[20px] shadow-[0_12px_32px_-20px_rgba(20,24,60,.28)] border border-border/40";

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
    bg: "bg-muted",
  },
  {
    key: "completed",
    label: "Bajarilgan",
    text: "text-[#059669]",
    bg: "bg-[#059669]/10",
  },
  {
    key: "in_progress",
    label: "Jarayonda",
    text: "text-[#2563EB]",
    bg: "bg-[#2563EB]/10",
  },
  { key: "new", label: "Yangi", text: "text-[#7C3AED]", bg: "bg-[#7C3AED]/10" },
  {
    key: "overdue",
    label: "Muddati o'tgan",
    text: "text-[#BE123C]",
    bg: "bg-[#BE123C]/10",
  },
];

function detailHref(row: TaskSourceStat, bucket: TaskSourceBucket) {
  // The "Manbasiz" row has no id — its drill-down is keyed by the literal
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

  if (isLoading) return <Skeleton className="h-64 rounded-[20px]" />;

  const rows = data ?? [];
  if (rows.length === 0) return null;

  // Footer totals let the table stand alone as a summary — otherwise the
  // reader has to add five columns in their head to sanity-check it.
  const totals = rows.reduce(
    (acc, r) => ({
      total: acc.total + r.total,
      completed: acc.completed + r.completed,
      in_progress: acc.in_progress + r.in_progress,
      new: acc.new + r.new,
      overdue: acc.overdue + r.overdue,
    }),
    { total: 0, completed: 0, in_progress: 0, new: 0, overdue: 0 },
  );

  return (
    <Card className={CARD}>
      <CardContent className="p-5 sm:p-6">
        <div className="flex items-center gap-2 mb-4">
          <MSIcon name="source" className="h-5 w-5 text-[#396AFF]" />
          <span className="text-base font-bold text-[#343C6A] dark:text-foreground">
            Topshiriq manbalari
          </span>
          <span className="ml-auto text-[11px] text-muted-foreground">
            Raqamni bosing — topshiriqlar ochiladi
          </span>
        </div>

        <div className="overflow-x-auto -mx-1 px-1">
          <table className="w-full min-w-[640px] border-separate border-spacing-y-1.5">
            <thead>
              <tr>
                <th className="text-left text-[11px] font-semibold uppercase tracking-wide text-muted-foreground pb-1.5 pl-3">
                  Topshiriq manbaasi
                </th>
                {COLUMNS.map((c) => (
                  <th
                    key={c.key}
                    className="text-center text-[11px] font-semibold uppercase tracking-wide text-muted-foreground pb-1.5 px-1"
                  >
                    {c.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.source_id ?? "none"} className="group">
                  <td className="rounded-l-[12px] bg-muted/25 group-hover:bg-muted/50 transition-colors py-2.5 pl-3 pr-2">
                    <Link
                      href={detailHref(row, "total")}
                      className="flex items-center gap-2 min-w-0 text-[13.5px] font-semibold text-[#343C6A] dark:text-foreground hover:text-[#396AFF] hover:underline underline-offset-2"
                    >
                      <span
                        className="h-6 w-1 rounded-full bg-[#396AFF] shrink-0"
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
                          "bg-muted/25 group-hover:bg-muted/50 transition-colors text-center px-1 py-2.5",
                          i === COLUMNS.length - 1 && "rounded-r-[12px] pr-3",
                        )}
                      >
                        {value === 0 ? (
                          <span className="inline-flex min-w-[40px] justify-center text-sm font-semibold text-muted-foreground/50">
                            0
                          </span>
                        ) : (
                          <Link
                            href={detailHref(row, c.key)}
                            className={cn(
                              "inline-flex min-w-[40px] justify-center rounded-full px-2.5 py-1 text-sm font-extrabold tabular-nums transition-transform hover:scale-105",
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
                <td className="pt-2.5 pl-3 text-[12px] font-bold uppercase tracking-wide text-muted-foreground">
                  Jami
                </td>
                {COLUMNS.map((c) => (
                  <td
                    key={c.key}
                    className={cn(
                      "pt-2.5 px-1 text-center text-sm font-extrabold tabular-nums",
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
