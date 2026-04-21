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
  unlockFailCount: number;
  hydrate: () => void;
  setUser: (user: User) => Promise<void>;
  setBiometric: (enabled: boolean) => Promise<void>;
  lock: () => void;
  unlock: () => void;
  incUnlockFail: () => number;
  resetUnlockFail: () => void;
  logout: () => Promise<void>;
}

export const useAuthStore = create<AuthStore>((set, get) => ({
  user: null,
  biometricEnabled: false,
  hydrated: false,
  locked: false,
  unlockFailCount: 0,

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

  unlock: () => set({ locked: false, unlockFailCount: 0 }),

  incUnlockFail: () => {
    const next = get().unlockFailCount + 1;
    set({ unlockFailCount: next });
    return next;
  },

  resetUnlockFail: () => set({ unlockFailCount: 0 }),

  logout: async () => {
    await unregisterPush();
    await clearTokens();
    await clearPersistedQueryCache();
    set({ user: null, locked: false, unlockFailCount: 0 });
  },
}));
