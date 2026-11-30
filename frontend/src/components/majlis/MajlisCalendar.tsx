"use client";

/**
 * Majlislar oy kalendari.
 *
 * NEGA YANGI KOMPONENT: mavjud `/calendar` sahifasi 547 qatorli bitta fayl —
 * uning oy setkasi eksport qilinmagan va topshiriq muddatlariga qattiq
 * bog'langan. Uni bo'laklarga ajratish ishlab turgan sahifani qayta yozish
 * bo'lardi. Shuning uchun setka shu yerda qayta yozildi, lekin YORDAMCHILAR
 * qayta ishlatildi: `jsDayToBackend` va `ymd` — `@/lib/businessCalendar` dan.
 *
 * Bir vaqtda FAQAT BITTA oy so'raladi (`/majlis/month`). Butun yil hech qachon
 * yuklanmaydi.
 *
 * Har kunda majlis soni kichik nuqta-sanoq bilan ko'rinadi; bugungi kun
 * ajratilgan; tanlangan kun URL da (`?day=`) — buni sahifa boshqaradi.
 *
 * BELGI RANGI: qizil — majlis hali bo'ladi, yashil — o'tib ketgan yoki bekor
 * qilingan. Bir kunda ikkalasi ham bo'lsa ikkita belgi yonma-yon turadi;
 * qo'shib yuborilsa qaysi biri qolganini bilib bo'lmasdi. Rang yolg'iz
 * ko'rsatkich emas — `aria-label` da ikkalasi ham so'z bilan aytiladi, aks
 * holda rang ajratmaydigan foydalanuvchi uchun farq yo'qolardi.
 */

import { useMemo } from "react";

import { MSIcon } from "@/components/ui/ms-icon";
import { jsDayToBackend, ymd } from "@/lib/businessCalendar";
import { tashkentToday } from "@/lib/majlisTime";

import { M } from "./strings";

/** Ikkala belgi uchun umumiy o'lcham — faqat rangi farq qiladi. */
const MARKER_BASE =
  "inline-flex h-[15px] min-w-[15px] items-center justify-center rounded-full px-1 text-[10px] font-bold leading-none";

/** Dushanbadan boshlanadigan 6×7 setka. */
function buildMonthGrid(year: number, month: number): Date[] {
  const first = new Date(year, month, 1);
  const shift = jsDayToBackend(first.getDay()); // dushanbagacha necha kun orqaga
  const start = new Date(first);
  start.setDate(first.getDate() - shift);
  const cells: Date[] = [];
  for (let i = 0; i < 42; i++) {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    cells.push(d);
  }
  return cells;
}

/** Bir kundagi majlislar soni, holati bo'yicha ajratilgan. */
export interface DayCounts {
  /** Hali bo'ladigan majlislar. */
  open: number;
  /** Tugagan yoki bekor qilinganlari. */
  closed: number;
}

export function MajlisCalendar({
  year,
  month, // 0-based
  counts,
  selectedDay,
  loading = false,
  onSelectDay,
  onMonthChange,
}: {
  year: number;
  month: number;
  counts: Record<string, DayCounts>;
  selectedDay: string | null;
  loading?: boolean;
  onSelectDay: (day: string) => void;
  onMonthChange: (year: number, month: number) => void;
}) {
  const cells = useMemo(() => buildMonthGrid(year, month), [year, month]);
  const today = tashkentToday();
  const total = useMemo(
    () =>
      Object.values(counts).reduce((sum, c) => sum + c.open + c.closed, 0),
    [counts],
  );

  const step = (delta: number) => {
    const d = new Date(year, month + delta, 1);
    onMonthChange(d.getFullYear(), d.getMonth());
  };

  return (
    <div className="rounded-[14px] border border-border/60 bg-card p-3.5">
      {/* ── Sarlavha va navigatsiya ─────────────────────────────────── */}
      <div className="mb-3 flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={() => step(-1)}
          aria-label={M.prevMonth}
          className="grid h-8 w-8 place-items-center rounded-md text-muted-foreground hover:bg-muted"
        >
          <MSIcon name="chevron_left" className="h-5 w-5" aria-hidden="true" />
        </button>

        <div className="flex items-center gap-2">
          <span className="text-sm font-bold text-[#343C6A] dark:text-foreground">
            {M.months[month]} {year}
          </span>
          <label className="sr-only" htmlFor="majlis-jump">
            {M.jumpToDate}
          </label>
          <input
            id="majlis-jump"
            type="date"
            value={selectedDay ?? ""}
            aria-label={M.jumpToDate}
            onChange={(e) => {
              const v = e.target.value;
              if (!v) return;
              const [y, m] = v.split("-").map(Number);
              if (y && m) onMonthChange(y, m - 1);
              onSelectDay(v);
            }}
            className="h-8 rounded-md border border-input bg-background px-2 text-xs outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
          />
        </div>

        <button
          type="button"
          onClick={() => step(1)}
          aria-label={M.nextMonth}
          className="grid h-8 w-8 place-items-center rounded-md text-muted-foreground hover:bg-muted"
        >
          <MSIcon name="chevron_right" className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      {/* ── Hafta kunlari ───────────────────────────────────────────── */}
      <div className="mb-1 grid grid-cols-7 gap-1">
        {M.weekdays.map((w) => (
          <div
            key={w}
            className="py-1 text-center text-[11px] font-semibold uppercase tracking-wide text-muted-foreground"
          >
            {w}
          </div>
        ))}
      </div>

      {/* ── Kunlar ──────────────────────────────────────────────────── */}
      <div className="grid grid-cols-7 gap-1" role="grid">
        {cells.map((d) => {
          const key = ymd(d);
          const inMonth = d.getMonth() === month;
          const cell = counts[key];
          const open = cell?.open ?? 0;
          const closed = cell?.closed ?? 0;
          const isToday = key === today;
          const isSelected = key === selectedDay;

          return (
            <button
              key={key}
              type="button"
              role="gridcell"
              aria-selected={isSelected}
              aria-label={
                open + closed > 0 ? M.dayCountAria(key, open, closed) : key
              }
              onClick={() => onSelectDay(key)}
              className={[
                "relative flex h-[42px] flex-col items-center justify-center rounded-[9px] text-sm transition-colors",
                inMonth ? "" : "opacity-35",
                isSelected
                  ? "bg-[#343C6A] font-bold text-white dark:bg-primary dark:text-primary-foreground"
                  : isToday
                    ? "border border-[#343C6A]/45 font-bold text-[#343C6A] dark:border-primary/50 dark:text-foreground"
                    : "hover:bg-muted",
              ].join(" ")}
            >
              <span className="leading-none">{d.getDate()}</span>
              {open + closed > 0 && (
                <span className="mt-1 flex items-center gap-[3px]">
                  {open > 0 && (
                    <span
                      className={[
                        MARKER_BASE,
                        isSelected
                          ? "bg-white text-[#B42318]"
                          : "bg-[#D92D20] text-white",
                      ].join(" ")}
                    >
                      {open > 9 ? "9+" : open}
                    </span>
                  )}
                  {closed > 0 && (
                    <span
                      className={[
                        MARKER_BASE,
                        isSelected
                          ? "bg-white text-[#0E6B4E]"
                          : "bg-[#12805C] text-white",
                      ].join(" ")}
                    >
                      {closed > 9 ? "9+" : closed}
                    </span>
                  )}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* ── Rang izohi ──────────────────────────────────────────────── */}
      {total > 0 && (
        <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-muted-foreground">
          <span className="inline-flex items-center gap-1.5">
            <span
              className="h-[9px] w-[9px] rounded-full bg-[#D92D20]"
              aria-hidden="true"
            />
            {M.legendUpcoming}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span
              className="h-[9px] w-[9px] rounded-full bg-[#12805C]"
              aria-hidden="true"
            />
            {M.legendClosed}
          </span>
        </div>
      )}

      {/* ── Bo'sh oy holati ─────────────────────────────────────────── */}
      {!loading && total === 0 && (
        <p className="mt-3 rounded-[10px] bg-muted/60 px-3 py-2.5 text-center text-xs text-muted-foreground">
          {M.monthEmpty}
        </p>
      )}
      {loading && (
        <p className="mt-3 text-center text-xs text-muted-foreground">
          {M.loading}
        </p>
      )}
    </div>
  );
}
