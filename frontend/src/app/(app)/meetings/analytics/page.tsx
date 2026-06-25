"use client";

/**
 * /meetings/analytics — per-session and aggregate meeting productivity stats.
 * Projects: projects-dcea
 */

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { getMeetingAnalytics, type MeetingAnalyticsDTO } from "@/lib/audioApi";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

// ---------------------------------------------------------------------------
// helpers
// ---------------------------------------------------------------------------

function formatDuration(seconds: number | null): string {
  if (seconds == null) return "—";
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

function formatDate(iso: string | null): string {
  if (!iso) return "—";
  try {
    return new Intl.DateTimeFormat("uz-UZ", {
      dateStyle: "short",
      timeStyle: "short",
    }).format(new Date(iso));
  } catch {
    return iso;
  }
}

// ---------------------------------------------------------------------------
// StatCard
// ---------------------------------------------------------------------------

function StatCard({
  label,
  value,
  sub,
}: {
  label: string;
  value: string | number;
  sub?: string;
}) {
  return (
    <Card>
      <CardHeader className="pb-1">
        <CardTitle className="text-xs font-medium text-muted-foreground uppercase tracking-wide">
          {label}
        </CardTitle>
      </CardHeader>
      <CardContent>
        <p className="text-2xl font-bold">{value}</p>
        {sub && <p className="text-xs text-muted-foreground mt-0.5">{sub}</p>}
      </CardContent>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

export default function MeetingAnalyticsPage() {
  const [data, setData] = useState<MeetingAnalyticsDTO | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getMeetingAnalytics()
      .then(setData)
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="p-6 max-w-5xl mx-auto space-y-4">
        <Skeleton className="h-8 w-48" />
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
        <Skeleton className="h-64" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 text-destructive text-sm">
        Analitikani yuklab bo'lmadi: {error}
      </div>
    );
  }

  if (!data) return null;

  const { aggregate, sessions } = data;

  // Chart data: tasks per session (last 20 by start date, ascending for chart)
  const chartData = sessions
    .slice()
    .reverse()
    .slice(-20)
    .map((s) => ({
      name: s.title
        ? s.title.slice(0, 16)
        : s.started_at?.slice(0, 10) ?? "?",
      Takliflar: s.candidates_extracted,
      Tasdiqlangan: s.tasks_approved,
    }));

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-center gap-3">
        <Link href="/meetings">
          <Button variant="ghost" size="sm">
            ← Yig&apos;ilishlar
          </Button>
        </Link>
        <h1 className="text-xl font-bold">Yig&apos;ilish analitikasi</h1>
      </div>

      {/* Aggregate stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard
          label="Jami sessiyalar"
          value={aggregate.total_sessions}
          sub="Yakunlangan yig'ilishlar"
        />
        <StatCard
          label="Jami takliflar"
          value={aggregate.total_candidates}
          sub="AI ajratgan vazifalar"
        />
        <StatCard
          label="Tasdiqlangan"
          value={aggregate.total_approved}
          sub="Haqiqiy vazifaga aylangan"
        />
        <StatCard
          label="O'rtacha tasdiqlash"
          value={`${aggregate.avg_approval_rate}%`}
          sub="Takliflardan tasdiqlangan ulushi"
        />
      </div>

      {/* Chart */}
      {chartData.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium">
              Sessiya bo&apos;yicha vazifalar (so&apos;nggi 20)
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis
                  dataKey="name"
                  tick={{ fontSize: 11 }}
                  angle={-30}
                  textAnchor="end"
                  height={55}
                />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="Takliflar" fill="hsl(var(--primary) / 0.4)" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Tasdiqlangan" fill="hsl(var(--primary))" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      )}

      {/* Per-session table */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">Sessiyalar jadvali</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          {sessions.length === 0 ? (
            <p className="text-sm text-muted-foreground p-4 text-center">
              Hali tahlil qilish uchun yakunlangan sessiya yo&apos;q
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-muted/50">
                  <tr>
                    <th className="text-left px-4 py-2 font-medium">Sessiya</th>
                    <th className="text-left px-4 py-2 font-medium">Sana</th>
                    <th className="text-right px-4 py-2 font-medium">Davomiyligi</th>
                    <th className="text-right px-4 py-2 font-medium">Takliflar</th>
                    <th className="text-right px-4 py-2 font-medium">Tasdiqlangan</th>
                    <th className="text-right px-4 py-2 font-medium">Nisbat</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {sessions.map((row) => (
                    <tr key={row.id} className="hover:bg-muted/30 transition-colors">
                      <td className="px-4 py-2">
                        <Link
                          href={`/meetings/${row.id}`}
                          className="font-medium hover:underline text-primary"
                        >
                          {row.title ?? `Sessiya ${row.id.slice(0, 8)}`}
                        </Link>
                      </td>
                      <td className="px-4 py-2 text-muted-foreground">
                        {formatDate(row.started_at)}
                      </td>
                      <td className="px-4 py-2 text-right font-mono">
                        {formatDuration(row.duration_seconds)}
                      </td>
                      <td className="px-4 py-2 text-right">
                        {row.candidates_extracted}
                      </td>
                      <td className="px-4 py-2 text-right">
                        {row.tasks_approved}
                      </td>
                      <td className="px-4 py-2 text-right">
                        <Badge
                          variant={row.approval_rate >= 50 ? "default" : "secondary"}
                          className="text-xs"
                        >
                          {row.approval_rate}%
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
