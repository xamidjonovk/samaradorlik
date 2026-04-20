import { create } from "zustand";
import type { User } from "@hokimiyat/shared/types";
import { getStoredUser, clearTokens } from "@/lib/auth";

interface AuthStore {
  user: User | null;
  setUser: (user: User) => void;
  logout: () => void;
  hydrate: () => void;
}

export const useAuthStore = create<AuthStore>((set) => ({
  user: null,

  setUser: (user) => set({ user }),

  logout: () => {
    clearTokens();
    set({ user: null });
    window.location.href = "/login";
  },

  hydrate: () => {
    const user = getStoredUser();
    if (user) set({ user });
  },
}));
