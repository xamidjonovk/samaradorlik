import { create } from "zustand";

interface BootstrapStore {
  token: string | null;
  setToken: (token: string | null) => void;
}

export const useBootstrapStore = create<BootstrapStore>((set) => ({
  token: null,
  setToken: (token) => set({ token }),
}));
