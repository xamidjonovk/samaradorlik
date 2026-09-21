import Cookies from "js-cookie";
import type { User } from "@hokimiyat/shared/types";

const ACCESS_KEY = "access_token";
const REFRESH_KEY = "refresh_token";
const USER_KEY = "user_id";

// Impersonatsiya paytida adminning O'Z seansi shu yerda turadi. localStorage,
// cookie emas: hech qachon serverga yuborilmasligi kerak, va admin
// "Impersonatsiyani tugatish" tugmasini bosganda aynan shu juftlik tiklanadi.
const IMPERSONATION_STASH = "impersonation_admin_session";

interface StashedSession {
  access: string;
  refresh: string;
  user: User;
}

export function setTokens(accessToken: string, refreshToken: string, user: User) {
  Cookies.set(ACCESS_KEY, accessToken, { expires: 1 / 24, sameSite: "strict" });
  Cookies.set(REFRESH_KEY, refreshToken, { expires: 30, sameSite: "strict" });
  Cookies.set(USER_KEY, user.id, { expires: 30, sameSite: "strict" });
  if (typeof window !== "undefined") {
    localStorage.setItem("user", JSON.stringify(user));
  }
}

export function clearTokens() {
  Cookies.remove(ACCESS_KEY);
  Cookies.remove(REFRESH_KEY);
  Cookies.remove(USER_KEY);
  if (typeof window !== "undefined") {
    localStorage.removeItem("user");
  }
}

export function getStoredUser(): User | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem("user");
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

export function isAuthenticated(): boolean {
  return !!Cookies.get(ACCESS_KEY);
}

// ---------------------------------------------------------------------------
// First-login Telegram prompt (samaradorlik-qdt.2)
// ---------------------------------------------------------------------------

// Dastlab sessionStorage edi — «Keyinroq» faqat shu brauzer seansiga
// ta'sir qilardi, ya'ni Telegram hisobi YO'Q foydalanuvchi (masalan seed
// qilingan `admin`) har kirganda majburan /link-telegram ga tushardi va
// bu login sahifasiga qaytib qolgandek ko'rinardi.
//
// Endi localStorage: rad etish shu foydalanuvchi uchun eslab qolinadi.
// Kalit `user_id` bilan bog'langan — boshqa hisob bilan kirilganda
// taklif baribir bir marta ko'rsatiladi.
const TELEGRAM_PROMPT_DISMISSED = "telegram_prompt_dismissed";

function dismissKey(): string {
  const uid = Cookies.get(USER_KEY);
  return uid ? `${TELEGRAM_PROMPT_DISMISSED}:${uid}` : TELEGRAM_PROMPT_DISMISSED;
}

export function dismissTelegramPrompt() {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(dismissKey(), "1");
  } catch {
    // Private mode / storage o'chirilgan — eski xatti-harakat (seans ichida).
    sessionStorage.setItem(dismissKey(), "1");
  }
}

export function isTelegramPromptDismissed(): boolean {
  if (typeof window === "undefined") return false;
  try {
    if (localStorage.getItem(dismissKey())) return true;
  } catch {
    // ignore — pastdagi sessionStorage tekshiruvi qoladi
  }
  return !!sessionStorage.getItem(dismissKey());
}


// ---------------------------------------------------------------------------
// Impersonatsiya (admin foydalanuvchi panelidan boshqa hisobga kiradi)
// ---------------------------------------------------------------------------

/**
 * Adminning joriy seansini saqlab qo'yadi — impersonatsiya tokenlarini
 * yozishdan OLDIN chaqiriladi, aks holda o'z seansi ustiga yozilib ketadi.
 * Ichma-ich impersonatsiyaning oldini olish uchun mavjud stash qayta
 * yozilmaydi (backend ham buni 400 bilan rad etadi).
 */
export function stashAdminSession(user: User): boolean {
  if (typeof window === "undefined") return false;
  if (sessionStorage.getItem(IMPERSONATION_STASH)) return false;
  const access = Cookies.get(ACCESS_KEY);
  const refresh = Cookies.get(REFRESH_KEY);
  if (!access || !refresh) return false;
  sessionStorage.setItem(
    IMPERSONATION_STASH,
    JSON.stringify({ access, refresh, user } satisfies StashedSession),
  );
  return true;
}

/** Saqlangan admin seansi bormi — impersonatsiya rejimining klient tomondagi belgisi. */
export function hasStashedAdminSession(): boolean {
  if (typeof window === "undefined") return false;
  return !!sessionStorage.getItem(IMPERSONATION_STASH);
}

/** Saqlangan admin (faqat ko'rsatish uchun — banner matni). */
export function getStashedAdmin(): User | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = sessionStorage.getItem(IMPERSONATION_STASH);
    return raw ? (JSON.parse(raw) as StashedSession).user : null;
  } catch {
    return null;
  }
}

/**
 * Adminning seansini qaytarib qo'yadi va stashni tozalaydi.
 * `true` — tiklandi, `false` — saqlangan seans yo'q (yoki buzilgan).
 */
export function restoreAdminSession(): boolean {
  if (typeof window === "undefined") return false;
  const raw = sessionStorage.getItem(IMPERSONATION_STASH);
  if (!raw) return false;
  try {
    const { access, refresh, user } = JSON.parse(raw) as StashedSession;
    setTokens(access, refresh, user);
    sessionStorage.removeItem(IMPERSONATION_STASH);
    return true;
  } catch {
    sessionStorage.removeItem(IMPERSONATION_STASH);
    return false;
  }
}

/** Stashni tiklamasdan tashlab yuborish (masalan to'liq logout). */
export function clearAdminStash() {
  if (typeof window === "undefined") return;
  sessionStorage.removeItem(IMPERSONATION_STASH);
}
