"use client";

/**
 * DayPicker — `Ko'rib chiqish` uchun ixcham kun boshqaruvi.
 *
 *     ‹   Bugun   ›   [kalendar]
 *
 * O'lchov: uch kun oldingi murojaat qolib ketgan xodim uni IKKI bosishda
 * topib yubora olishi kerak. Shuning uchun oy panelida har bir kunning
 * kutayotgan soni ko'rinadi — qaysi kunda ish qolgani bir qarashda bilinadi.
 *
 * Tanlangan kun URL da (`?day=YYYY-MM-DD`) saqlanadi: sahifa yangilansa ham
 * yo'qolmaydi va aniq bir kunni havola qilib yuborish mumkin.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { MSIcon } from "@/components/ui/ms-icon";
import { listDayCounts, type DayCount } from "@/lib/assistantApi";

import { S } from "./strings";

/** `YYYY-MM-DD` — mahalliy kun, UTC emas (`toISOString` kunni surib yuboradi). */
export function toDayKey(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function fromDayKey(key: string): Date | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(key);
  if (!m) return null;
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return Number.isNaN(d.getTime()) ? null : d;
}

/** Kunning [boshi, ertangi kun boshi) oralig'i — server shu ikki instantni oladi. */
export function dayRange(day: Date): { from: Date; to: Date } {
  const from = new Date(day.getFullYear(), day.getMonth(), day.getDate(), 0, 0, 0, 0);
  const to = new Date(from);
  to.setDate(to.getDate() + 1);
  return { from, to };
}

function addDays(d: Date, n: number): Date {
  const next = new Date(d);
  next.setDate(next.getDate() + n);
  return next;
}

function sameDay(a: Date, b: Date): boolean {
  return toDayKey(a) === toDayKey(b);
}

const WEEKDAYS = ["Du", "Se", "Cho", "Pa", "Ju", "Sha", "Ya"];
const MONTHS = [
  "Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun",
  "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr",
];

export function dayLabel(day: Date): string {
  const today = new Date();
  if (sameDay(day, today)) return S.dayToday;
  if (sameDay(day, addDays(today, -1))) return S.dayYesterday;
  return `${day.getDate()} ${MONTHS[day.getMonth()]} ${day.getFullYear()}`;
}

export function DayPicker({
  day,
  onChange,
}: {
  day: Date;
  onChange: (next: Date) => void;
}) {
  const [open, setOpen] = useState(false);
  const [month, setMonth] = useState(() => new Date(day.getFullYear(), day.getMonth(), 1));
  const [counts, setCounts] = useState<Record<string, DayCount>>({});
  const boxRef = useRef<HTMLDivElement>(null);

  const today = useMemo(() => new Date(), []);
  const isToday = sameDay(day, today);

  // Kalendar ochilganda faqat KO'RINAYOTGAN oyning sanog'i olinadi —
  // hamma kunning ma'lumoti bir yo'la yuklanmaydi.
  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    const from = new Date(month.getFullYear(), month.getMonth(), 1);
    const to = new Date(month.getFullYear(), month.getMonth() + 1, 1);
    void listDayCounts(from, to)
      .then((rows) => {
        if (cancelled) return;
        const map: Record<string, DayCount> = {};
        for (const r of rows) map[r.day] = r;
        setCounts(map);
      })
      .catch(() => {
        // Sanoq ko'rinmasa ham kun tanlash ishlayveradi.
      });
    return () => {
      cancelled = true;
    };
  }, [open, month]);

  useEffect(() => {
    if (!open) return;
    const onDocDown = (e: MouseEvent) => {
      const node = boxRef.current;
      if (node && e.target instanceof Node && node.contains(e.target)) return;
      setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDocDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const pick = useCallback(
    (next: Date) => {
      onChange(next);
      setOpen(false);
    },
    [onChange],
  );

  // Dushanbadan boshlanadigan oy to'ri.
  const cells = useMemo(() => {
    const first = new Date(month.getFullYear(), month.getMonth(), 1);
    const lead = (first.getDay() + 6) % 7; // Yakshanba=0 → Dushanba=0
    const daysInMonth = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
    const out: (Date | null)[] = Array.from({ length: lead }, () => null);
    for (let i = 1; i <= daysInMonth; i += 1) {
      out.push(new Date(month.getFullYear(), month.getMonth(), i));
    }
    return out;
  }, [month]);

  return (
    <div ref={boxRef} className="relative flex items-center gap-1">
      <button
        type="button"
        onClick={() => onChange(addDays(day, -1))}
        aria-label={S.dayPrev}
        title={S.dayPrev}
        className="inline-flex h-9 w-9 items-center justify-center rounded-md border text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
      >
        <MSIcon name="chevron_left" className="h-4 w-4" aria-hidden="true" />
      </button>

      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="dialog"
        aria-expanded={open}
        className="inline-flex h-9 min-w-[9.5rem] items-center justify-center gap-1.5 rounded-md border px-3 text-sm font-semibold transition-colors hover:bg-muted"
      >
        <MSIcon name="calendar_month" className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
        {dayLabel(day)}
      </button>

      <button
        type="button"
        onClick={() => onChange(addDays(day, 1))}
        disabled={isToday}
        aria-label={S.dayNext}
        title={S.dayNext}
        className="inline-flex h-9 w-9 items-center justify-center rounded-md border text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-40 disabled:hover:bg-transparent"
      >
        <MSIcon name="chevron_right" className="h-4 w-4" aria-hidden="true" />
      </button>

      {!isToday && (
        <button
          type="button"
          onClick={() => onChange(new Date())}
          className="ml-1 inline-flex h-9 items-center rounded-md px-2.5 text-xs font-semibold text-primary transition-colors hover:bg-primary/10"
        >
          {S.dayGoToday}
        </button>
      )}

      {open && (
        <div
          role="dialog"
          aria-label={S.dayPick}
          className="absolute left-0 top-11 z-30 w-[19rem] rounded-lg border bg-popover p-3 shadow-lg"
        >
          <div className="mb-2 flex items-center justify-between">
            <button
              type="button"
              onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}
              aria-label={S.dayPrev}
              className="inline-flex h-7 w-7 items-center justify-center rounded text-muted-foreground hover:bg-muted"
            >
              <MSIcon name="chevron_left" className="h-4 w-4" aria-hidden="true" />
            </button>
            <span className="text-sm font-semibold">
              {MONTHS[month.getMonth()]} {month.getFullYear()}
            </span>
            <button
              type="button"
              onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}
              aria-label={S.dayNext}
              className="inline-flex h-7 w-7 items-center justify-center rounded text-muted-foreground hover:bg-muted"
            >
              <MSIcon name="chevron_right" className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          <div className="grid grid-cols-7 gap-1 text-center">
            {WEEKDAYS.map((w) => (
              <span key={w} className="py-1 text-[10px] font-semibold uppercase text-muted-foreground">
                {w}
              </span>
            ))}
            {cells.map((cell, i) => {
              if (!cell) return <span key={`pad-${i}`} />;
              const key = toDayKey(cell);
              const info = counts[key];
              const selected = sameDay(cell, day);
              const future = cell.getTime() > today.getTime() && !sameDay(cell, today);
              return (
                <button
                  key={key}
                  type="button"
                  disabled={future}
                  onClick={() => pick(cell)}
                  aria-label={
                    info?.pending
                      ? `${cell.getDate()} ${MONTHS[cell.getMonth()]} — ${info.pending} ${S.dayPendingSuffix}`
                      : `${cell.getDate()} ${MONTHS[cell.getMonth()]}`
                  }
                  className={`relative flex h-9 flex-col items-center justify-center rounded-md text-xs transition-colors ${
                    selected
                      ? "bg-primary font-semibold text-primary-foreground"
                      : sameDay(cell, today)
                        ? "border border-primary/50 font-semibold"
                        : "hover:bg-muted"
                  } ${future ? "opacity-30" : ""}`}
                >
                  {cell.getDate()}
                  {!!info?.pending && (
                    <span
                      aria-hidden="true"
                      className={`absolute bottom-1 h-1.5 w-1.5 rounded-full ${
                        selected ? "bg-primary-foreground" : "bg-red-600"
                      }`}
                    />
                  )}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
