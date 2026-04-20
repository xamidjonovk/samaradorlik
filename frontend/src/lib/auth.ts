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
