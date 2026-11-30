"use client";

/**
 * Ro'yxat ko'rinishi — `Mening majlislarim` va `Tarix` ikkalasi ham shu.
 *
 * Kalendar sahifasidan farqi: bu yerda kun tanlanmaydi. Savol boshqa —
 * «men nima chaqirganman?» va «nima bo'lib o'tdi?». Ikkalasiga ham sana
 * bo'yicha yurish emas, sahifalangan ro'yxat to'g'ri javob.
 *
 * Qatorni bosish o'sha majlisning to'liq ma'lumotini ochadi — tafsilot
 * komponenti kalendar sahifasidagi bilan bir xil (`MajlisDetail`),
 * ikkinchi nusxa yozilmadi.
 */

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { MSIcon } from "@/components/ui/ms-icon";
import {
  cancelMajlis,
  getMajlis,
  type MajlisListItem,
  type MajlisPage,
} from "@/lib/majlisApi";
import { MAJLIS_TODAY_COUNT_KEY } from "@/lib/majlisBadge";
import { formatUzDay, toTashkentDay, toTashkentTime } from "@/lib/majlisTime";

import { MajlisDetail } from "./MajlisDetail";
import { M } from "./strings";

const PAGE_SIZE = 20;

export function MajlisListView({
  title,
  subtitle,
  emptyText,
  queryKey,
  fetchPage,
  toggle,
}: {
  title: string;
  subtitle: string;
  emptyText: string;
  queryKey: readonly unknown[];
  fetchPage: (page: number, pageSize: number) => Promise<MajlisPage>;
  /** Ixtiyoriy: «Kutilayotgan / Yopilgan» almashtirgichi. */
  toggle?: { value: boolean; onChange: (closed: boolean) => void };
}) {
  const qc = useQueryClient();
  const [page, setPage] = useState(1);
  const [openId, setOpenId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const listQuery = useQuery({
    queryKey: [...queryKey, page],
    queryFn: () => fetchPage(page, PAGE_SIZE),
    staleTime: 30_000,
  });

  const detailQuery = useQuery({
    queryKey: ["majlis", "detail", openId],
    queryFn: () => getMajlis(openId as string),
    enabled: !!openId,
  });

  const data = listQuery.data;
  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["majlis"] });
    void qc.invalidateQueries({ queryKey: MAJLIS_TODAY_COUNT_KEY });
  };

  const onCancelMeeting = async () => {
    if (!detailQuery.data) return;
    if (!window.confirm(M.cancelMeetingConfirm)) return;
    setBusy(true);
    try {
      await cancelMajlis(detailQuery.data.id);
      refresh();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-4 p-4 sm:p-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[21px] font-bold text-[#343C6A] dark:text-foreground">
            {title}
          </h1>
          <p className="mt-0.5 text-[12.5px] text-muted-foreground">
            {subtitle}
            {data ? ` · ${M.totalCount(data.total)}` : ""}
          </p>
        </div>

        {toggle && (
          <div className="inline-flex gap-1 rounded-[10px] bg-muted p-0.5">
            {[
              { label: M.showUpcoming, closed: false },
              { label: M.showClosed, closed: true },
            ].map((t) => (
              <button
                key={t.label}
                type="button"
                onClick={() => {
                  setPage(1);
                  setOpenId(null);
                  toggle.onChange(t.closed);
                }}
                aria-pressed={toggle.value === t.closed}
                className={`rounded-[8px] px-3 py-1.5 text-xs font-semibold transition-colors ${
                  toggle.value === t.closed
                    ? "bg-card text-[#343C6A] shadow-sm dark:text-foreground"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        )}
      </header>

      {openId && detailQuery.data ? (
        <MajlisDetail
          majlis={detailQuery.data}
          busy={busy}
          onBack={() => setOpenId(null)}
          onCancelMeeting={onCancelMeeting}
        />
      ) : (
        <section className="rounded-[14px] border border-border/60 bg-card p-3.5">
          {listQuery.isLoading && (
            <p className="py-8 text-center text-xs text-muted-foreground">
              {M.loading}
            </p>
          )}

          {listQuery.isError && (
            <p className="rounded-[10px] bg-destructive/10 px-3 py-2 text-xs text-destructive">
              {M.loadError}
            </p>
          )}

          {!listQuery.isLoading && data && data.items.length === 0 && (
            <p className="rounded-[10px] bg-muted/60 px-3 py-8 text-center text-xs text-muted-foreground">
              {emptyText}
            </p>
          )}

          {data && data.items.length > 0 && (
            <ul className="flex flex-col gap-2">
              {data.items.map((m) => (
                <Row key={m.id} item={m} onSelect={() => setOpenId(m.id)} />
              ))}
            </ul>
          )}

          {data && totalPages > 1 && (
            <div className="mt-3 flex items-center justify-center gap-3">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded-md border border-border px-3 py-1 text-xs font-semibold hover:bg-muted disabled:opacity-40"
              >
                {M.prevPage}
              </button>
              <span className="text-xs tabular-nums text-muted-foreground">
                {M.pageOf(page, totalPages)}
              </span>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="rounded-md border border-border px-3 py-1 text-xs font-semibold hover:bg-muted disabled:opacity-40"
              >
                {M.nextPage}
              </button>
            </div>
          )}
        </section>
      )}
    </div>
  );
}

function Row({
  item,
  onSelect,
}: {
  item: MajlisListItem;
  onSelect: () => void;
}) {
  const cancelled = item.status === "cancelled";
  const finished =
    new Date(item.starts_at).getTime() + item.duration_minutes * 60_000 <=
    Date.now();

  return (
    <li>
      <button
        type="button"
        onClick={onSelect}
        className="w-full rounded-[10px] border border-border/60 p-3 text-left transition-colors hover:bg-muted/60"
      >
        <div className="flex items-start gap-2.5">
          <span className="mt-[1px] shrink-0 rounded-md bg-[#343C6A]/10 px-2 py-0.5 text-[12px] font-bold tabular-nums text-[#343C6A] dark:bg-primary/20 dark:text-foreground">
            {toTashkentTime(item.starts_at)}
          </span>
          <div className="min-w-0 flex-1">
            <div
              className={`truncate text-[13.5px] font-semibold text-[#343C6A] dark:text-foreground ${
                cancelled ? "line-through" : ""
              }`}
            >
              {item.title}
            </div>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted-foreground">
              <span className="inline-flex items-center gap-1">
                <MSIcon
                  name="calendar_month"
                  className="h-[14px] w-[14px]"
                  aria-hidden="true"
                />
                {formatUzDay(toTashkentDay(item.starts_at))}
              </span>
              <span className="inline-flex items-center gap-1">
                <MSIcon name="group" className="h-[14px] w-[14px]" aria-hidden="true" />
                {M.participantsShort(item.participant_count)}
              </span>
              {item.file_count > 0 && (
                <span className="inline-flex items-center gap-1">
                  <MSIcon
                    name="attach_file"
                    className="h-[14px] w-[14px]"
                    aria-hidden="true"
                  />
                  {M.filesShort(item.file_count)}
                </span>
              )}
              {cancelled ? (
                <span className="rounded-full bg-destructive/12 px-2 py-0.5 font-bold text-destructive">
                  {M.cancelledTag}
                </span>
              ) : finished ? (
                <span className="rounded-full bg-muted px-2 py-0.5 font-bold text-muted-foreground">
                  {M.finishedTag}
                </span>
              ) : null}
            </div>
          </div>
        </div>
      </button>
    </li>
  );
}
