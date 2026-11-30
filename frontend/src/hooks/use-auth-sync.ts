/**
 * useAuthSync — bridge the shared axios client's refresh/logout lifecycle into
 * the frontend authStore.
 *
 * The axios interceptor (shared package) performs reactive 401 refreshes but
 * cannot import the frontend authStore. It instead broadcasts window events:
 *
 *   - "auth:refreshed" (detail.expiresIn) — fired after every successful
 *     reactive refresh. We re-arm the proactive refresh timer so the session
 *     keeps renewing itself instead of dying on the next 401 (which forced the
 *     user to log out manually).
 *   - "auth:logout" — fired when tokens are cleared. We drop the in-memory user
 *     so the UI reflects the dead session immediately.
 */

"use client";

import { useEffect } from "react";
import { useAuthStore } from "@/store/authStore";

export function useAuthSync() {
  useEffect(() => {
    function onRefreshed(e: Event) {
      const expiresIn = (e as CustomEvent<{ expiresIn?: number }>).detail
        ?.expiresIn;
      if (typeof expiresIn === "number" && expiresIn > 0) {
        useAuthStore.getState().scheduleRefresh(expiresIn);
      }
    }

    function onLogout() {
      // Tokens already cleared by the adapter; just sync store state. The
      // adapter handles the redirect to /login.
      useAuthStore.setState({ user: null, accessExpiresAt: null });
    }

    window.addEventListener("auth:refreshed", onRefreshed);
    window.addEventListener("auth:logout", onLogout);
    return () => {
      window.removeEventListener("auth:refreshed", onRefreshed);
      window.removeEventListener("auth:logout", onLogout);
    };
  }, []);
}
