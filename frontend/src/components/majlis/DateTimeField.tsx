"use client";

/**
 * Sana va vaqt — daqiqagacha, DOIM 24 SOATLIK.
 *
 * NEGA `<input type="time">` EMAS: u AM/PM ko'rsatishini brauzer/tizim tilidan
 * oladi va uni HTML atributi bilan majburlab bo'lmaydi. Ingliz tilidagi
 * Windows'da o'tirgan xodimga `02:45 PM` chiqardi — hokimlikda bu tushunarsiz
 * va xato vaqt kiritishga olib keladi. Shuning uchun soat va daqiqa alohida
 * maydon: nima bo'lishidan qat'i nazar `15:30` ko'rinadi.
 *
 * Kiritish:
 *   • yozish — «9» yozib chiqsa «09» ga to'ldiriladi
 *   • ↑ / ↓ — soat 1 ga, daqiqa 5 ga o'zgaradi (majlis odatda yaxlit vaqtga)
 *   • chegaradan chiqqan qiymat qisiladi (25 → 23, 70 → 59)
 *   • yonidagi tugmalar — eng ko'p uchraydigan vaqtlar, ikki bosishda to'ldirish
 *
 * Sana uchun `<input type="date">` qoladi: u faqat raqam ko'rsatadi
 * (`03/08/2026`), inglizcha so'z chiqmaydi, va tizim kalendarini ochadi.
 */

import { useEffect, useRef, useState } from "react";

import { M } from "./strings";
import { tashkentToday } from "@/lib/majlisTime";

const QUICK_TIMES = ["09:00", "10:00", "11:00", "14:00", "15:00", "16:00"];

const pad = (n: number) => String(n).padStart(2, "0");

function clamp(value: number, max: number): number {
  if (Number.isNaN(value)) return 0;
  return Math.min(max, Math.max(0, value));
}

export function DateTimeField({
  day,
  time,
  onChange,
  disabled = false,
  invalid = false,
  id = "majlis-when",
}: {
  day: string; // YYYY-MM-DD
  time: string; // HH:mm — 24 soatlik
  onChange: (day: string, time: string) => void;
  disabled?: boolean;
  invalid?: boolean;
  id?: string;
}) {
  const [hh, mm] = (time || "00:00").split(":");
  // Yozish paytida maydon vaqtincha «9» yoki bo'sh bo'lishi mumkin, shuning
  // uchun tashqi qiymatdan alohida holat.
  const [hourText, setHourText] = useState(hh ?? "00");
  const [minText, setMinText] = useState(mm ?? "00");
  const editing = useRef<"h" | "m" | null>(null);

  // Tashqi qiymat o'zgarsa (tez tanlash tugmasi, tahrirlash rejimi) matnni
  // yangilaymiz — LEKIN foydalanuvchi yozayotgan maydonga tegmaymiz, aks holda
  // «1» yozgan zahoti «01» ga aylanib, ikkinchi raqamni yozib bo'lmaydi.
  useEffect(() => {
    const [h, m] = (time || "00:00").split(":");
    if (editing.current !== "h") setHourText(h ?? "00");
    if (editing.current !== "m") setMinText(m ?? "00");
  }, [time]);

  /**
   * Qiymatni DARHOL yuqoriga uzatamiz, faqat `blur` ga tayanmaymiz.
   * `blur` hodisasi ba'zi holatlarda umuman kelmaydi (masalan Enter bilan
   * yuborilganda yoki oyna fokusda bo'lmaganda), o'shanda forma eski vaqtni
   * saqlab yuborardi — ya'ni xodim ko'rgan vaqt bilan saqlangan vaqt boshqa
   * bo'lardi. Bu funksiyaning eng jimgina va eng yomon nosozligi.
   */
  const commit = (hRaw: string, mRaw: string) => {
    const h = clamp(parseInt(hRaw || "0", 10), 23);
    const m = clamp(parseInt(mRaw || "0", 10), 59);
    onChange(day, `${pad(h)}:${pad(m)}`);
  };

  const step = (which: "h" | "m", delta: number) => {
    const h = clamp(parseInt(hourText || "0", 10), 23);
    const m = clamp(parseInt(minText || "0", 10), 59);
    if (which === "h") {
      onChange(day, `${pad((h + delta + 24) % 24)}:${pad(m)}`);
    } else {
      const next = m + delta;
      // Daqiqa to'lib toshsa soat ham suriladi — bu kutilgan xatti-harakat.
      const carry = Math.floor(next / 60);
      onChange(day, `${pad((h + carry + 24) % 24)}:${pad(((next % 60) + 60) % 60)}`);
    }
  };

  const border = invalid
    ? "border-destructive focus-within:ring-destructive/40"
    : "border-input focus-within:ring-ring/40";

  const cell =
    "w-9 bg-transparent text-center text-sm tabular-nums outline-none disabled:opacity-50";

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <input
          id={id}
          type="date"
          value={day}
          min={tashkentToday()}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value, time)}
          className={`h-9 rounded-md border ${
            invalid ? "border-destructive" : "border-input"
          } bg-background px-2.5 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring/40 disabled:opacity-50`}
        />

        {/* 24 soatlik vaqt — AM/PM yo'q, brauzer tiliga bog'liq emas */}
        <div
          className={`flex h-9 items-center rounded-md border ${border} bg-background px-2 focus-within:ring-2`}
          role="group"
          aria-label={M.labelWhen}
        >
          <input
            type="text"
            inputMode="numeric"
            maxLength={2}
            disabled={disabled}
            value={hourText}
            aria-label={M.hourAria}
            onFocus={(e) => {
              editing.current = "h";
              // Bosgan zahoti butun qiymat belgilanadi — xodim avval
              // o'chirib, keyin yozishi shart emas, to'g'ridan-to'g'ri
              // yozaveradi va eski raqam almashadi.
              e.currentTarget.select();
            }}
            onClick={(e) => e.currentTarget.select()}
            onChange={(e) => {
              const raw = e.target.value.replace(/\D/g, "");
              // Ekranda ko'rinadigan qiymat saqlanadigani bilan bir xil
              // bo'lsin: «25» yozilsa darhol «23» bo'lib turadi, blur'ni
              // kutmaydi. Aks holda xodim 25 ni ko'rib turib 23 saqlanardi.
              const shown = raw === "" ? "" : String(clamp(parseInt(raw, 10), 23));
              setHourText(shown);
              if (shown !== "") commit(shown, minText);
            }}
            onBlur={() => {
              editing.current = null;
              commit(hourText, minText);
            }}
            onKeyDown={(e) => {
              if (e.key === "ArrowUp") {
                e.preventDefault();
                step("h", 1);
              } else if (e.key === "ArrowDown") {
                e.preventDefault();
                step("h", -1);
              } else if (e.key === "Enter") {
                commit(hourText, minText);
              }
            }}
            className={cell}
          />
          <span aria-hidden="true" className="px-0.5 text-sm text-muted-foreground">
            :
          </span>
          <input
            type="text"
            inputMode="numeric"
            maxLength={2}
            disabled={disabled}
            value={minText}
            aria-label={M.minuteAria}
            onFocus={(e) => {
              editing.current = "m";
              e.currentTarget.select();
            }}
            onClick={(e) => e.currentTarget.select()}
            onChange={(e) => {
              const raw = e.target.value.replace(/\D/g, "");
              const shown = raw === "" ? "" : String(clamp(parseInt(raw, 10), 59));
              setMinText(shown);
              if (shown !== "") commit(hourText, shown);
            }}
            onBlur={() => {
              editing.current = null;
              commit(hourText, minText);
            }}
            onKeyDown={(e) => {
              if (e.key === "ArrowUp") {
                e.preventDefault();
                step("m", 5);
              } else if (e.key === "ArrowDown") {
                e.preventDefault();
                step("m", -5);
              } else if (e.key === "Enter") {
                commit(hourText, minText);
              }
            }}
            className={cell}
          />
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {QUICK_TIMES.map((t) => (
          <button
            key={t}
            type="button"
            disabled={disabled}
            onClick={() => onChange(day, t)}
            className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium tabular-nums transition-colors disabled:opacity-50 ${
              t === time
                ? "border-primary bg-primary/10 text-primary"
                : "border-border text-muted-foreground hover:bg-muted"
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      <p className="text-[11px] text-muted-foreground">{M.timeHint}</p>
    </div>
  );
}
