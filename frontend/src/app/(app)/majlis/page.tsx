"use client";

/**
 * Majlislar bo'limi.
 *
 * Kalendar → kun ro'yxati → batafsil. Etalon oqim: oy setkasidagi kunni bosish
 * o'sha kunning majlislarini ochadi, majlisni bosish to'liq ma'lumotni ochadi.
 *
 * TANLANGAN KUN URL DA (`?day=YYYY-MM-DD`): sahifa yangilansa yo'qolmaydi va
 * aniq bir kunni havola qilib yuborish mumkin. Bu `DayPicker` da allaqachon
 * qabul qilingan konvensiya, yangisi o'ylab topilmadi.
 *
 * Bir vaqtda FAQAT bitta oy so'raladi.
 */

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { MSIcon } from "@/components/ui/ms-icon";
import { MajlisCalendar, type DayCounts } from "@/components/majlis/MajlisCalendar";
import { MajlisCreateDialog } from "@/components/majlis/MajlisCreateDialog";
import { MajlisDayList } from "@/components/majlis/MajlisDayList";
import { MajlisDetail } from "@/components/majlis/MajlisDetail";
import { M } from "@/components/majlis/strings";
import { MAJLIS_TODAY_COUNT_KEY } from "@/lib/majlisBadge";
import {
  cancelMajlis,
  getMajlis,
  listDay,
  listMonth,
  type Majlis,
} from "@/lib/majlisApi";
import { tashkentToday } from "@/lib/majlisTime";
import { wsClient } from "@/lib/ws";

export default function MajlisPageRoute() {
  // `useSearchParams` Suspense chegarasini talab qiladi (Next App Router).
  return (
    <Suspense
      fallback={
        <p className="p-6 text-sm text-muted-foreground">{M.loading}</p>
      }
    >
      <MajlisPage />
    </Suspense>
  );
}

function MajlisPage() {
  const router = useRouter();
  const params = useSearchParams();
  const qc = useQueryClient();

  const urlDay = params.get("day");
  const selectedDay = useMemo(
    () => (urlDay && /^\d{4}-\d{2}-\d{2}$/.test(urlDay) ? urlDay : tashkentToday()),
    [urlDay],
  );

  const [anchor, setAnchor] = useState(() => {
    const [y, m] = selectedDay.split("-").map(Number);
    return { year: y, month: (m ?? 1) - 1 };
  });
  const [openId, setOpenId] = useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<Majlis | null>(null);
  const [busy, setBusy] = useState(false);

  // URL dagi kun oyi bilan setka mos yursin.
  useEffect(() => {
    const [y, m] = selectedDay.split("-").map(Number);
    if (y && m) setAnchor({ year: y, month: m - 1 });
  }, [selectedDay]);

  const monthKey = ["majlis", "month", anchor.year, anchor.month] as const;
  const dayKey = ["majlis", "day", selectedDay] as const;

  const monthQuery = useQuery({
    queryKey: monthKey,
    queryFn: () => listMonth(anchor.year, anchor.month + 1),
    staleTime: 30_000,
  });

  const dayQuery = useQuery({
    queryKey: dayKey,
    queryFn: () => listDay(selectedDay),
    staleTime: 30_000,
  });

  const detailQuery = useQuery({
    queryKey: ["majlis", "detail", openId],
    queryFn: () => getMajlis(openId as string),
    enabled: !!openId,
  });

  const counts = useMemo(() => {
    const map: Record<string, DayCounts> = {};
    for (const row of monthQuery.data ?? []) {
      map[row.day] = { open: row.count, closed: row.closed_count ?? 0 };
    }
    return map;
  }, [monthQuery.data]);

  const refreshAll = useCallback(() => {
    void qc.invalidateQueries({ queryKey: ["majlis"] });
    void qc.invalidateQueries({ queryKey: MAJLIS_TODAY_COUNT_KEY });
  }, [qc]);

  // Mavjud WebSocket kanali — yangi transport ham, polling ham qo'shilmadi.
  useEffect(() => {
    const offs = [
      wsClient.on("majlis.created", refreshAll),
      wsClient.on("majlis.updated", refreshAll),
      wsClient.on("majlis.cancelled", refreshAll),
    ];
    return () => offs.forEach((off) => off());
  }, [refreshAll]);

  const selectDay = (day: string) => {
    setOpenId(null);
    router.replace(`/majlis?day=${day}`, { scroll: false });
  };

  const onCancelMeeting = async () => {
    if (!detailQuery.data) return;
    if (!window.confirm(M.cancelMeetingConfirm)) return;
    setBusy(true);
    try {
      await cancelMajlis(detailQuery.data.id);
      refreshAll();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-4 p-4 sm:p-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[21px] font-bold text-[#343C6A] dark:text-foreground">
            {M.section}
          </h1>
          <p className="mt-0.5 text-[12.5px] text-muted-foreground">
            {M.sectionSubtitle}
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setEditing(null);
            setDialogOpen(true);
          }}
          className="inline-flex items-center gap-1.5 rounded-md bg-[#343C6A] px-3.5 py-2 text-sm font-semibold text-white hover:opacity-90 dark:bg-primary dark:text-primary-foreground"
        >
          <MSIcon name="add" className="h-4 w-4" aria-hidden="true" />
          {M.createNew}
        </button>
      </header>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)]">
        <MajlisCalendar
          year={anchor.year}
          month={anchor.month}
          counts={counts}
          selectedDay={selectedDay}
          loading={monthQuery.isLoading}
          onSelectDay={selectDay}
          onMonthChange={(y, m) => setAnchor({ year: y, month: m })}
        />

        <div className="flex flex-col gap-4">
          {openId && detailQuery.data ? (
            <MajlisDetail
              majlis={detailQuery.data}
              busy={busy}
              onBack={() => setOpenId(null)}
              onEdit={() => {
                setEditing(detailQuery.data ?? null);
                setDialogOpen(true);
              }}
              onCancelMeeting={onCancelMeeting}
            />
          ) : (
            <MajlisDayList
              day={selectedDay}
              items={dayQuery.data ?? []}
              loading={dayQuery.isLoading}
              selectedId={openId}
              onSelect={setOpenId}
            />
          )}

          {monthQuery.isError && (
            <p className="rounded-[10px] bg-destructive/10 px-3 py-2 text-xs text-destructive">
              {M.loadError}
            </p>
          )}
        </div>
      </div>

      <MajlisCreateDialog
        open={dialogOpen}
        existing={editing}
        onClose={() => {
          setDialogOpen(false);
          setEditing(null);
        }}
        onSaved={(saved) => {
          refreshAll();
          setOpenId(saved.id);
        }}
      />
    </div>
  );
}
