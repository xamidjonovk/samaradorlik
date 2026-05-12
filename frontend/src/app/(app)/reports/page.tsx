"use client";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { MSIcon } from "@/components/ui/ms-icon";
import { reportsApi, departmentsApi } from "@hokimiyat/shared/api";
import { useAuthStore } from "@/store/authStore";
import type { Department, Role } from "@hokimiyat/shared/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";

const ALLOWED_ROLES: Role[] = ["super_admin", "rahbar", "bolim_boshlighi", "kuzatuvchi"];
const DEPT_SCOPED_ROLES: Role[] = ["super_admin", "rahbar"];
const ALL_DEPTS = "__all__";

interface KPIRow {
  user_id: string;
  full_name: string;
  email: string;
  department_id: string | null;
  assigned: number;
  done: number;
  completion_pct: number;
  avg_delay_hours: number;
  blockers: number;
  blocker_freq: number;
  score: number;
}

interface KPIPayload {
  from: string;
  to: string;
  current: KPIRow[];
  yoy: KPIRow[];
}

function defaultRange(): { from: string; to: string } {
  const end = new Date();
  const start = new Date();
  start.setDate(start.getDate() - 30);
  const toIso = (d: Date) => d.toISOString().slice(0, 10);
  return { from: toIso(start), to: toIso(end) };
}

function toStartOfDayIso(ymd: string): string {
  return `${ymd}T00:00:00`;
}

function toEndOfDayIso(ymd: string): string {
  return `${ymd}T23:59:59`;
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function DeltaBadge({ value, invertGood = false }: { value: number; invertGood?: boolean }) {
  if (!Number.isFinite(value) || value === 0) {
    return <span className="text-muted-foreground text-xs">—</span>;
  }
  const positive = value > 0;
  const isGood = invertGood ? !positive : positive;
  const iconName = positive ? "trending_up" : "trending_down";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-0.5 text-xs font-mono",
        isGood ? "text-emerald-600" : "text-destructive"
      )}
    >
      <MSIcon name={iconName} className="h-3 w-3" />
      {value > 0 ? "+" : ""}
      {value.toFixed(1)}
    </span>
  );
}

export default function ReportsPage() {
  const user = useAuthStore((s) => s.user);
  const [filters, setFilters] = useState(defaultRange());
  const [departmentId, setDepartmentId] = useState<string>(ALL_DEPTS);
  const [applied, setApplied] = useState<{ from: string; to: string; departmentId: string }>({
    ...defaultRange(),
    departmentId: ALL_DEPTS,
  });
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canView = !!user && ALLOWED_ROLES.includes(user.role);
  const canScopeDept = !!user && DEPT_SCOPED_ROLES.includes(user.role);

  const { data: departments } = useQuery({
    queryKey: ["departments"],
    queryFn: () => departmentsApi.list().then((r) => r.data as Department[]),
    enabled: canView && canScopeDept,
  });

  const reportParams = useMemo(() => {
    const p: { from: string; to: string; department_id?: string } = {
      from: toStartOfDayIso(applied.from),
      to: toEndOfDayIso(applied.to),
    };
    if (applied.departmentId !== ALL_DEPTS) p.department_id = applied.departmentId;
    return p;
  }, [applied]);

  const {
    data: report,
    isLoading,
    isFetching,
    refetch,
  } = useQuery({
    queryKey: ["reports", "kpi", reportParams],
    queryFn: () => reportsApi.kpi(reportParams).then((r) => r.data as KPIPayload),
    enabled: canView,
  });

  const summary = useMemo(() => {
    if (!report) return null;
    const rows = report.current;
    const totals = rows.reduce(
      (acc, r) => {
        acc.assigned += r.assigned;
        acc.done += r.done;
        acc.blockers += r.blockers;
        return acc;
      },
      { assigned: 0, done: 0, blockers: 0 }
    );
    const completionPct = totals.assigned ? (totals.done / totals.assigned) * 100 : 0;
    const avgDelay =
      rows.length > 0 ? rows.reduce((s, r) => s + r.avg_delay_hours, 0) / rows.length : 0;
    const yoyTotals = report.yoy.reduce(
      (acc, r) => {
        acc.assigned += r.assigned;
        acc.done += r.done;
        return acc;
      },
      { assigned: 0, done: 0 }
    );
    const yoyCompletionPct = yoyTotals.assigned ? (yoyTotals.done / yoyTotals.assigned) * 100 : 0;
    return {
      people: rows.length,
      assigned: totals.assigned,
      done: totals.done,
      blockers: totals.blockers,
      completionPct,
      avgDelay,
      deltaCompletion: completionPct - yoyCompletionPct,
    };
  }, [report]);

  const chartData = useMemo(() => {
    if (!report) return [];
    return [...report.current]
      .sort((a, b) => b.completion_pct - a.completion_pct)
      .slice(0, 15)
      .map((r) => ({
        name: r.full_name.length > 16 ? r.full_name.slice(0, 14) + "…" : r.full_name,
        fullName: r.full_name,
        completion: r.completion_pct,
        score: r.score,
      }));
  }, [report]);

  const yoyById = useMemo(() => {
    const m = new Map<string, KPIRow>();
    report?.yoy.forEach((r) => m.set(r.user_id, r));
    return m;
  }, [report]);

  function apply() {
    setApplied({ from: filters.from, to: filters.to, departmentId });
  }

  async function onExport() {
    setExporting(true);
    setError(null);
    try {
      const res = await reportsApi.exportXlsx(reportParams);
      const filename = `kpi_${applied.from}_${applied.to}.xlsx`;
      downloadBlob(res.data as Blob, filename);
    } catch (e) {
      const err = e as { response?: { data?: unknown }; message?: string };
      setError(err.message ?? "Export xato");
    } finally {
      setExporting(false);
    }
  }

  if (!user) {
    return (
      <div className="p-6">
        <Skeleton className="h-8 w-48" />
      </div>
    );
  }

  if (!canView) {
    return (
      <div className="p-6">
        <Card>
          <CardContent className="p-6 text-sm text-muted-foreground">
            Sizda hisobotlarni ko'rish huquqi yo'q.
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6 space-y-4 sm:space-y-6">
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold">Hisobotlar</h1>
          <p className="text-xs text-muted-foreground mt-1">
            KPI ko'rsatkichlari va YoY taqqoslash (TZ §9)
          </p>
        </div>
        <Button onClick={onExport} disabled={exporting || !report || isFetching}>
          {exporting ? (
            <>
              <MSIcon name="table_chart" className="h-4 w-4 mr-2 animate-pulse" />
              Yuklanmoqda…
            </>
          ) : (
            <>
              <MSIcon name="download" className="h-4 w-4 mr-2" />
              Excel yuklab olish
            </>
          )}
        </Button>
      </div>

      <Card>
        <CardContent className="p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
          <div>
            <Label htmlFor="from" className="text-xs">
              Boshlanishi
            </Label>
            <Input
              id="from"
              type="date"
              value={filters.from}
              max={filters.to}
              onChange={(e) => setFilters((f) => ({ ...f, from: e.target.value }))}
            />
          </div>
          <div>
            <Label htmlFor="to" className="text-xs">
              Tugashi
            </Label>
            <Input
              id="to"
              type="date"
              value={filters.to}
              min={filters.from}
              onChange={(e) => setFilters((f) => ({ ...f, to: e.target.value }))}
            />
          </div>
          {canScopeDept && (
            <div>
              <Label className="text-xs">Bo'lim</Label>
              <Select value={departmentId} onValueChange={setDepartmentId}>
                <SelectTrigger>
                  <SelectValue placeholder="Barcha bo'limlar" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL_DEPTS}>Barcha bo'limlar</SelectItem>
                  {departments?.map((d) => (
                    <SelectItem key={d.id} value={d.id}>
                      {d.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}
          <div className="flex gap-2">
            <Button
              onClick={apply}
              disabled={isFetching || !filters.from || !filters.to || filters.to < filters.from}
              className="flex-1"
            >
              Qo'llash
            </Button>
            <Button
              variant="outline"
              onClick={() => refetch()}
              disabled={isFetching}
              title="Yangilash"
            >
              ↻
            </Button>
          </div>
        </CardContent>
      </Card>

      {error && (
        <Card className="border-destructive/40">
          <CardContent className="p-3 text-sm text-destructive">{error}</CardContent>
        </Card>
      )}

      {isLoading ? (
        <div className="space-y-4">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-24" />
            ))}
          </div>
          <Skeleton className="h-64" />
          <Skeleton className="h-80" />
        </div>
      ) : !summary || summary.assigned === 0 ? (
        <Card>
          <CardContent className="p-8 text-center text-sm text-muted-foreground">
            Tanlangan oraliqda topshiriqlar topilmadi.
          </CardContent>
        </Card>
      ) : (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
            <Card className="border-l-4 border-l-primary">
              <CardContent className="p-4">
                <p className="text-xs text-muted-foreground uppercase font-medium">Xodimlar</p>
                <p className="text-3xl font-bold mt-1">{summary.people}</p>
              </CardContent>
            </Card>
            <Card className="border-l-4 border-l-emerald-500">
              <CardContent className="p-4">
                <p className="text-xs text-muted-foreground uppercase font-medium">Bajarish %</p>
                <p className="text-3xl font-bold mt-1">{summary.completionPct.toFixed(1)}%</p>
                <p className="text-xs mt-1">
                  YoY: <DeltaBadge value={summary.deltaCompletion} />
                </p>
              </CardContent>
            </Card>
            <Card className="border-l-4 border-l-yellow-500">
              <CardContent className="p-4">
                <p className="text-xs text-muted-foreground uppercase font-medium">
                  O'rtacha kechikish
                </p>
                <p className="text-3xl font-bold mt-1">{summary.avgDelay.toFixed(1)}</p>
                <p className="text-xs text-muted-foreground mt-1">soat</p>
              </CardContent>
            </Card>
            <Card className="border-l-4 border-l-destructive">
              <CardContent className="p-4">
                <p className="text-xs text-muted-foreground uppercase font-medium">Blokerlar</p>
                <p className="text-3xl font-bold mt-1">{summary.blockers}</p>
                <p className="text-xs text-muted-foreground mt-1">
                  {summary.assigned} topshiriqdan
                </p>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="text-sm text-muted-foreground">
                Top 15 — bajarish foizi
              </CardTitle>
            </CardHeader>
            <CardContent>
              {chartData.length === 0 ? (
                <p className="text-center text-sm text-muted-foreground py-16">Ma'lumot yo'q</p>
              ) : (
                <ResponsiveContainer width="100%" height={320}>
                  <BarChart data={chartData} margin={{ top: 4, right: 16, left: 0, bottom: 40 }}>
                    <CartesianGrid strokeDasharray="3 3" className="opacity-30" />
                    <XAxis
                      dataKey="name"
                      angle={-30}
                      textAnchor="end"
                      interval={0}
                      height={60}
                      tick={{ fontSize: 11 }}
                    />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                    <Tooltip
                      formatter={(value, key) => {
                        const num = Number(value);
                        return key === "completion"
                          ? [`${num.toFixed(1)}%`, "Bajarish"]
                          : [value, key];
                      }}
                      labelFormatter={(_, p) => p?.[0]?.payload?.fullName ?? ""}
                    />
                    <Bar dataKey="completion" fill="#305496" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-sm text-muted-foreground">
                Xodimlar bo'yicha — YoY bilan
              </CardTitle>
            </CardHeader>
            <CardContent className="p-0 overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Xodim</TableHead>
                    <TableHead className="text-right">Tayinlangan</TableHead>
                    <TableHead className="text-right">Bajardi</TableHead>
                    <TableHead className="text-right">Bajarish %</TableHead>
                    <TableHead className="text-right">Kechikish (s)</TableHead>
                    <TableHead className="text-right">Blokerlar</TableHead>
                    <TableHead className="text-right">Ball</TableHead>
                    <TableHead className="text-right">Δ Bajarish</TableHead>
                    <TableHead className="text-right">Δ Kechikish</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {report!.current.map((r) => {
                    const yoy = yoyById.get(r.user_id);
                    const dComp = yoy ? r.completion_pct - yoy.completion_pct : 0;
                    const dDelay = yoy ? r.avg_delay_hours - yoy.avg_delay_hours : 0;
                    return (
                      <TableRow key={r.user_id}>
                        <TableCell>
                          <p className="font-medium text-sm">{r.full_name}</p>
                          <p className="text-xs text-muted-foreground">{r.email}</p>
                        </TableCell>
                        <TableCell className="text-right font-mono">{r.assigned}</TableCell>
                        <TableCell className="text-right font-mono">{r.done}</TableCell>
                        <TableCell className="text-right font-mono">
                          {r.completion_pct.toFixed(1)}%
                        </TableCell>
                        <TableCell className="text-right font-mono">
                          {r.avg_delay_hours.toFixed(1)}
                        </TableCell>
                        <TableCell className="text-right font-mono">{r.blockers}</TableCell>
                        <TableCell className="text-right font-mono">{r.score}</TableCell>
                        <TableCell className="text-right">
                          <DeltaBadge value={dComp} />
                        </TableCell>
                        <TableCell className="text-right">
                          <DeltaBadge value={dDelay} invertGood />
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
