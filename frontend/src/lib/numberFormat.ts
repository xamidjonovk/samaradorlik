/**
 * Yirik raqamlarni o'qishga oson ko'rinishga keltirish.
 *
 * NEGA: hisobot jadvallaridagi raqamlar 300120000000 kabi keladi. Uni ekranda
 * xuddi shunday ko'rsatish — rahbardan nollarni sanashni talab qilish demak.
 * Shuning uchun ikki eng katta birlik bilan yoziladi:
 *
 *   300 120 000 000  →  "300 mlrd 120 mln"
 *   1 500 000        →  "1 mln 500 ming"
 *   345 120          →  "345 120"
 *
 * Ikkinchi birlik nolga aylansa umuman yozilmaydi ("300 mlrd"), aks holda
 * qator "300 mlrd 0 mln" bo'lib, aniqlik emas, shovqin qo'shardi.
 */

const TRILLION = 1e12;
const BILLION = 1e9;
const MILLION = 1e6;
const THOUSAND = 1e3;

/** Butun sonni bo'sh joy bilan guruhlash: 345120 → "345 120". */
function group(n: number): string {
  return Math.round(n)
    .toString()
    .replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

/** Kichik sonlar uchun: kasr qismi bo'lsa 1-2 xona qoldiriladi. */
function small(n: number): string {
  if (Number.isInteger(n)) return group(n);
  const abs = Math.abs(n);
  const digits = abs < 10 ? 2 : 1;
  const [int, frac] = n.toFixed(digits).split(".");
  const trimmed = (frac ?? "").replace(/0+$/, "");
  const head = group(Math.abs(Number(int))) ;
  const sign = n < 0 ? "-" : "";
  return trimmed ? `${sign}${head},${trimmed}` : `${sign}${head}`;
}

/**
 * Asosiy formatlovchi. `maxUnits = 1` bo'lsa faqat eng katta birlik
 * qoladi ("300 mlrd") — tor joylarda ishlatiladi.
 */
export function formatUzNumber(value: number | null | undefined, maxUnits: 1 | 2 = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (!Number.isFinite(value)) return "—";

  const sign = value < 0 ? "-" : "";
  const abs = Math.abs(value);

  const steps: { limit: number; label: string; next: number; nextLabel: string }[] = [
    { limit: TRILLION, label: "trln", next: BILLION, nextLabel: "mlrd" },
    { limit: BILLION, label: "mlrd", next: MILLION, nextLabel: "mln" },
    { limit: MILLION, label: "mln", next: THOUSAND, nextLabel: "ming" },
  ];

  for (const step of steps) {
    if (abs < step.limit) continue;
    const head = Math.floor(abs / step.limit);
    const rest = abs - head * step.limit;
    const tail = Math.floor(rest / step.next);
    if (maxUnits === 1 || tail <= 0) {
      // Bitta birlik qolganda kasr foydali: 1,4 mlrd — 1 mlrd dan aniqroq.
      const withFraction = abs / step.limit;
      const shown = tail > 0 && maxUnits === 1 ? small(Number(withFraction.toFixed(1))) : group(head);
      return `${sign}${shown} ${step.label}`;
    }
    return `${sign}${group(head)} ${step.label} ${group(tail)} ${step.nextLabel}`;
  }

  return small(value);
}

/**
 * Raqam + o'lchov birligi. Birlik bo'sh bo'lsa faqat raqam qaytadi.
 * Foiz belgisi raqamga yopishtiriladi ("87%"), qolganlari bo'sh joy bilan.
 */
export function formatUzValue(
  value: number | null | undefined,
  unit?: string | null,
  maxUnits: 1 | 2 = 2,
): string {
  const num = formatUzNumber(value, maxUnits);
  const u = (unit ?? "").trim();
  if (!u || num === "—") return num;
  return u === "%" ? `${num}%` : `${num} ${u}`;
}
