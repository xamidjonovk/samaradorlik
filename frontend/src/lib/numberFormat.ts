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

/** 0..6 oralig'idagi kasr xonalari; bo'sh bo'lsa eski avtomatik format. */
function precision(value?: number | null): number | undefined {
  if (value === null || value === undefined || !Number.isFinite(value)) return undefined;
  return Math.max(0, Math.min(6, Math.trunc(value)));
}

/** Kichik sonlar: foydalanuvchi tanlasa aniq, aks holda 1-2 kasr xonasi. */
function small(n: number, decimalPlaces?: number | null): string {
  const exact = precision(decimalPlaces);
  if (Number.isInteger(n) && exact === undefined) return group(n);
  const abs = Math.abs(n);
  const digits = exact ?? (abs < 10 ? 2 : 1);
  const [int, frac] = n.toFixed(digits).split(".");
  // Aniq qiymat tanlanganda nollar ham xona hisoblanadi: 12.5 → 12,50.
  const shownFraction =
    exact === undefined ? (frac ?? "").replace(/0+$/, "") : frac ?? "";
  const head = group(Math.abs(Number(int)));
  const sign = n < 0 ? "-" : "";
  return shownFraction ? `${sign}${head},${shownFraction}` : `${sign}${head}`;
}

/**
 * Asosiy formatlovchi. `maxUnits = 1` bo'lsa faqat eng katta birlik
 * qoladi ("300 mlrd") — tor joylarda ishlatiladi.
 */
//: Birliklar kattadan kichikka. Oxirgisi — birlik («ming» dan keyin qoldiq
//: shunchaki son bo'lib qo'shilmaydi, u tashlanadi: 254 mlrd 789 mln 200 ming
//: dan keyingi 15 so'm rahbarga kerak emas).
const UNITS: { limit: number; label: string }[] = [
  { limit: TRILLION, label: "trln" },
  { limit: BILLION, label: "mlrd" },
  { limit: MILLION, label: "mln" },
  { limit: THOUSAND, label: "ming" },
];

export function formatUzNumber(
  value: number | null | undefined,
  maxUnits: 1 | 2 | 3 = 2,
  decimalPlaces?: number | null,
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (!Number.isFinite(value)) return "—";

  const sign = value < 0 ? "-" : "";
  let abs = Math.abs(value);

  const start = UNITS.findIndex((u) => abs >= u.limit);
  const exact = precision(decimalPlaces);
  if (start === -1) return small(value, exact);

  // `maxUnits === 1` da kasr ko'rsatiladi («1,4 mlrd»), ko'p birlikda esa
  // butun bo'laklar sanaladi («1 mlrd 400 mln»).
  if (maxUnits === 1) {
    const step = UNITS[start];
    const scaled = abs / step.limit;
    // Butun bo'lsa kasr yozilmaydi: «254 mlrd», «254,8 mlrd» emas.
    const rounded = Number(scaled.toFixed(1));
    const shown =
      exact === undefined
        ? Number.isInteger(rounded)
          ? group(rounded)
          : small(rounded)
        : small(scaled, exact);
    return `${sign}${shown} ${step.label}`;
  }

  const parts: string[] = [];
  for (let i = start; i < UNITS.length && parts.length < maxUnits; i += 1) {
    const { limit, label } = UNITS[i];
    const head = Math.floor(abs / limit);
    // Nol bo'lak yozilmaydi («300 mlrd 0 mln» — shovqin), lekin oraliqdagi
    // nolni o'tkazib yuborib keyingisini olish mumkin: «1 trln 5 mln».
    if (head > 0) {
      // Oxirgi ko'rsatiladigan birlik qoldiqni ham kasr sifatida oladi:
      // 1 234 567 va 2 xona → «1 mln 234,57 ming».
      if (
        exact !== undefined &&
        (parts.length === maxUnits - 1 || i === UNITS.length - 1)
      ) {
        parts.push(`${small(abs / limit, exact)} ${label}`);
        abs = 0;
        break;
      }
      parts.push(`${group(head)} ${label}`);
      abs -= head * limit;
    }
  }

  return `${sign}${parts.join(" ")}`;
}

/**
 * O'lchov birligidagi MIQYOS so'zi va uning ko'paytmasi.
 *
 * NEGA: Excel jadvalining sarlavhasi o'lchov birligini aytadi, katakda esa
 * shu birlikdagi son turadi. «(mln so'm)» sarlavhasi ostidagi 254789.2 —
 * 254 789 200 000 so'm, ya'ni «254 mlrd 789 mln 200 ming so'm». Miqyosni
 * hisobga olmasak ekranda «254 ming 789» chiqadi va rahbar mlrd o'rniga
 * ming ko'radi.
 *
 * Lotin ham, kirill ham: hokimlik jadvallarining ko'pi kirill yozuvda.
 */
//: `\b` kirill harflari bilan ishlamaydi (JS uni so'z chegarasi deb bilmaydi),
//: shuning uchun chegara qo'lda: boshi/oxiri yoki harf bo'lmagan belgi.
const EDGE = "(?:^|[^\\p{L}])";
const EDGE_END = "(?:$|[^\\p{L}])";
const scaleRe = (words: string) =>
  new RegExp(`${EDGE}(?:${words})${EDGE_END}`, "iu");

const SCALE_WORDS: { re: RegExp; factor: number; label: string }[] = [
  { re: scaleRe("trln|trillion|трлн|триллион"), factor: TRILLION, label: "trln" },
  { re: scaleRe("mlrd|milliard|млрд|миллиард"), factor: BILLION, label: "mlrd" },
  { re: scaleRe("mln|million|млн|миллион"), factor: MILLION, label: "mln" },
  { re: scaleRe("ming|минг"), factor: THOUSAND, label: "ming" },
];

/**
 * Birlikdan miqyosni ajratadi: "mlrd so'm" → {factor: 1e9, rest: "so'm"}.
 * Miqyos so'zi bo'lmasa factor = 1 va birlik o'zgarmaydi.
 */
export function parseUnitScale(unit?: string | null): { factor: number; rest: string } {
  const u = (unit ?? "").trim();
  // Eski spec va AI javoblarida birlik yo'qligi `(bo'sh)` deb saqlangan
  // bo'lishi mumkin. Bu texnik belgi ekranga chiqmasligi kerak.
  if (!u || /^(?:\(\s*)?(?:bo['‘]sh|bosh|none|null|-)(?:\s*\))?$/iu.test(u)) {
    return { factor: 1, rest: "" };
  }
  for (const scale of SCALE_WORDS) {
    const match = scale.re.exec(u);
    if (match) {
      // Miqyos so'zi olib tashlanadi: qolgan qismi haqiqiy birlik ("so'm").
      // Aks holda "254 mlrd ... mlrd so'm" bo'lib ikki marta yozilardi.
      // Chegara belgilari (qavs, probel) saqlanadi — ular `match` ichida.
      const head = u.slice(0, match.index + (/^[^\p{L}]/u.test(match[0]) ? 1 : 0));
      const tail =
        (/[^\p{L}]$/u.test(match[0]) ? match[0].slice(-1) : "") +
        u.slice(match.index + match[0].length);
      const rest = (head + tail)
        .replace(/\s+/g, " ")
        // Miqyos so'zi qavs ichida yolg'iz qolsa qavs ham keraksiz:
        // "(mlrd so'm)" → "(so'm)" emas, "so'm".
        .replace(/\(\s*/g, "(")
        .replace(/\s*\)/g, ")")
        .replace(/^\((.*)\)$/, "$1")
        .replace(/\(\s*\)/g, "")
        .trim();
      return { factor: scale.factor, rest };
    }
  }
  return { factor: 1, rest: u };
}

/**
 * Raqam + o'lchov birligi. Birlik bo'sh bo'lsa faqat raqam qaytadi.
 * Foiz belgisi raqamga yopishtiriladi ("87%"), qolganlari bo'sh joy bilan.
 *
 * Birlikda miqyos bo'lsa ("mlrd so'm") qiymat avval unga ko'paytiriladi:
 * 254789.2 + "mlrd so'm" → "254 mlrd 789 mln so'm".
 */
export function formatUzValue(
  value: number | null | undefined,
  unit?: string | null,
  maxUnits: 1 | 2 | 3 = 2,
  decimalPlaces?: number | null,
  valueFormat: "auto" | "raw" = "auto",
  percentMode: "fraction" | "points" = "points",
): string {
  if (valueFormat === "raw") {
    return value === null || value === undefined || !Number.isFinite(value)
      ? "—"
      : String(value);
  }
  const { factor, rest } = parseUnitScale(unit);
  const scaled =
    value === null || value === undefined || !Number.isFinite(value)
      ? value
      : value * factor * (rest === "%" && percentMode === "fraction" ? 100 : 1);
  const num = formatUzNumber(scaled, maxUnits, decimalPlaces);
  const u = rest;
  if (!u || num === "—") return num;
  return u === "%" ? `${num}%` : `${num} ${u}`;
}
