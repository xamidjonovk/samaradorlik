"use client";
import type { ReactNode } from "react";
import dynamic from "next/dynamic";
import { useQuery } from "@tanstack/react-query";
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from "recharts";
import { MSIcon } from "@/components/ui/ms-icon";
import { tasksApi } from "@hokimiyat/shared/api";
import { useAuthStore } from "@/store/authStore";
import { useHasPermission } from "@/hooks/use-permissions";

// ECharts-backed map → browser only, lazy so it never weighs down the dashboard
// for users without the widget permission.
const RegionMapWidget = dynamic(
  () => import("@/components/region/RegionMapWidget"),
  { ssr: false, loading: () => <Skeleton className="h-[460px]" /> },
);
// Narx ticker → browser only, lazy so it never weighs down the dashboard
// for users without the widget permission.
const PriceTickerWidget = dynamic(
  () => import("@/components/region/PriceTickerWidget"),
  { ssr: false, loading: () => <Skeleton className="h-10 flex-1 min-w-0" /> },
);
import type { Task, TaskFlagType } from "@hokimiyat/shared/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Skeleton } from "@/components/ui/skeleton";
import { Separator } from "@/components/ui/separator";
import { cn } from "@/lib/utils";
import {
  FLAG_CLASS,
  FLAG_HEX,
  FLAG_LABEL,
  STATUS_HEX,
  STATUS_LABEL,
} from "@/lib/taskStatus";

function KpiCard({
  label,
  value,
  sub,
  barClass,
}: {
  label: string;
  value: number | string;
  sub?: string;
  barClass: string;
}) {
  return (
    <Card className={cn("border-l-4 shadow-sm", barClass)}>
      <CardContent className="p-4">
        <p className="text-xs text-muted-foreground font-medium uppercase tracking-wide">{label}</p>
        <p className="text-3xl font-bold mt-1">{value}</p>
        {sub && <p className="text-xs text-muted-foreground mt-1">{sub}</p>}
      </CardContent>
    </Card>
  );
}

const PRIORITY_VARIANT: Record<string, { label: string; className: string }> = {
  high: { label: "Yuqori", className: "bg-destructive/15 text-destructive hover:bg-destructive/15" },
  medium: { label: "O'rta", className: "bg-yellow-100 text-yellow-700 hover:bg-yellow-100" },
  low: { label: "Past", className: "bg-emerald-100 text-emerald-700 hover:bg-emerald-100" },
};

function SectionTitle({ children }: { children: ReactNode }) {
  return (
    <div className="flex items-center gap-3 pt-2">
      <h2 className="text-sm font-semibold text-foreground shrink-0">{children}</h2>
      <Separator className="flex-1" />
    </div>
  );
}

export default function DashboardPage() {
  const user = useAuthStore((s) => s.user);
  const canRegionMap = useHasPermission("dashboard:region_map");
  const canPriceTicker = useHasPermission("dashboard:price_ticker");

  const { data, isLoading } = useQuery({
    queryKey: ["tasks", "all"],
    queryFn: () => tasksApi.list({ page_size: 200 }).then((r) => r.data.items as Task[]),
  });

  const tasks: Task[] = data ?? [];

  // TASK_FLOW.md §2.1: terminal statuses are excluded from "active" rollups.
  const TERMINAL = new Set(["completed", "cancelled", "archived"]);
  const hasFlag = (t: Task, f: TaskFlagType) =>
    (t.active_flags ?? []).includes(f);

  const total = tasks.length;
  const inProgress = tasks.filter((t) => t.status === "in_progress").length;
  const inReview = tasks.filter((t) => t.status === "in_review").length;
  const completed = tasks.filter((t) => t.status === "completed").length;
  const cancelled = tasks.filter((t) => t.status === "cancelled").length;
  const delayed = tasks.filter(
    (t) => !TERMINAL.has(t.status) && hasFlag(t, "delayed"),
  ).length;
  const blockedFlag = tasks.filter(
    (t) => !TERMINAL.has(t.status) && hasFlag(t, "blocked"),
  ).length;
  const escalated = tasks.filter(
    (t) => !TERMINAL.has(t.status) && hasFlag(t, "escalated"),
  ).length;

  const completionRate = total > 0 ? Math.round((completed / total) * 100) : 0;

  const donutData = Object.entries(
    tasks.reduce<Record<string, number>>((acc, t) => {
      acc[t.status] = (acc[t.status] ?? 0) + 1;
      return acc;
    }, {})
  ).map(([status, count]) => ({
    name: STATUS_LABEL[status as keyof typeof STATUS_LABEL] ?? status,
    value: count,
    status,
  }));

  const urgentTasks = tasks
    .filter((t) => {
      if (!t.deadline || TERMINAL.has(t.status)) return false;
      const ms = new Date(t.deadline).getTime() - Date.now();
      return ms > 0 && ms < 24 * 60 * 60 * 1000;
    })
    .sort((a, b) => new Date(a.deadline!).getTime() - new Date(b.deadline!).getTime())
    .slice(0, 5);

  // TASK_FLOW.md §2.2 + §7: "Kechikkan" list = tasks with active DELAYED flag,
  // not a separate status. Sort by deadline ascending so worst offenders surface.
  const delayedList = tasks
    .filter((t) => !TERMINAL.has(t.status) && hasFlag(t, "delayed"))
    .sort(
      (a, b) =>
        new Date(a.deadline ?? 0).getTime() -
        new Date(b.deadline ?? 0).getTime(),
    )
    .slice(0, 5);

  const escalatedList = tasks
    .filter((t) => !TERMINAL.has(t.status) && hasFlag(t, "escalated"))
    .slice(0, 5);

  if (isLoading) {
    return (
      <div className="p-4 sm:p-6 space-y-6">
        <Skeleton className="h-8 w-48" />
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 sm:gap-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-6">
          <Skeleton className="h-64" />
          <Skeleton className="h-64" />
        </div>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6 space-y-4 sm:space-y-6">
      <div className="flex flex-row items-center gap-4">
        <div className="shrink-0">
          <h1 className="text-xl sm:text-2xl font-bold">Dashboard</h1>
          <p className="text-muted-foreground text-sm mt-1">
            Salom, <span className="font-medium text-foreground">{user?.full_name}</span>
          </p>
        </div>
        {canPriceTicker && (
          <PriceTickerWidget className="flex-1 min-w-0" />
        )}
      </div>

      {canRegionMap && (
        <>
          <SectionTitle>Hududiy tahlil</SectionTitle>
          <RegionMapWidget />
        </>
      )}

      <SectionTitle>Topshiriqlar</SectionTitle>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <KpiCard label="Jami" value={total} barClass="border-l-slate-400" />
        <KpiCard label="Jarayonda" value={inProgress} barClass="border-l-primary" />
        <KpiCard label="Tekshirishda" value={inReview} barClass="border-l-purple-400" />
        <KpiCard
          label="Bajarildi"
          value={completed}
          barClass="border-l-emerald-500"
          sub={`${completionRate}% bajarildi`}
        />
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <KpiCard
          label="Kechikkan (DELAYED)"
          value={delayed}
          barClass="border-l-amber-500"
        />
        <KpiCard
          label="Blokda (BLOCKED)"
          value={blockedFlag}
          barClass="border-l-destructive"
        />
        <KpiCard
          label="Eskalatsiya"
          value={escalated}
          barClass="border-l-orange-500"
        />
        <KpiCard
          label="Bekor qilingan"
          value={cancelled}
          barClass="border-l-rose-400"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-6">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm text-muted-foreground">Holat bo'yicha taqsimot</CardTitle>
          </CardHeader>
          <CardContent>
            {donutData.length > 0 ? (
              <ResponsiveContainer width="100%" height={200}>
                <PieChart>
                  <Pie
                    data={donutData}
                    cx="50%"
                    cy="50%"
                    innerRadius={55}
                    outerRadius={80}
                    dataKey="value"
                    paddingAngle={2}
                  >
                    {donutData.map((entry) => (
                      <Cell
                        key={entry.status}
                        fill={STATUS_HEX[entry.status as keyof typeof STATUS_HEX] ?? "#94a3b8"}
                      />
                    ))}
                  </Pie>
                  <Tooltip formatter={(v, n) => [`${v} ta`, n]} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <p className="text-muted-foreground text-sm text-center py-16">Ma'lumot yo'q</p>
            )}
            <div className="flex flex-wrap gap-2 mt-2">
              {donutData.map((d) => (
                <span key={d.status} className="flex items-center gap-1 text-xs text-muted-foreground">
                  <span
                    className="w-2.5 h-2.5 rounded-full inline-block"
                    style={{
                      background:
                        STATUS_HEX[d.status as keyof typeof STATUS_HEX] ?? "#94a3b8",
                    }}
                  />
                  {d.name} ({d.value})
                </span>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm text-muted-foreground">24 soatda deadline (yaqin)</CardTitle>
          </CardHeader>
          <CardContent>
            {urgentTasks.length === 0 ? (
              <p className="text-muted-foreground text-sm text-center py-16">Hozircha yo'q</p>
            ) : (
              <div className="space-y-2">
                {urgentTasks.map((t) => {
                  const minsLeft = Math.round((new Date(t.deadline!).getTime() - Date.now()) / 60000);
                  return (
                    <div
                      key={t.id}
                      className="flex items-center gap-3 p-2 rounded-lg bg-primary/5 border border-primary/20"
                    >
                      <MSIcon name="schedule" className="h-4 w-4 text-primary animate-pulse shrink-0" />
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium truncate">{t.title}</p>
                        <p className="text-xs text-muted-foreground">{t.assignees[0]?.full_name}</p>
                      </div>
                      <span className="text-xs font-mono text-primary shrink-0">{minsLeft}min</span>
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {delayedList.length > 0 && (
        <Card className="border-amber-300">
          <CardHeader>
            <CardTitle className="text-sm text-amber-700 flex items-center gap-2">
              <MSIcon name="warning" className="h-4 w-4" />
              Kechikkan topshiriqlar (DELAYED flag)
            </CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Topshiriq</TableHead>
                  <TableHead>Ijrochi</TableHead>
                  <TableHead>Deadline</TableHead>
                  <TableHead>Bayroqlar</TableHead>
                  <TableHead>Ustunlik</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {delayedList.map((t) => {
                  const prio = PRIORITY_VARIANT[t.priority];
                  return (
                    <TableRow key={t.id} className="hover:bg-amber-50">
                      <TableCell className="font-medium">{t.title}</TableCell>
                      <TableCell className="text-muted-foreground">
                        {t.assignees.map((a) => a.full_name).join(", ")}
                      </TableCell>
                      <TableCell className="font-mono text-destructive text-xs">
                        {t.deadline ? new Date(t.deadline).toLocaleDateString("uz-UZ") : "—"}
                      </TableCell>
                      <TableCell>
                        <div className="flex gap-1 flex-wrap">
                          {(t.active_flags ?? []).map((f) => (
                            <Badge key={f} variant="secondary" className={FLAG_CLASS[f]}>
                              {FLAG_LABEL[f]}
                            </Badge>
                          ))}
                        </div>
                      </TableCell>
                      <TableCell>
                        <Badge variant="secondary" className={prio.className}>
                          {prio.label}
                        </Badge>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {escalatedList.length > 0 && (
        <Card className="border-orange-300">
          <CardHeader>
            <CardTitle className="text-sm text-orange-700 flex items-center gap-2">
              <MSIcon name="policy" className="h-4 w-4" />
              Eskalatsiya qilingan topshiriqlar
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2">
              {escalatedList.map((t) => (
                <li
                  key={t.id}
                  className="flex items-center gap-3 px-2 py-1.5 rounded border border-orange-200 bg-orange-50"
                >
                  <Badge variant="secondary" style={{ background: FLAG_HEX.escalated, color: "#fff" }}>
                    Eskalatsiya
                  </Badge>
                  <span className="flex-1 text-sm font-medium truncate">{t.title}</span>
                  <span className="text-xs text-muted-foreground">
                    {t.assignees.map((a) => a.full_name).join(", ")}
                  </span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
