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
  ReportDashboardSpec,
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
import DashboardSpecEditor, {
  apiErrorMessage,
  EMPTY_SPEC,
  type SpecPreview,
} from "@/components/reports/DashboardSpecEditor";
import ManualDashboardEditor from "@/components/reports/ManualDashboardEditor";
import { formatUzDate } from "@/lib/businessCalendar";
import { cn } from "@/lib/utils";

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
        <Link href="/dashboard">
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
 * Tahrirlash rejimi — bitta dashboardning to'liq tahriri.
 *
 * Uch narsa bir joyda: topshiriq PROMTI, dashboard ELEMENTLARI (blok ostidagi
 * formalar, sudrab tartiblash, qo'lda qo'shish) va AI'ga qo'shimcha ko'rsatma.
 * Har bir qadam serverda hisoblanadi, lekin `persist=false` bilan — ya'ni
 * hech kim ko'radigan holat o'zgarmaydi. «Saqlash» esa ta'rifni ham shu
 * yuklamaga, ham TOPSHIRIQNING o'ziga yozadi: keyingi fayl ham shu ko'rinishda
 * hisoblanadi.
 */
function TicketEditor({
  ticket,
  categoryId,
  canManage,
  onClose,
}: {
  ticket: DashboardSummaryTicket;
  categoryId: string;
  canManage: boolean;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const savedSpec = ticket.dashboard_spec ?? EMPTY_SPEC;
  const savedPrompt = ticket.prompt_text ?? "";

  const [draftSpec, setDraftSpec] = useState<ReportDashboardSpec | null>(savedSpec);
  const [title, setTitle] = useState(ticket.title);
  const [prompt, setPrompt] = useState(savedPrompt);
  const [saving, setSaving] = useState(false);
  const [busyAi, setBusyAi] = useState(false);
  const [manualMode, setManualMode] = useState(false);
  const [manualDashboard, setManualDashboard] = useState<ReportDashboardData>(
    ticket.dashboard ?? { banners: [], kpis: [], highlights: [], charts: [], tables: [], notes: [] },
  );
  const [err, setErr] = useState<string | null>(null);
  // Qaytadan yaratilgan ko'rinish tahrirlagichga BOSHLANG'ICH holat sifatida
  // uzatiladi — `key` bilan birga u tahrirlagichni yangi ta'rif bilan qayta
  // quradi (aks holda eski preview ekranda qolib ketardi).
  const [previewData, setPreviewData] = useState<SpecPreview | null>(null);

  const { data: sheets } = useQuery({
    queryKey: ["submission-sheets", ticket.id],
    queryFn: () =>
      dashboardFilesApi
        .submissionSheets(ticket.id)
        .then((r) => r.data as ReportSheet[]),
    staleTime: 5 * 60_000,
  });

  const initialPreview = useMemo<SpecPreview | null>(
    () =>
      ticket.dashboard
        ? { spec: savedSpec, dashboard: ticket.dashboard, sheets: [], ai_error: null }
        : null,
    [ticket.dashboard, savedSpec],
  );

  /** Oldindan ko'rish — natija qaytariladi, lekin saqlanmaydi.
   *
   *  Promt saqlanmagan bo'lsa ham AI shu yerdagi QORALAMA promtni oladi:
   *  admin avval sinab ko'radi, keyin saqlaydi. */
  const preview = useCallback(
    async (
      next: ReportDashboardSpec,
      aiPrompt?: string,
      regenerate = false,
      block?: { kind: string; index: number; prompt: string },
    ): Promise<SpecPreview> => {
      const res = await dashboardFilesApi.updateSubmissionDashboard(
        ticket.id,
        next,
        false,
        aiPrompt,
        false, // persist=false — bu faqat ko'rish
        {
          title: title.trim(),
          regenerate,
          // Oddiy recompute promtdan foydalanmaydi. Saqlangan uzun promtni
          // bekorga yuborish request validation'ni yiqitmasin.
          prompt_override: aiPrompt || regenerate || block ? prompt : undefined,
          block,
        },
      );
      return res.data as SpecPreview;
    },
    [ticket.id, prompt, title],
  );

  const recompute = useCallback(
    (next: ReportDashboardSpec) => preview(next),
    [preview],
  );
  const askAi = useCallback(
    async (next: ReportDashboardSpec, aiPrompt: string) => {
      const data = await preview(next, aiPrompt);
      if (!data.ai_error) {
        setPrompt((current) => appendDashboardInstruction(current, aiPrompt));
      }
      return data;
    },
    [preview],
  );
  /** Bitta elementni promt bilan qayta yozdirish — qolganlariga tegmaydi. */
  const askBlockAi = useCallback(
    async (
      next: ReportDashboardSpec,
      kind: string,
      index: number,
      blockPrompt: string,
    ) => {
      const data = await preview(next, undefined, false, {
        kind,
        index,
        prompt: blockPrompt,
      });
      if (!data.ai_error) {
        setPrompt((current) => appendDashboardInstruction(current, blockPrompt));
      }
      return data;
    },
    [preview],
  );

  const promptChanged = prompt.trim() !== savedPrompt.trim();

  /** «Promt bo'yicha qaytadan yaratish» — ko'rinish NOLDAN tuziladi.
   *  Mavjud bloklar namuna ham bo'lmaydi, shuning uchun tasdiq so'raladi. */
  const regenerate = async () => {
    if (
      !window.confirm(
        "Dashboard promt bo'yicha qaytadan tuziladi va hozirgi bloklar " +
          "o'rnini yangilari egallaydi. Davom etilsinmi?",
      )
    )
      return;
    setBusyAi(true);
    setErr(null);
    try {
      const data = await preview(draftSpec ?? EMPTY_SPEC, undefined, true);
      setDraftSpec(data.spec);
      setPreviewData(data);
      setErr(data.ai_error ?? null);
    } catch (e: unknown) {
      setErr(apiErrorMessage(e, "AI qaytadan tuza olmadi."));
    } finally {
      setBusyAi(false);
    }
  };

  const save = async () => {
    setSaving(true);
    setErr(null);
    try {
      // Promt topshiriqning o'ziga tegishli — u dashboard ta'rifidan alohida
      // saqlanadi va keyingi yuklamalarda AI'ga shu matn boradi.
      if (canManage && promptChanged && prompt.trim()) {
        await dashboardFilesApi.updateItem(ticket.item_id, {
          prompt_text: prompt.trim(),
        });
      }
      await dashboardFilesApi.updateSubmissionDashboard(
        ticket.id,
        draftSpec ?? EMPTY_SPEC,
        canManage, // xodim faqat o'z yuklamasini, admin esa shablonni ham yangilaydi
        undefined,
        true, // persist
        { title: title.trim() },
      );
      await qc.invalidateQueries({ queryKey: ["dashboard-tickets", categoryId] });
      onClose();
    } catch (e: unknown) {
      setErr(apiErrorMessage(e, "Saqlab bo'lmadi."));
    } finally {
      setSaving(false);
    }
  };

  const saveManualDashboard = async () => {
    setSaving(true);
    setErr(null);
    try {
      await dashboardFilesApi.updateSubmissionDashboard(
        ticket.id,
        draftSpec ?? EMPTY_SPEC,
        false,
        undefined,
        true,
        { title: title.trim(), manual_dashboard: manualDashboard },
      );
      await qc.invalidateQueries({ queryKey: ["dashboard-tickets", categoryId] });
      onClose();
    } catch (e: unknown) {
      setErr(apiErrorMessage(e, "Qo'lda tahrirlarni saqlab bo'lmadi."));
    } finally {
      setSaving(false);
    }
  };

  const removeDashboard = async () => {
    if (!window.confirm("Dashboard va unga bog'langan topshiriq butunlay o'chiriladi. Davom etilsinmi?")) return;
    setSaving(true);
    setErr(null);
    try {
      await dashboardFilesApi.removeItem(ticket.item_id);
      await qc.invalidateQueries({ queryKey: ["dashboard-tickets", categoryId] });
      onClose();
    } catch (e: unknown) {
      setErr(apiErrorMessage(e, "Dashboardni o'chirib bo'lmadi."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="relative space-y-3 rounded-[20px] border border-[#4F6BED]/40 bg-[#4F6BED]/[0.05] p-4 backdrop-blur-sm">
      <div className="flex items-center gap-2 flex-wrap">
        <MSIcon name="tune" className="h-4 w-4 text-[#4F6BED]" />
        <span className="text-sm font-bold text-[#4F6BED]">Tahrirlash rejimi</span>
        <span className="text-[11px] text-muted-foreground">
          o&apos;zgarishlar «Saqlash» bosilgunicha hech kimga ko&apos;rinmaydi
        </span>
        <div className="ml-auto flex max-w-full flex-wrap items-center justify-end gap-2">
          <Button
            size="sm"
            variant="secondary"
            className="h-8 px-3 text-xs"
            disabled={saving || busyAi}
            onClick={() => void regenerate()}
            title="Ko'rinish promt bo'yicha noldan tuziladi"
          >
            <MSIcon name="auto_awesome" className="mr-1 h-4 w-4" />
            {busyAi ? "Yaratilmoqda..." : "Promt bo'yicha qaytadan yaratish"}
          </Button>
          <Button
            size="sm"
            variant="secondary"
            className="h-8 px-3 text-xs"
            disabled={saving || !ticket.dashboard}
            onClick={() => setManualMode((open) => !open)}
          >
            <MSIcon name="edit" className="mr-1 h-4 w-4" />
            {manualMode ? "Oddiy tahrirlash" : "Manual tahrirlash"}
          </Button>
          <Button
            size="sm"
            variant="outline"
            className="h-8 px-3 text-xs"
            disabled={saving}
            onClick={onClose}
          >
            Bekor qilish
          </Button>
          <Button size="sm" className="h-8 px-3 text-xs" disabled={saving || !title.trim()} onClick={save}>
            <MSIcon name="save" className="mr-1 h-4 w-4" />
            {saving ? "Saqlanmoqda..." : "Saqlash"}
          </Button>
          {canManage && <Button
            size="sm"
            variant="destructive"
            className="h-8 px-3 text-xs"
            disabled={saving}
            onClick={() => void removeDashboard()}
          >
            <MSIcon name="delete" className="mr-1 h-4 w-4" />
            Dashboardni o&apos;chirish
          </Button>}
        </div>
      </div>

      {err && <p className="text-xs text-destructive">{err}</p>}

      <div className="space-y-1.5 rounded-[14px] border border-white/60 bg-white/50 p-3 dark:border-white/10 dark:bg-white/[.06]">
        <label
          htmlFor={`dashboard-title-${ticket.id}`}
          className="flex items-center gap-1.5 text-[11px] font-semibold text-muted-foreground"
        >
          <MSIcon name="title" className="h-3.5 w-3.5" />
          Dashboard sarlavhasi
          {title.trim() !== ticket.title.trim() && (
            <span className="rounded-full bg-amber-500/15 px-1.5 py-px text-[10px] text-amber-600">
              o&apos;zgardi
            </span>
          )}
        </label>
        <Input
          id={`dashboard-title-${ticket.id}`}
          value={title}
          maxLength={255}
          aria-invalid={!title.trim()}
          aria-describedby={!title.trim() ? `dashboard-title-error-${ticket.id}` : undefined}
          onChange={(event) => setTitle(event.target.value)}
          placeholder="Dashboard sarlavhasini kiriting"
        />
        {!title.trim() && (
          <p id={`dashboard-title-error-${ticket.id}`} className="text-[10px] text-destructive">
            Sarlavha bo&apos;sh bo&apos;lishi mumkin emas.
          </p>
        )}
      </div>

      {/* Topshiriq promti — dashboard shu matndan tug'iladi, shuning uchun u
          tahrirlagichning boshida turadi. */}
      {canManage && <div className="space-y-1.5 rounded-[14px] border border-white/60 dark:border-white/10 bg-white/50 dark:bg-white/[.06] p-3">
        <label
          htmlFor={`prompt-${ticket.id}`}
          className="flex items-center gap-1.5 text-[11px] font-semibold text-muted-foreground"
        >
          <MSIcon name="edit_note" className="h-3.5 w-3.5" />
          Topshiriq promti
          {promptChanged && (
            <span className="rounded-full bg-amber-500/15 px-1.5 py-px text-[10px] text-amber-600">
              o&apos;zgardi
            </span>
          )}
        </label>
        <Textarea
          id={`prompt-${ticket.id}`}
          rows={3}
          className="text-xs"
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="Masalan: hududlar kesimida reja va amalda ustunlari bo'yicha mini jadval"
        />
        <p className="text-[10px] text-muted-foreground">
          Saqlanganda promt topshiriqqa yoziladi — keyingi yuklamalarda AI shu
          ko&apos;rsatmaga amal qiladi.
        </p>
      </div>}

      {manualMode ? (
        <>
          <ManualDashboardEditor value={manualDashboard} onChange={setManualDashboard} />
          <Button size="sm" className="h-8 px-3 text-xs" disabled={saving || !title.trim()} onClick={saveManualDashboard}>
            <MSIcon name="save" className="mr-1 h-4 w-4" />
            {saving ? "Saqlanmoqda..." : "Manual tahrirlarni saqlash"}
          </Button>
        </>
      ) : (
      <DashboardSpecEditor
        // Qaytadan yaratilganda tahrirlagich yangi ta'rif bilan qayta
        // quriladi — ichki `preview` holati eskisida qolib ketmasin.
        key={previewData ? "regenerated" : "initial"}
        file={null}
        promptText={prompt}
        title={title}
        spec={draftSpec}
        onSpecChange={setDraftSpec}
        recompute={recompute}
        askAi={askAi}
        askBlockAi={askBlockAi}
        availableSheets={sheets}
        initialPreview={previewData ?? initialPreview}
        recomputeLabel="Qayta hisoblash"
        // Blok qo'shilgan/o'chirilgan/sudralganda natija DARHOL qayta
        // hisoblanadi. Bu xavfsiz, chunki tahrirlash rejimida hisoblash
        // `persist=false` bilan ketadi — DB'ga hech narsa yozilmaydi.
        autoApply
      />
      )}
    </div>
  );
}
