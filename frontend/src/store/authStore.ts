import { create } from "zustand";
import type { User } from "@hokimiyat/shared/types";
import { getStoredUser, clearTokens, clearAdminStash } from "@/lib/auth";

// ---------------------------------------------------------------------------
// Module-scoped timer — kept outside Zustand state so it never triggers
// unnecessary re-renders when the timer handle changes.
// ---------------------------------------------------------------------------
let refreshTimer: ReturnType<typeof setTimeout> | null = null;

function clearRefreshTimer() {
  if (refreshTimer !== null) {
    clearTimeout(refreshTimer);
    refreshTimer = null;
  }
}

// ---------------------------------------------------------------------------
// Store types
// ---------------------------------------------------------------------------

interface AuthStore {
  user: User | null;
  /** Epoch ms at which the current access token expires. Null when not logged in. */
  accessExpiresAt: number | null;

  setUser: (user: User) => void;
  logout: () => void;
  hydrate: () => void;
  /**
   * Arm (or re-arm) the proactive refresh timer.
   * Call this after any successful login / token exchange / reactive refresh.
   * @param expiresInSec Seconds until the access token expires (from `expires_in` field).
   */
  scheduleRefresh: (expiresInSec: number) => void;
}

// ---------------------------------------------------------------------------
// Store implementation
// ---------------------------------------------------------------------------

export const useAuthStore = create<AuthStore>((set) => ({
  user: null,
  accessExpiresAt: null,

  setUser: (user) => set({ user }),

  logout: () => {
    clearRefreshTimer();
    clearTokens();
    // To'liq chiqish impersonatsiyani ham tugatadi: saqlangan admin seansi
    // qolib ketsa, keyingi kirishda ilova o'zini impersonatsiyadaman deb
    // hisoblardi.
    clearAdminStash();
    set({ user: null, accessExpiresAt: null });
    window.location.href = "/login";
  },

  hydrate: () => {
    const user = getStoredUser();
    if (user) set({ user });
    // NOTE: we do NOT schedule a refresh here — we don't know the remaining
    // lifetime from the cookie alone. The timer is armed on the first
    // successful API login or reactive refresh.
  },

  scheduleRefresh: (expiresInSec: number) => {
    // Clear any previously armed timer first.
    clearRefreshTimer();

    const expiresAt = Date.now() + expiresInSec * 1000;
    set({ accessExpiresAt: expiresAt });

    // Fire 60 s before expiry, with a 5 s floor to prevent tight loops when
    // a stale/short-TTL token is returned.
    const delayMs = Math.max((expiresInSec - 60) * 1000, 5_000);

    refreshTimer = setTimeout(() => {
      // Lazy import to avoid circular dependency at module init time.
      import("@/lib/apiClient").then(({ refreshAccessToken }) => {
        refreshAccessToken().catch(() => {
          // Refresh failure is handled inside apiClient (redirect to /login).
          // Nothing more to do here.
        });
      });
    }, delayMs);
  },
}));
