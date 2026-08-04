"use client";

/**
 * Hisobot dashboardi — Excel + promtlardan hosil qilingan bloklar.
 *
 * Bu komponent HISOBLAMAYDI: barcha raqamlar backendda, jadval qatorlaridan
 * chiqarilgan (`dashboard_files/dashboard.py`). Bu yerda faqat ko'rinish —
 * shuning uchun raqamning to'g'riligi front bilan back o'rtasida bo'linib
 * ketmaydi.
 *
 * Ikki xil blok:
 *   • ko'rsatkichlar — yirik raqam, rangli fon (`tone`);
 *   • eng yaxshi / eng past — nomlar ro'yxati, yashil/qizil bilan ajratilgan.
 */

import { MSIcon } from "@/components/ui/ms-icon";
import { cn } from "@/lib/utils";
import { formatUzNumber, formatUzValue } from "@/lib/numberFormat";
import type { ReportDashboardData, ReportKpiTone } from "@hokimiyat/shared/types";

const TONE_CARD: Record<ReportKpiTone, string> = {
  primary: "bg-[#396AFF]/[0.10] border-[#396AFF]/30",
  success: "bg-[#059669]/[0.10] border-[#059669]/30",
  warning: "bg-[#D97706]/[0.12] border-[#D97706]/30",
  danger: "bg-[#EF4444]/[0.10] border-[#EF4444]/30",
  info: "bg-[#16DBCC]/[0.12] border-[#16DBCC]/35",
};

const TONE_TEXT: Record<ReportKpiTone, string> = {
  primary: "text-[#2454D6] dark:text-[#8FB0FF]",
  success: "text-[#047857] dark:text-[#6EE7B7]",
  warning: "text-[#B45309] dark:text-[#FCD34D]",
  danger: "text-[#B91C1C] dark:text-[#FCA5A5]",
  info: "text-[#0E9AA0] dark:text-[#7FF0E4]",
};

function tone(value: string | undefined): ReportKpiTone {
  return (value && value in TONE_CARD ? value : "primary") as ReportKpiTone;
}

export function isDashboardEmpty(data?: ReportDashboardData | null): boolean {
  if (!data) return true;
  return (data.kpis?.length ?? 0) === 0 && (data.highlights?.length ?? 0) === 0;
}

export default function ReportDashboard({
  data,
  className,
}: {
  data?: ReportDashboardData | null;
  className?: string;
}) {
  if (isDashboardEmpty(data)) return null;
  const kpis = data?.kpis ?? [];
  const highlights = data?.highlights ?? [];

  return (
    <div className={cn("space-y-3", className)} data-testid="report-dashboard">
      {kpis.length > 0 && (
        <div className="grid grid-cols-2 gap-2.5 sm:gap-3 lg:grid-cols-3 xl:grid-cols-4">
          {kpis.map((kpi, i) => {
            const t = tone(kpi.tone);
            return (
              <div
                key={`${kpi.label}-${i}`}
                className={cn("rounded-[16px] border p-3.5 sm:p-4", TONE_CARD[t])}
              >
                <p className="truncate text-[11px] font-medium text-muted-foreground sm:text-xs">
                  {kpi.label}
                </p>
                {/* Yirik raqam — blokning asosiy mazmuni, shuning uchun eng
                    katta o'lchamda va faqat u rangli. */}
                <p
                  className={cn(
                    "mt-1.5 text-[22px] font-extrabold leading-tight tracking-tight sm:text-[26px]",
                    TONE_TEXT[t],
                  )}
                  title={String(kpi.value)}
                >
                  {formatUzNumber(kpi.value)}
                </p>
                {kpi.unit && (
                  <p className="mt-0.5 text-[11px] text-muted-foreground">{kpi.unit}</p>
                )}
              </div>
            );
          })}
        </div>
      )}

      {highlights.length > 0 && (
        <div className="grid gap-2.5 sm:gap-3 lg:grid-cols-2">
          {highlights.map((block, i) => {
            const best = block.direction === "best";
            return (
              <div
                key={`${block.title}-${i}`}
                className={cn(
                  "rounded-[16px] border p-3.5 sm:p-4",
                  best
                    ? "border-[#059669]/30 bg-[#059669]/[0.07]"
                    : "border-[#EF4444]/30 bg-[#EF4444]/[0.07]",
                )}
              >
                <div className="mb-2.5 flex items-center gap-1.5">
                  <MSIcon
                    name={best ? "trending_up" : "trending_down"}
                    className={cn(
                      "h-4 w-4",
                      best ? "text-[#059669]" : "text-[#EF4444]",
                    )}
                  />
                  <span
                    className={cn(
                      "text-[13px] font-bold",
                      best
                        ? "text-[#047857] dark:text-[#6EE7B7]"
                        : "text-[#B91C1C] dark:text-[#FCA5A5]",
                    )}
                  >
                    {block.title}
                  </span>
                </div>

                <ol className="space-y-1.5">
                  {block.items.map((row, idx) => (
                    <li key={`${row.name}-${idx}`} className="flex items-center gap-2">
                      <span
                        className={cn(
                          "flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[10px] font-bold text-white",
                          best ? "bg-[#059669]" : "bg-[#EF4444]",
                        )}
                      >
                        {idx + 1}
                      </span>
                      <span className="min-w-0 flex-1 truncate text-[13px]" title={row.name}>
                        {row.name}
                      </span>
                      <span
                        className={cn(
                          "shrink-0 text-[13px] font-extrabold",
                          best
                            ? "text-[#047857] dark:text-[#6EE7B7]"
                            : "text-[#B91C1C] dark:text-[#FCA5A5]",
                        )}
                        title={String(row.value)}
                      >
                        {formatUzValue(row.value, block.unit, 1)}
                      </span>
                    </li>
                  ))}
                </ol>

                {block.value_column && (
                  <p className="mt-2 truncate text-[10px] text-muted-foreground">
                    {block.category_column} · {block.value_column}
                  </p>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
