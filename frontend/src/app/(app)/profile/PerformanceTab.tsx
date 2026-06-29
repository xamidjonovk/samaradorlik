"use client";
import { useQuery } from "@tanstack/react-query";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { usersApi } from "@hokimiyat/shared/api";
import type { UserPerformance } from "@hokimiyat/shared/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { MSIcon } from "@/components/ui/ms-icon";
import { cn } from "@/lib/utils";

// One KPI tile — label, big value, optional sub-text + accent bar.
function KpiCard({
  label,
  value,
  sub,
  accent = "border-l-primary",
}: {
  label: string;
  value: React.ReactNode;
  sub?: string;
  accent?: string;
}) {
  return (
    <Card className={cn("border-l-4", accent)}>
      <CardContent className="p-4">
        <div className="text-xs text-muted-foreground">{label}</div>
        <div className="mt-1 text-2xl font-semibold">{value}</div>
        {sub && <div className="mt-0.5 text-xs text-muted-foreground">{sub}</div>}
      </CardContent>
    </Card>
  );
}

// Milestone badges are derived here from raw metrics — nothing is persisted.
type Milestone = {
  icon: string;
  label: string;
  desc: string;
  earned: (p: UserPerformance) => boolean;
};

const MILESTONES: Milestone[] = [
  { icon: "rocket_launch", label: "Birinchi qadam", desc: "1 ta vazifa bajarildi", earned: (p) => p.total_tasks_done >= 1 },
  { icon: "looks_one", label: "10 vazifa", desc: "10 ta vazifa bajarildi", earned: (p) => p.total_tasks_done >= 10 },
  { icon: "workspace_premium", label: "50 vazifa", desc: "50 ta vazifa bajarildi", earned: (p) => p.total_tasks_done >= 50 },
  { icon: "military_tech", label: "100 vazifa", desc: "100 ta vazifa bajarildi", earned: (p) => p.total_tasks_done >= 100 },
  { icon: "verified", label: "Toza rekord", desc: "Kechikkan vazifa yo'q", earned: (p) => p.total_tasks_assigned > 0 && p.total_tasks_overdue === 0 },
  { icon: "trending_up", label: "Yuqori ball", desc: "Ball 150 dan oshdi", earned: (p) => p.score >= 150 },
  { icon: "emoji_events", label: "Bo'lim yetakchisi", desc: "Bo'limda 1-o'rin", earned: (p) => p.dept_size > 1 && p.dept_rank === 1 },
  { icon: "leaderboard", label: "Top 10%", desc: "Bo'limning eng yaxshi 10%", earned: (p) => (p.dept_percentile ?? 0) >= 90 },
  { icon: "shield", label: "Muammo hal qiluvchi", desc: "5 ta to'siq qayd etildi", earned: (p) => p.total_blockers_created >= 5 },
];

function MilestoneBadge({ m, earned }: { m: Milestone; earned: boolean }) {
  return (
    <div
      className={cn(
        "flex items-start gap-3 rounded-lg border p-3",
        earned ? "bg-card" : "bg-muted/40 opacity-60",
      )}
    >
      <div
        className={cn(
          "flex h-9 w-9 shrink-0 items-center justify-center rounded-full",
          earned ? "bg-primary/10 text-primary" : "bg-muted text-muted-foreground",
        )}
      >
        <MSIcon name={earned ? m.icon : "lock"} />
      </div>
      <div className="min-w-0">
        <div className="text-sm font-medium">{m.label}</div>
        <div className="text-xs text-muted-foreground">{m.desc}</div>
      </div>
    </div>
  );
}

export default function PerformanceTab() {
  const { data: perf, isLoading } = useQuery<UserPerformance>({
    queryKey: ["users", "me", "performance"],
    queryFn: async () => (await usersApi.performance()).data,
  });

  if (isLoading || !perf) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full" />
          ))}
        </div>
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  const earnedCount = MILESTONES.filter((m) => m.earned(perf)).length;
  const hasDept = perf.dept_size > 0;
  const chartData = perf.score_history.map((h) => ({
    date: new Date(h.created_at).toLocaleDateString("uz", { month: "short", day: "numeric" }),
    score: h.score_after,
  }));

  return (
    <div className="space-y-6">
      {/* KPI row */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <KpiCard label="Ball" value={perf.score} sub={`Daraja ${perf.level}`} accent="border-l-primary" />
        <KpiCard
          label="Bajarish foizi"
          value={`${perf.completion_pct}%`}
          sub={`${perf.total_tasks_done}/${perf.total_tasks_assigned} vazifa`}
          accent="border-l-emerald-500"
        />
        <KpiCard
          label="Bo'limdagi o'rin"
          value={hasDept && perf.dept_rank ? `${perf.dept_rank}/${perf.dept_size}` : "—"}
          sub={hasDept && perf.dept_percentile != null ? `Reyting ${perf.dept_percentile}%` : "Bo'lim yo'q"}
          accent="border-l-amber-500"
        />
        <KpiCard
          label="Kechikkan"
          value={perf.total_tasks_overdue}
          sub={`${perf.total_blockers_created} to'siq`}
          accent={perf.total_tasks_overdue > 0 ? "border-l-red-500" : "border-l-muted"}
        />
      </div>

      {/* Department comparison */}
      {hasDept && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Bo'lim bilan taqqoslash</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-sm">
            <div>
              <div className="text-muted-foreground">Sizning balingiz</div>
              <div className="text-xl font-semibold">{perf.score}</div>
            </div>
            <div>
              <div className="text-muted-foreground">Bo'lim o'rtacha bali</div>
              <div className="text-xl font-semibold">{perf.dept_avg_score}</div>
            </div>
            <div>
              <div className="text-muted-foreground">Bo'lim o'rtacha bajarishi</div>
              <div className="text-xl font-semibold">{perf.dept_avg_completion_pct}%</div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Score history */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Ball tarixi</CardTitle>
        </CardHeader>
        <CardContent>
          {chartData.length > 1 ? (
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={chartData} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" className="stroke-muted" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} domain={["auto", "auto"]} />
                <Tooltip />
                <Line
                  type="monotone"
                  dataKey="score"
                  stroke="hsl(var(--primary))"
                  strokeWidth={2}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <p className="py-8 text-center text-sm text-muted-foreground">
              Ball o'zgarishi tarixi hali yetarli emas.
            </p>
          )}
        </CardContent>
      </Card>

      {/* Milestone badges */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="text-lg">Yutuqlar</CardTitle>
          <span className="text-sm text-muted-foreground">
            {earnedCount}/{MILESTONES.length}
          </span>
        </CardHeader>
        <CardContent className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {MILESTONES.map((m) => (
            <MilestoneBadge key={m.label} m={m} earned={m.earned(perf)} />
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
