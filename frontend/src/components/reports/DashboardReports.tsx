"use client";
import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { dataReportsApi } from "@hokimiyat/shared/api";
import type { DataReport } from "@hokimiyat/shared/types";

import { AddReportDialog } from "@/components/reports/AddReportDialog";
import { ReportChart } from "@/components/reports/ReportChart";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { MSIcon } from "@/components/ui/ms-icon";
import { useAuthStore } from "@/store/authStore";

function fmtDate(iso: string): string {
  return new Date(iso).toLocaleDateString("uz-UZ", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export function DashboardReports() {
  const [addOpen, setAddOpen] = useState(false);

  const { data: reports, isLoading } = useQuery({
    queryKey: ["data-reports"],
    queryFn: () => dataReportsApi.list().then((r) => r.data as DataReport[]),
  });

  return (
    <section className="space-y-3">
      <div className="flex items-center gap-2 flex-wrap">
        <h2 className="text-base font-bold flex items-center gap-1.5 flex-1 min-w-0">
          <MSIcon name="monitoring" className="h-4 w-4 text-muted-foreground" />
          Hisobotlar
        </h2>
        <Button size="sm" onClick={() => setAddOpen(true)}>
          <MSIcon name="add" className="h-4 w-4 mr-1" />
          Hisobot qo&apos;shish
        </Button>
      </div>

      {isLoading ? (
        <Skeleton className="h-40 w-full rounded-[20px]" />
      ) : !reports?.length ? (
        <Card className="rounded-[20px]">
          <CardContent className="p-8 text-center">
            <MSIcon
              name="table_chart"
              className="h-8 w-8 mx-auto text-muted-foreground mb-2"
            />
            <p className="text-sm text-muted-foreground mb-3">
              Hali hisobot yo&apos;q. Excel jadval yuklang — AI grafiklarni
              o&apos;zi tayyorlaydi.
            </p>
            <Button size="sm" onClick={() => setAddOpen(true)}>
              <MSIcon name="add" className="h-4 w-4 mr-1" />
              Hisobot qo&apos;shish
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {reports.map((r) => (
            <ReportCard key={r.id} report={r} />
          ))}
        </div>
      )}

      <AddReportDialog open={addOpen} onOpenChange={setAddOpen} />
    </section>
  );
}

function ReportCard({ report }: { report: DataReport }) {
  const qc = useQueryClient();
  const me = useAuthStore((s) => s.user);
  const fileRef = useRef<HTMLInputElement>(null);
  const [err, setErr] = useState<string | null>(null);

  const latest = report.latest;
  const isMine = me?.id === report.owner_id;

  const refresh = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      return dataReportsApi.addVersion(report.id, fd);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["data-reports"] }),
    onError: (e: unknown) =>
      setErr(
        (e as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Yuklashda xatolik",
      ),
    onSettled: () => {
      if (fileRef.current) fileRef.current.value = "";
    },
  });

  const remove = useMutation({
    mutationFn: () => dataReportsApi.remove(report.id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["data-reports"] }),
  });

  return (
    <Card className="rounded-[20px]">
      <CardContent className="p-4 sm:p-5 space-y-4">
        <div className="flex items-start gap-2 flex-wrap">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="font-bold text-sm break-words">{report.title}</h3>
              <Badge variant="outline" className="text-[10px]">
                v{latest?.version_no ?? 1}
              </Badge>
              {!isMine && report.owner_name && (
                <Badge variant="secondary" className="text-[10px]">
                  {report.owner_name}
                </Badge>
              )}
            </div>
            <p className="text-[11px] text-muted-foreground mt-0.5">
              {fmtDate(report.updated_at)}
              {latest ? ` · ${latest.row_count} qator` : ""}
              {latest?.sheet_name ? ` · ${latest.sheet_name}` : ""}
            </p>
          </div>

          {report.can_edit && (
            <div className="flex items-center gap-1">
              <input
                ref={fileRef}
                type="file"
                accept=".xlsx,.xls"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) {
                    setErr(null);
                    refresh.mutate(f);
                  }
                }}
              />
              <Button
                variant="outline"
                size="sm"
                loading={refresh.isPending}
                onClick={() => fileRef.current?.click()}
              >
                <MSIcon name="upload" className="h-4 w-4 mr-1" />
                {refresh.isPending ? "Tahlil…" : "Yangilash"}
              </Button>
              <Button
                variant="ghost"
                size="icon"
                aria-label="O'chirish"
                onClick={() => remove.mutate()}
              >
                <MSIcon name="delete" className="h-4 w-4 text-red-600" />
              </Button>
            </div>
          )}
        </div>

        {err && <p className="text-xs text-red-600">{err}</p>}

        {latest?.summary && (
          <p className="text-sm text-muted-foreground">{latest.summary}</p>
        )}

        {!!latest?.insights?.length && (
          <ul className="space-y-1">
            {latest.insights.map((t, i) => (
              <li key={i} className="text-xs flex gap-1.5">
                <MSIcon
                  name="auto_awesome"
                  className="h-3.5 w-3.5 text-[#4F6BED] shrink-0 mt-px"
                />
                <span className="break-words">{t}</span>
              </li>
            ))}
          </ul>
        )}

        {latest?.ai_error && (
          <p className="text-[11px] text-amber-600 flex items-center gap-1">
            <MSIcon name="warning" className="h-3.5 w-3.5" />
            {latest.ai_error}
          </p>
        )}

        {!!latest?.charts?.length && (
          <div className="grid gap-4 lg:grid-cols-2">
            {latest.charts.map((c, i) => (
              <div key={i} className="min-w-0">
                <p className="text-xs font-semibold mb-1 break-words">{c.title}</p>
                <ReportChart chart={c} />
              </div>
            ))}
          </div>
        )}

        {report.version_count > 1 && (
          <p className="text-[11px] text-muted-foreground flex items-center gap-1">
            <MSIcon name="history" className="h-3.5 w-3.5" />
            {report.version_count} ta versiya
          </p>
        )}
      </CardContent>
    </Card>
  );
}
