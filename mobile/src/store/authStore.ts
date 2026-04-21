import { create } from "zustand";
import type { User } from "@hokimiyat/shared/types";
import {
  clearTokens,
  getBiometricPrefSync,
  getUserSync,
  setBiometricPref,
  setUser as persistUser,
} from "../lib/storage";
import { unregisterPush } from "../lib/push";
import { clearPersistedQueryCache } from "../lib/queryClient";

interface AuthStore {
  user: User | null;
  biometricEnabled: boolean;
  hydrated: boolean;
  locked: boolean;
  hydrate: () => void;
  setUser: (user: User) => Promise<void>;
  setBiometric: (enabled: boolean) => Promise<void>;
  lock: () => void;
  unlock: () => void;
  logout: () => Promise<void>;
}

export const useAuthStore = create<AuthStore>((set, get) => ({
  user: null,
  biometricEnabled: false,
  hydrated: false,
  locked: false,

  hydrate: () => {
    set({
      user: getUserSync(),
      biometricEnabled: getBiometricPrefSync(),
      hydrated: true,
    });
  },

  setUser: async (user) => {
    await persistUser(user);
    set({ user });
  },

  setBiometric: async (enabled) => {
    await setBiometricPref(enabled);
    set({ biometricEnabled: enabled });
  },

  lock: () => {
    if (get().biometricEnabled && get().user) set({ locked: true });
  },

  unlock: () => set({ locked: false }),

  logout: async () => {
    await unregisterPush();
    await clearTokens();
    await clearPersistedQueryCache();
    set({ user: null, locked: false });
  },
}));
