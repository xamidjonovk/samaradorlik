"use client";

/**
 * Bitta kategoriyadagi tasdiqlangan hisobot xulosalari.
 *
 * Ko'rinish dashboarddagi «Hisobotlar» kafellari bilan bir oilada: shaffof
 * shisha sirt va ortidagi rangli dog'lar.
 *
 * Admin (`dashboard_files:manage`) uchun har bir kartochkada «Tahrirlash
 * rejimi» tugmasi bor: u o'sha dashboardni AYNAN o'sha yuklangan fayl va
 * o'sha promt bo'yicha to'liq tahrirlash imkonini beradi. Tahrir davomida
 * hech narsa saqlanmaydi (`persist=false`) — boshqalar ko'radigan dashboard
 * faqat «Saqlash» bosilganda o'zgaradi, «Bekor qilish» esa eski holatga
 * qaytaradi.
 */

import { use, useCallback, useMemo, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { dashboardFilesApi } from "@hokimiyat/shared/api";
import type {
  DashboardSummaryTicket,
  DashboardTicketCategory,
  ReportDashboardData,
  ReportSheet,
} from "@hokimiyat/shared/types";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { MSIcon } from "@/components/ui/ms-icon";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { useHasPermission } from "@/hooks/use-permissions";
import { useAuthStore } from "@/store/authStore";
import { UNCATEGORIZED_SLUG } from "@/components/dashboard-files/SummaryTickets";
import ReportDashboard, { isDashboardEmpty } from "@/components/reports/ReportDashboard";
import ManualDashboardEditor from "@/components/reports/ManualDashboardEditor";
import { formatUzDate } from "@/lib/businessCalendar";
import { cn } from "@/lib/utils";
import { EMPTY_SPEC, type CellSpec } from "@/shared/types/grid";
import SubmissionDashboardEditor from "@/components/reports/SubmissionDashboardEditor";

/** Shisha sirt — dashboarddagi «Hisobotlar» bloki bilan bir xil retsept. */
const GLASS = cn(
  "relative overflow-hidden rounded-[24px] border border-white/50 dark:border-white/10",
  "bg-gradient-to-br from-white/80 via-white/60 to-white/40",
  "dark:from-white/[.10] dark:via-white/[.06] dark:to-white/[.03]",
  "backdrop-blur-2xl shadow-[0_20px_60px_-24px_rgba(20,24,60,.45)]",
);

function formatSize(bytes: number): string {
  if (bytes <= 0) return "";
  const kb = bytes / 1024;
  return kb < 1024 ? `${Math.round(kb)} KB` : `${(kb / 1024).toFixed(1)} MB`;
}

function initials(name?: string | null): string {
  return (name ?? "?").split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
}

function appendDashboardInstruction(prompt: string, instruction: string): string {
  const cleanInstruction = instruction.trim();
  const base = prompt.trim();
  if (!cleanInstruction) return base;
  const entry = `QO'SHIMCHA DASHBOARD KO'RSATMASI:\n${cleanInstruction}`;
  return base.includes(entry) ? base : `${base}\n\n${entry}`.trim();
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

  const { data: tickets, isLoading, refetch } = useQuery({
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
  const canManage = useHasPermission("dashboard_files:manage");
  const [ordering, setOrdering] = useState(false);
  const [orderedTickets, setOrderedTickets] = useState<DashboardSummaryTicket[] | null>(null);
  const [savingOrder, setSavingOrder] = useState(false);
  const displayedTickets = orderedTickets ?? tickets ?? [];

  const moveTicket = (index: number, direction: -1 | 1) => {
    const target = index + direction;
    if (target < 0 || target >= displayedTickets.length) return;
    const next = [...displayedTickets];
    [next[index], next[target]] = [next[target], next[index]];
    setOrderedTickets(next);
  };

  const saveOrder = async () => {
    setSavingOrder(true);
    try {
      await dashboardFilesApi.reorderTickets(
        displayedTickets.map((ticket) => ticket.item_id),
        isUncategorized ? undefined : { category_id: categoryId },
      );
      await refetch();
      setOrderedTickets(null);
      setOrdering(false);
    } finally {
      setSavingOrder(false);
    }
  };

  return (
    // No max-width: the tickets span the full content area, edge to edge.
    <div className="max-w-full overflow-x-hidden p-4 sm:p-6 space-y-4 sm:space-y-5">
      <div className="flex min-w-0 items-center gap-3">
        <Link href="/dashboard-files">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <MSIcon name="arrow_back" className="h-4 w-4" />
          </Button>
        </Link>
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-[#4F6BED] to-[#7C3AED] shadow-[0_8px_20px_-8px_rgba(79,107,237,.9)]">
          <MSIcon name="lab_profile" className="h-6 w-6 text-white" />
        </span>
        <div className="flex-1 min-w-0">
          <h1 className="text-xl sm:text-2xl font-extrabold tracking-tight break-words">
            {title}
          </h1>
          <p className="text-[13px] text-muted-foreground">
            Tasdiqlangan hisobot xulosalari
            {(tickets ?? []).length > 0 && ` · ${(tickets ?? []).length} ta`}
          </p>
        </div>
        {canManage && (
          <Button
            size="sm"
            variant={ordering ? "default" : "outline"}
            onClick={() => ordering ? void saveOrder() : setOrdering(true)}
            disabled={savingOrder}
            aria-label={savingOrder ? "Saqlanmoqda" : ordering ? "Tartibni saqlash" : "Tartiblash"}
            className="h-10 shrink-0 px-2 sm:h-9 sm:px-3"
          >
            <MSIcon name={ordering ? "save" : "sort"} className="h-4 w-4 sm:mr-1" />
            <span className="hidden sm:inline">
              {savingOrder ? "Saqlanmoqda..." : ordering ? "Tartibni saqlash" : "Tartiblash"}
            </span>
          </Button>
        )}
      </div>

      {isLoading ? (
        <div className="space-y-4">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-40 w-full rounded-[24px]" />
          ))}
        </div>
      ) : (tickets ?? []).length === 0 ? (
        <Card className={cn(GLASS, "p-10 text-center")}>
          <MSIcon
            name="inbox"
            className="mx-auto mb-2 h-9 w-9 text-muted-foreground/60"
          />
          <p className="text-sm text-muted-foreground">
            Bu bo&apos;limda xulosa yo&apos;q
          </p>
        </Card>
      ) : (
        // One ticket per row.
        <div className="space-y-4 sm:space-y-5">
          {displayedTickets.map((t, index) => (
            <div key={t.id} className="flex items-start gap-2">
              {ordering && canManage && (
                <div className="flex shrink-0 flex-col gap-1 pt-5">
                  <Button size="icon" variant="outline" className="h-8 w-8" disabled={index === 0} onClick={() => moveTicket(index, -1)} aria-label="Yuqoriga olib chiqish"><MSIcon name="keyboard_arrow_up" className="h-4 w-4" /></Button>
                  <Button size="icon" variant="outline" className="h-8 w-8" disabled={index === displayedTickets.length - 1} onClick={() => moveTicket(index, 1)} aria-label="Pastga tushirish"><MSIcon name="keyboard_arrow_down" className="h-4 w-4" /></Button>
                </div>
              )}
              <div className="min-w-0 flex-1"><Ticket ticket={t} categoryId={categoryId} /></div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function Ticket({
  ticket,
  categoryId,
}: {
  ticket: DashboardSummaryTicket;
  categoryId: string;
}) {
  // Matn endi ASOSIY blok emas: asosiy blokda raqamli dashboard turadi, matn
  // esa Excel fayl chipi kabi tugma ostida ochiladi. Shuning uchun boshlang'ich
  // holat — yopiq.
  const [showText, setShowText] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [editing, setEditing] = useState(false);
  const me = useAuthStore((s) => s.user);
  const canManage = useHasPermission("dashboard_files:manage");
  const canEdit = canManage || ticket.author_id === me?.id;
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
    <Card id={`ticket-${ticket.id}`} className={cn(GLASS, "p-5 sm:p-6 space-y-4 scroll-mt-6")}>
      {/* Shisha ortidagi rang — blur aynan shuni sindiradi. */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 -right-16 h-56 w-56 rounded-full bg-[#4F6BED]/20 blur-3xl"
      />

      <div className="relative flex flex-col items-start gap-2 sm:flex-row sm:flex-wrap sm:items-start sm:gap-3">
        <span className="w-full break-words text-[15px] font-extrabold leading-snug text-[#343C6A] dark:text-foreground sm:w-auto sm:min-w-0 sm:flex-1 sm:text-[16px]">
          {ticket.title}
        </span>
        {ticket.executor_name && (
          <span className="inline-flex max-w-full items-center gap-1.5 rounded-full border border-white/60 bg-white/50 py-1 pl-1 pr-3 text-[12px] font-medium text-muted-foreground backdrop-blur-sm dark:border-white/10 dark:bg-white/10 sm:shrink-0">
            {ticket.executor_avatar_url ? (
              <img src={ticket.executor_avatar_url} alt="" className="h-5 w-5 rounded-full object-cover" />
            ) : (
              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[#4F6BED] text-[8px] font-bold text-white">{initials(ticket.executor_name)}</span>
            )}
            <span className="truncate">{ticket.executor_name}</span>
          </span>
        )}
        {canEdit && !editing && (
          <Button
            size="sm"
            className="h-10 shrink-0 px-3 text-xs sm:h-8"
            onClick={() => setEditing(true)}
          >
            <MSIcon name="tune" className="mr-1 h-4 w-4" />
            Tahrirlash rejimi
          </Button>
        )}
      </div>

      {editing ? (
        <TicketEditor
          ticket={ticket}
          categoryId={categoryId}
          canManage={canManage}
          onClose={() => setEditing(false)}
        />
      ) : (
        <>
          {/* Asosiy blok — raqamlar. Dashboard bo'lmasa (eski yuklamalar) matn
              o'sha eski o'rnida qoladi, aks holda bo'lim bo'm-bo'sh ko'rinardi. */}
          {hasDashboard ? (
            <div className="relative">
              <ReportDashboard data={ticket.dashboard} />
            </div>
          ) : (
            <p className="relative text-sm whitespace-pre-wrap">{ticket.summary_text}</p>
          )}

          {/* The two controls do different things, so they do not look alike: the
              text toggle is filled, the file is an outlined chip carrying its own
              name — no chance of reading one as the other. */}
          <div className="relative flex items-center gap-2 flex-wrap">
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
                className="h-8 max-w-full px-3 text-xs font-normal border-dashed"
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
              <span className={cn("text-xs font-medium", ticket.upload_overdue ? "text-red-600 dark:text-red-400" : "text-emerald-600 dark:text-emerald-400")}>
                {formatUzDate(ticket.uploaded_at, { year: true, time: true })}
              </span>
            )}
          </div>

          {hasDashboard && showText && (
            <p className="relative whitespace-pre-wrap rounded-[16px] border border-white/60 dark:border-white/10 bg-white/50 dark:bg-white/[.06] p-4 text-sm backdrop-blur-sm">
              {ticket.summary_text}
            </p>
          )}
        </>
      )}
    </Card>
  );
}

/**
 * Edit mode — one dashboard, built by picking cells.
 *
 * Used to hold three things at once: the item's PROMPT, the element forms
 * with their column pickers and aggregate dropdowns, and an extra instruction
 * for the model. All three are gone. The layout is now assembled by clicking
 * cells in a rendered copy of the uploaded sheet, and SubmissionDashboardEditor
 * owns that whole interaction.
 */
function TicketEditor({
  ticket,
  onClose,
}: {
  ticket: DashboardSummaryTicket;
  categoryId: string;
  canManage: boolean;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <Button size="sm" variant="ghost" className="h-8 px-2 text-xs" onClick={onClose}>
          <MSIcon name="arrow_back" className="mr-1 h-4 w-4" />
          Orqaga
        </Button>
        <div className="truncate text-sm font-medium">{ticket.title}</div>
      </div>
      <SubmissionDashboardEditor
        submissionId={ticket.id}
        itemId={ticket.item_id}
        initialSpec={(ticket.dashboard_spec as CellSpec | null) ?? EMPTY_SPEC}
        onSaved={() => {
          qc.invalidateQueries({ queryKey: ["dashboard-tickets"] });
          qc.invalidateQueries({ queryKey: ["dashboard-ticket-categories"] });
        }}
      />
    </div>
  );
}


