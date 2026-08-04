"use client";
import { use, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { dashboardFilesApi } from "@hokimiyat/shared/api";
import type {
  DashboardSummaryTicket,
  DashboardTicketCategory,
} from "@hokimiyat/shared/types";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { MSIcon } from "@/components/ui/ms-icon";
import { Skeleton } from "@/components/ui/skeleton";
import { UNCATEGORIZED_SLUG } from "@/components/dashboard-files/SummaryTickets";
import ReportDashboard, { isDashboardEmpty } from "@/components/reports/ReportDashboard";
import { formatUzDate } from "@/lib/businessCalendar";

function formatSize(bytes: number): string {
  if (bytes <= 0) return "";
  const kb = bytes / 1024;
  return kb < 1024 ? `${Math.round(kb)} KB` : `${(kb / 1024).toFixed(1)} MB`;
}

export default function CategorySummariesPage({
  params,
}: {
  params: Promise<{ categoryId: string }>;
}) {
  const { categoryId } = use(params);
  const isUncategorized = categoryId === UNCATEGORIZED_SLUG;

  const { data: categories } = useQuery({
    queryKey: ["dashboard-ticket-categories"],
    queryFn: () =>
      dashboardFilesApi
        .ticketCategories()
        .then((r) => r.data as DashboardTicketCategory[]),
  });

  const { data: tickets, isLoading } = useQuery({
    queryKey: ["dashboard-tickets", categoryId],
    queryFn: () =>
      dashboardFilesApi
        // No category_id at all is what the API reads as "uncategorised".
        .tickets(isUncategorized ? undefined : { category_id: categoryId })
        .then((r) => r.data as DashboardSummaryTicket[]),
  });

  const title = isUncategorized
    ? "Kategoriyasiz"
    : ((categories ?? []).find((c) => c.id === categoryId)?.name ?? "Xulosalar");

  return (
    // No max-width: the tickets span the full content area, edge to edge.
    <div className="p-4 sm:p-6 space-y-4">
      <div className="flex items-center gap-2">
        <Link href="/dashboard">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <MSIcon name="arrow_back" className="h-4 w-4" />
          </Button>
        </Link>
        {/* Same header scale as the other pages (see calendar/page.tsx). */}
        <div className="flex-1 min-w-0">
          <h1 className="text-xl sm:text-2xl font-bold break-words">{title}</h1>
          <p className="text-xs text-muted-foreground">
            Tasdiqlangan hisobot xulosalari
          </p>
        </div>
      </div>

      {isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-32 w-full rounded-[16px]" />
          ))}
        </div>
      ) : (tickets ?? []).length === 0 ? (
        <Card className="p-8 text-center">
          <p className="text-sm">Bu bo&apos;limda xulosa yo&apos;q</p>
        </Card>
      ) : (
        // One ticket per row.
        <div className="space-y-3">
          {(tickets ?? []).map((t) => (
            <Ticket key={t.id} ticket={t} />
          ))}
        </div>
      )}
    </div>
  );
}

function Ticket({ ticket }: { ticket: DashboardSummaryTicket }) {
  // Matn endi ASOSIY blok emas: asosiy blokda raqamli dashboard turadi, matn
  // esa Excel fayl chipi kabi tugma ostida ochiladi. Shuning uchun boshlang'ich
  // holat — yopiq.
  const [showText, setShowText] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const hasDashboard = !isDashboardEmpty(ticket.dashboard);

  const download = async () => {
    setDownloading(true);
    try {
      const res = await dashboardFilesApi.downloadSubmissionFile(ticket.id);
      const url = URL.createObjectURL(res.data as Blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = ticket.filename ?? "hisobot.xlsx";
      a.click();
      URL.revokeObjectURL(url);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <Card className="rounded-[16px] p-4 space-y-3">
      <div className="flex items-start gap-2">
        <span className="flex-1 min-w-0 break-words font-bold">{ticket.title}</span>
        <span className="text-xs shrink-0">{ticket.author_name ?? ""}</span>
      </div>

      {/* Asosiy blok — raqamlar. Dashboard bo'lmasa (eski yuklamalar) matn
          o'sha eski o'rnida qoladi, aks holda bo'lim bo'm-bo'sh ko'rinardi. */}
      {hasDashboard ? (
        <ReportDashboard data={ticket.dashboard} />
      ) : (
        <p className="text-sm whitespace-pre-wrap">{ticket.summary_text}</p>
      )}

      {/* The two controls do different things, so they do not look alike: the
          text toggle is filled, the file is an outlined chip carrying its own
          name — no chance of reading one as the other. */}
      <div className="flex items-center gap-2 flex-wrap">
        {hasDashboard && ticket.summary_text && (
          <Button
            size="sm"
            variant="secondary"
            className="h-8 px-3 text-xs font-normal"
            onClick={() => setShowText((v) => !v)}
          >
            <MSIcon
              name={showText ? "unfold_less" : "description"}
              className="h-4 w-4 mr-1"
            />
            Xulosa matni
          </Button>
        )}

        {ticket.filename && (
          <Button
            size="sm"
            variant="outline"
            className="h-8 px-3 text-xs font-normal border-dashed max-w-full"
            disabled={downloading}
            onClick={download}
            title={ticket.filename}
          >
            <MSIcon name="download" className="h-4 w-4 mr-1 shrink-0" />
            <span className="truncate">{ticket.filename}</span>
            {ticket.size_bytes > 0 && (
              <span className="ml-1 shrink-0">({formatSize(ticket.size_bytes)})</span>
            )}
          </Button>
        )}

        {/* Upload time sits with the file it describes, not with the title —
            it is the sheet's date, not the summary's. */}
        {ticket.uploaded_at && (
          <span className="text-xs">
            {formatUzDate(ticket.uploaded_at, { year: true, time: true })}
          </span>
        )}
      </div>

      {hasDashboard && showText && (
        <p className="whitespace-pre-wrap rounded-[12px] bg-muted/40 p-3 text-sm">
          {ticket.summary_text}
        </p>
      )}
    </Card>
  );
}
