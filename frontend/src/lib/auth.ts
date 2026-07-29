import Cookies from "js-cookie";
import type { User } from "@hokimiyat/shared/types";

const ACCESS_KEY = "access_token";
const REFRESH_KEY = "refresh_token";
const USER_KEY = "user_id";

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

// sessionStorage, not localStorage: dismissing the prompt should suppress it
// for this browser session only, so an unlinked user is asked again next
// sign-in instead of never being prompted again.
const TELEGRAM_PROMPT_DISMISSED = "telegram_prompt_dismissed";

export function dismissTelegramPrompt() {
  if (typeof window === "undefined") return;
  sessionStorage.setItem(TELEGRAM_PROMPT_DISMISSED, "1");
}

export function isTelegramPromptDismissed(): boolean {
  if (typeof window === "undefined") return false;
  return !!sessionStorage.getItem(TELEGRAM_PROMPT_DISMISSED);
}
