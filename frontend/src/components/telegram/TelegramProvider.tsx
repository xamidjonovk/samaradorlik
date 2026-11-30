"use client";

import { useEffect } from "react";
import { initMiniApp, isMiniApp, miniAppLogin } from "@/lib/telegram";
import { isAuthenticated, setTokens } from "@/lib/auth";
import { useAuthStore } from "@/store/authStore";

/**
 * Mounted once at the app root. Two jobs, both no-ops outside Telegram:
 *
 * 1. apply Telegram's chrome (expand, theme, viewport) as early as possible,
 *    so the app never flashes at the default half-height sheet;
 * 2. establish a session from the signed `initData` when the browser has no
 *    tokens — for example the first time a user opens the Mini App, or after
 *    the refresh cookie has expired.
 *
 * This is deliberately not the only place the exchange can happen. Auth-gated
 * routes redirect to `/login` the moment they see no refresh cookie, and that
 * redirect can win the race against this effect — so the login page runs the
 * same exchange on mount. Whichever fires first, the user lands signed in.
 */
export function TelegramProvider() {
  const setUser = useAuthStore((s) => s.setUser);

  useEffect(() => {
    initMiniApp();
    if (!isMiniApp() || isAuthenticated()) return;

    let cancelled = false;
    void miniAppLogin().then((result) => {
      if (cancelled || !result.ok) return;
      const { tokens } = result;
      setTokens(tokens.access_token, tokens.refresh_token, tokens.user);
      setUser(tokens.user);
      useAuthStore.getState().scheduleRefresh(tokens.expires_in);
    });

    return () => {
      cancelled = true;
    };
  }, [setUser]);

  return null;
}
