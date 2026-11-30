/**
 * Majlislar — vaqt mintaqasi yordamchilari.
 *
 * QOIDA: server UTC saqlaydi va UTC qaytaradi. Foydalanuvchi Asia/Tashkent da
 * ko'radi va kiritadi. «Bugun» ham Toshkent kuni — UTC bo'yicha hisoblansa,
 * har kuni ertalab soat 05:00 da kalendar va sidebar belgisi bir kunga
 * sakrab ketardi.
 *
 * Brauzer soatiga ISHONILMAYDI: hokimlik kompyuterlari ba'zan noto'g'ri
 * mintaqada turadi. Shuning uchun `Intl` orqali aniq `Asia/Tashkent` so'raladi,
 * `Date` ning mahalliy metodlari ishlatilmaydi.
 */

export const TASHKENT_TZ = "Asia/Tashkent";

const YMD_FMT = new Intl.DateTimeFormat("en-CA", {
  timeZone: TASHKENT_TZ,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

const HM_FMT = new Intl.DateTimeFormat("en-GB", {
  timeZone: TASHKENT_TZ,
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

/** ISO (UTC) → `YYYY-MM-DD`, Toshkent kuni. */
export function toTashkentDay(iso: string | Date): string {
  const d = typeof iso === "string" ? new Date(iso) : iso;
  return YMD_FMT.format(d); // en-CA ⇒ YYYY-MM-DD
}

/** ISO (UTC) → `HH:mm`, Toshkent vaqti. */
export function toTashkentTime(iso: string | Date): string {
  const d = typeof iso === "string" ? new Date(iso) : iso;
  return HM_FMT.format(d);
}

/** Bugungi kun Toshkentda, `YYYY-MM-DD`. */
export function tashkentToday(): string {
  return YMD_FMT.format(new Date());
}

/** Hozirgi vaqt Toshkentda, `HH:mm`. */
export function tashkentNowTime(): string {
  return HM_FMT.format(new Date());
}

/**
 * `YYYY-MM-DD` + `HH:mm` → o'sha Toshkent devor vaqtiga mos UTC `Date`.
 *
 * Toshkent butun yil UTC+5, yozgi vaqt yo'q, shuning uchun siljish doimiy.
 * Buni qo'lda hisoblash brauzer mintaqasidan mustaqil bo'ladi.
 */
const TASHKENT_OFFSET_MIN = 5 * 60;

export function tashkentWallToUtc(day: string, time: string): Date {
  const [y, m, d] = day.split("-").map(Number);
  const [hh, mm] = time.split(":").map(Number);
  return new Date(
    Date.UTC(y, (m ?? 1) - 1, d ?? 1, hh ?? 0, mm ?? 0) -
      TASHKENT_OFFSET_MIN * 60_000,
  );
}

/** Tanlangan sana+vaqt o'tmishdami? */
export function isPastInTashkent(day: string, time: string): boolean {
  return tashkentWallToUtc(day, time).getTime() <= Date.now();
}

const UZ_MONTHS_GEN = [
  "yanvar", "fevral", "mart", "aprel", "may", "iyun",
  "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr",
];

/** `2026-08-03` → `3-avgust 2026`. */
export function formatUzDay(day: string): string {
  const [y, m, d] = day.split("-").map(Number);
  if (!y || !m || !d) return day;
  return `${d}-${UZ_MONTHS_GEN[m - 1]} ${y}`;
}

/** ISO (UTC) → `3-avgust 2026, 15:30` (Toshkent). */
export function formatUzDateTime(iso: string): string {
  return `${formatUzDay(toTashkentDay(iso))}, ${toTashkentTime(iso)}`;
}

/** Bayt → `1,4 MB` / `312 KB`. */
export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1).replace(".", ",")} MB`;
}

/**
 * Yangi majlis uchun boshlang'ich sana va vaqt.
 *
 * Hozirgi vaqtdan KEYINGI butun soat: 17:30 bo'lsa 18:00, 09:05 bo'lsa 10:00.
 * Qat'iy «10:00» yaramasdi — ertalab u o'tmishda bo'lib qolardi va xodim
 * darhol xato ko'rardi; kechqurun esa ma'nosiz uzoq edi.
 *
 * Yarim tundan oshib ketsa (23:40 → 00:00) kun ham ertangiga suriladi, aks
 * holda forma o'tgan vaqtni ko'rsatib turardi.
 */
export function defaultStart(): { day: string; time: string } {
  const nowDay = tashkentToday();
  const [h] = tashkentNowTime().split(":").map(Number);
  // Har doim keyingi butun soat. Soat rosa 17:00 bo'lsa ham 18:00 beriladi:
  // «hoziroq boshlanadigan» majlis deyarli hech qachon kerak bo'lmaydi va
  // o'sha daqiqa o'tib ketsa forma o'tmishni ko'rsatib qolardi.
  const nextHour = (h ?? 0) + 1;

  if (nextHour >= 24) {
    const [y, mo, d] = nowDay.split("-").map(Number);
    // UTC da hisoblash kun oshishini mintaqadan mustaqil qiladi.
    const tomorrow = new Date(Date.UTC(y, (mo ?? 1) - 1, (d ?? 1) + 1));
    const iso = tomorrow.toISOString().slice(0, 10);
    return { day: iso, time: "00:00" };
  }
  return { day: nowDay, time: `${String(nextHour).padStart(2, "0")}:00` };
}
