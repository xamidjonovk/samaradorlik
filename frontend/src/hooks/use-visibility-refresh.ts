/**
 * useVisibilityRefresh — proactively refresh the access token when the user
 * returns to a backgrounded tab.
 *
 * Browser background-tab throttling can delay setTimeout callbacks by minutes,
 * so the proactive timer alone is insufficient. This hook listens for the Page
 * Visibility API `visibilitychange` event and, on becoming visible, checks
 * whether the token is about to expire (< 2 min remaining) or already past its
 * expiry and triggers a refresh if so.
 *
 * The refresh funnels through the same single-flight gate in apiClient, so
 * concurrent reactive 401 retries and this proactive path never double-refresh.
 */

"use client";

import { useEffect } from "react";
import { useAuthStore } from "@/store/authStore";
import { refreshAccessToken } from "@/lib/apiClient";

const TWO_MINUTES_MS = 120_000;

export function useVisibilityRefresh() {
  const accessExpiresAt = useAuthStore((s) => s.accessExpiresAt);

  useEffect(() => {
    function handleVisibilityChange() {
      if (document.visibilityState !== "visible") return;

      // Not logged in — nothing to refresh.
      if (accessExpiresAt === null) return;

      const remaining = accessExpiresAt - Date.now();

      // Token expires within 2 minutes (or is already expired) — refresh now.
      if (remaining < TWO_MINUTES_MS) {
        refreshAccessToken().catch(() => {
          // apiClient handles redirect-to-login on failure; suppress here.
        });
      }
    }

    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, [accessExpiresAt]);
}
