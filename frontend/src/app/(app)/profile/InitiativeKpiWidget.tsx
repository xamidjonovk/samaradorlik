"use client";

import { useQuery } from "@tanstack/react-query";
import { initiativesApi } from "@hokimiyat/shared/api";
import type { InitiativeKpi } from "@hokimiyat/shared/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { MSIcon } from "@/components/ui/ms-icon";

interface InitiativeKpiWidgetProps {
  userId: string;
}

function ApprovalRateBar({ rate }: { rate: number }) {
  const pct = Math.round(rate * 100);
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs text-muted-foreground">
        <span>Tasdiqlash darajasi</span>
        <span className="font-medium text-foreground">{pct}%</span>
      </div>
      <div className="w-full bg-muted rounded-full h-2">
        <div
          className={`h-2 rounded-full transition-all ${pct >= 70 ? "bg-emerald-500" : pct >= 40 ? "bg-yellow-500" : "bg-red-500"}`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

function TrendBar({ trend }: { trend: InitiativeKpi["trend"] }) {
  if (!trend || trend.length === 0) return null;

  const last6 = trend.slice(-6);
  const max = Math.max(...last6.map((t) => t.count), 1);

  return (
    <div className="space-y-1">
      <p className="text-xs text-muted-foreground">Oylik trend</p>
      <div className="flex items-end gap-1 h-12">
        {last6.map((t) => (
          <div key={t.month} className="flex-1 flex flex-col items-center gap-0.5">
            <div
              className="w-full bg-primary/60 rounded-sm"
              style={{ height: `${(t.count / max) * 40}px` }}
              title={`${t.month}: ${t.count} ta`}
            />
            <span className="text-[9px] text-muted-foreground leading-none">
              {t.month.slice(5)}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function InitiativeKpiWidget({ userId }: InitiativeKpiWidgetProps) {
  const { data: kpi, isLoading, isError } = useQuery<InitiativeKpi>({
    queryKey: ["initiative-kpi", userId],
    queryFn: () => initiativesApi.kpi(userId).then((r) => r.data),
    staleTime: 2 * 60 * 1000,
    enabled: !!userId,
  });

  if (isLoading) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <MSIcon name="lightbulb" className="h-4 w-4" />
            Tashabbuslar KPI
          </CardTitle>
        </CardHeader>
        <CardContent>
          <Skeleton className="h-24 w-full" />
        </CardContent>
      </Card>
    );
  }

  if (isError || !kpi) {
    return null;
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base flex items-center gap-2">
          <MSIcon name="lightbulb" className="h-4 w-4 text-yellow-500" />
          Tashabbuslar KPI
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Counts grid */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <StatCell label="Jami" value={kpi.total} color="text-foreground" />
          <StatCell label="Qoralama" value={kpi.draft} color="text-gray-500" />
          <StatCell label="Ko'rib chiqilmoqda" value={kpi.new} color="text-blue-600" />
          <StatCell label="Tasdiqlangan" value={kpi.approved} color="text-emerald-600" />
          <StatCell label="Rad etilgan" value={kpi.rejected} color="text-red-600" />
        </div>

        {/* Approval rate bar */}
        {(kpi.approved + kpi.rejected) > 0 && (
          <ApprovalRateBar rate={kpi.approval_rate} />
        )}

        {/* Monthly trend */}
        <TrendBar trend={kpi.trend} />
      </CardContent>
    </Card>
  );
}

function StatCell({
  label,
  value,
  color,
}: {
  label: string;
  value: number;
  color: string;
}) {
  return (
    <div className="rounded-lg border bg-muted/30 p-2 text-center">
      <p className={`text-xl font-bold ${color}`}>{value}</p>
      <p className="text-[11px] text-muted-foreground leading-tight mt-0.5">
        {label}
      </p>
    </div>
  );
}
