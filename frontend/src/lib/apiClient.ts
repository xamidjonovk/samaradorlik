/**
 * apiClient — central fetch wrapper with single-flight token refresh.
 *
 * Behavior:
 * - Attaches Authorization: Bearer <access_token> from cookie on every request.
 * - On 401: triggers a single-flight /v1/auth/refresh so N concurrent 401s
 *   produce exactly ONE refresh call. All queued callers retry with the new token.
 * - After a successful refresh: retries the original request once.
 * - If refresh fails (token revoked/expired): calls clearTokens(), redirects to
 *   /login?reason=expired, and throws so callers can bail cleanly.
 * - 403 and all non-401 errors are passed through without retry.
 * - refreshAccessToken() is exported so proactive timer / visibility hook can
 *   share the same single-flight gate (no second refresh path).
 */

import Cookies from "js-cookie";
import { clearTokens, setTokens } from "./auth";
import type { User } from "@hokimiyat/shared/types";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

interface TokenResponse {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  user: User;
}

// ---------------------------------------------------------------------------
// Single-flight refresh gate
// ---------------------------------------------------------------------------

let refreshPromise: Promise<string> | null = null;

async function doRefresh(): Promise<string> {
  const refreshToken = Cookies.get("refresh_token");
  if (!refreshToken) {
    throw new Error("No refresh token available");
  }

  const res = await fetch("/api/v1/auth/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });

  if (!res.ok) {
    throw new Error(`refresh failed: ${res.status}`);
  }

  const data = (await res.json()) as TokenResponse;
  setTokens(data.access_token, data.refresh_token, data.user);

  // Re-arm the proactive timer after a successful refresh.
  // Import is deferred (dynamic require-style) to avoid a circular dep at
  // module initialisation time: authStore → apiClient → authStore.
  if (typeof window !== "undefined" && data.expires_in) {
    // Use dynamic import to avoid circular dependency at init time.
    import("@/store/authStore").then(({ useAuthStore }) => {
      useAuthStore.getState().scheduleRefresh(data.expires_in);
    });
  }

  // Notify all subscribers (e.g. audio SW bridge) so they can push the
  // fresh token without going through a second refresh path.
  const newExpiresAt = Date.now() + data.expires_in * 1000;
  notifyTokenRefreshed(data.access_token, newExpiresAt);

  return data.access_token;
}

function ensureRefresh(): Promise<string> {
  if (!refreshPromise) {
    refreshPromise = doRefresh().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

/**
 * Public single-flight refresh entry point.
 * Used by the proactive timer and the visibility hook so both paths share
 * the same queue as the reactive 401 interceptor.
 */
export function refreshAccessToken(): Promise<string> {
  return ensureRefresh();
}

// ---------------------------------------------------------------------------
// Token-refresh subscriber (pub/sub for SW token bridge)
// ---------------------------------------------------------------------------

type TokenRefreshCallback = (token: string, expiresAt: number) => void;
const tokenRefreshListeners = new Set<TokenRefreshCallback>();

/**
 * Register a callback that fires after every successful token refresh.
 * Returns an unsubscribe function.
 *
 * Used by the audio SW bridge to push fresh tokens into the SW without
 * introducing a second refresh code path.
 */
export function onTokenRefreshed(callback: TokenRefreshCallback): () => void {
  tokenRefreshListeners.add(callback);
  return () => tokenRefreshListeners.delete(callback);
}

/** Fire all registered listeners. Called by doRefresh() on success. */
function notifyTokenRefreshed(token: string, expiresAt: number): void {
  tokenRefreshListeners.forEach((cb) => cb(token, expiresAt));
}

// ---------------------------------------------------------------------------
// Core fetch wrapper
// ---------------------------------------------------------------------------

export async function apiFetch(
  input: RequestInfo | URL,
  init: RequestInit = {}
): Promise<Response> {
  const accessToken = Cookies.get("access_token");

  // Build headers with Authorization attached.
  const headers = new Headers(init.headers);
  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }

  const res = await fetch(input, { ...init, headers });

  if (res.status !== 401) {
    return res;
  }

  // 401 — attempt single-flight refresh.
  let newToken: string;
  try {
    newToken = await ensureRefresh();
  } catch {
    // Refresh itself failed — session is dead.
    clearTokens();
    if (typeof window !== "undefined") {
      window.location.href = "/login?reason=expired";
    }
    throw new Error("Session expired. Redirecting to login.");
  }

  // Retry original request with the fresh token.
  const retryHeaders = new Headers(init.headers);
  retryHeaders.set("Authorization", `Bearer ${newToken}`);
  return fetch(input, { ...init, headers: retryHeaders });
}
