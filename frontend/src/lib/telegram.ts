/**
 * telegram — Mini App runtime bridge.
 *
 * The same Next.js build serves both the normal browser site and the Telegram
 * Mini App; nothing is forked. This module is the whole difference: it detects
 * the embedded runtime, hands `initData` to the backend for a session, and
 * applies Telegram's chrome (theme colours, viewport, back button).
 *
 * `initData` is passed to the API verbatim. It is a signed query string, and
 * the signature covers those exact bytes — parsing and re-serialising it here
 * would invalidate a legitimate payload, so nothing in this file inspects it
 * beyond `unsafe` fields used for display.
 */

export interface TelegramWebApp {
  initData: string;
  initDataUnsafe?: { user?: { id: number; first_name?: string; last_name?: string } };
  colorScheme?: "light" | "dark";
  themeParams?: Record<string, string>;
  isExpanded?: boolean;
  platform?: string;
  version?: string;
  ready: () => void;
  expand: () => void;
  close: () => void;
  disableVerticalSwipes?: () => void;
  setHeaderColor?: (color: string) => void;
  setBackgroundColor?: (color: string) => void;
  HapticFeedback?: {
    impactOccurred: (style: "light" | "medium" | "heavy") => void;
    notificationOccurred: (type: "error" | "success" | "warning") => void;
  };
  BackButton?: {
    show: () => void;
    hide: () => void;
    onClick: (cb: () => void) => void;
    offClick: (cb: () => void) => void;
  };
}

declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp };
  }
}

export function getWebApp(): TelegramWebApp | null {
  if (typeof window === "undefined") return null;
  return window.Telegram?.WebApp ?? null;
}

/**
 * True only inside Telegram. `Telegram.WebApp` also exists when the SDK script
 * loads in a plain browser tab, but `initData` is empty there — so the presence
 * of signed init data, not of the object, is what identifies the Mini App.
 */
export function isMiniApp(): boolean {
  const wa = getWebApp();
  return !!wa && typeof wa.initData === "string" && wa.initData.length > 0;
}

/**
 * Apply Telegram's chrome. Every call is guarded: `setHeaderColor` and
 * `disableVerticalSwipes` arrived in later Bot API versions and are simply
 * absent in older Telegram clients, where calling them would throw and abort
 * the rest of the setup.
 */
export function initMiniApp(): void {
  const wa = getWebApp();
  if (!wa) return;

  try {
    wa.ready();
    wa.expand();
    // Without this, a downward swipe inside a scrollable list closes the app.
    wa.disableVerticalSwipes?.();

    const bg = wa.themeParams?.bg_color;
    if (bg) {
      wa.setHeaderColor?.(bg);
      wa.setBackgroundColor?.(bg);
    }
    // Telegram reports the user's own light/dark preference; mirror it onto the
    // document so the existing Tailwind `dark:` styles follow suit.
    if (wa.colorScheme === "dark") {
      document.documentElement.classList.add("dark");
    }
    document.documentElement.dataset.telegram = "1";
  } catch {
    // A missing/renamed SDK method must never take the page down — the app is
    // fully usable without the chrome tweaks.
  }
}

export function haptic(type: "success" | "error" | "warning" = "success"): void {
  try {
    getWebApp()?.HapticFeedback?.notificationOccurred(type);
  } catch {
    /* older clients have no haptics */
  }
}

/**
 * Exchange signed `initData` for a normal session.
 *
 * Resolves to the token payload on success and `null` on any rejection — a
 * failure here is not fatal: the caller falls through to the ordinary login
 * screen, which still works inside Telegram's in-app browser.
 */
export async function miniAppLogin(): Promise<{
  access_token: string;
  refresh_token: string;
  expires_in: number;
  user: import("@hokimiyat/shared/types").User;
} | null> {
  const wa = getWebApp();
  if (!wa?.initData) return null;

  try {
    const res = await fetch("/api/v1/telegram/miniapp/auth", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ init_data: wa.initData }),
    });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}
