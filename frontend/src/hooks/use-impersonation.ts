"use client";

import { useCallback, useState } from "react";
import Cookies from "js-cookie";
import { authApi } from "@hokimiyat/shared/api";
import type { User } from "@hokimiyat/shared/types";
import {
  clearAdminStash,
  getStashedAdmin,
  hasStashedAdminSession,
  restoreAdminSession,
  setTokens,
  stashAdminSession,
} from "@/lib/auth";

interface TokenResponse {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  user: User;
}

/**
 * Impersonatsiya oqimining yagona klient tomondagi nuqtasi.
 *
 * Boshlash: adminning seansi sessionStorage'ga saqlanadi → backend yangi
 * (imp bilan belgilangan) juftlikni qaytaradi → cookie'lar almashtiriladi →
 * to'liq reload. Reload ataylab: butun ilova bo'ylab react-query keshi,
 * zustand store va ochiq WebSocket'lar eski foydalanuvchiga tegishli, ularni
 * tanlab tozalashdan ko'ra sahifani qaytadan ko'tarish ishonchliroq.
 *
 * Tugatish: backend impersonatsiya refresh tokenini bekor qiladi va audit
 * yozuvini yozadi → adminning saqlangan seansi tiklanadi → reload.
 */
export function useImpersonation() {
  const [starting, setStarting] = useState(false);
  const [stopping, setStopping] = useState(false);

  const start = useCallback(async (targetUserId: string, admin: User) => {
    setStarting(true);
    try {
      // Saqlash AVVAL: so'rov muvaffaqiyatli bo'lsa cookie'lar darhol
      // almashadi, o'shanda adminning tokenlari allaqachon saqlangan bo'lishi
      // kerak.
      stashAdminSession(admin);
      const res = await authApi.impersonate(targetUserId);
      const data = res.data as TokenResponse;
      setTokens(data.access_token, data.refresh_token, data.user);
      window.location.href = "/dashboard";
    } catch (err) {
      // Muvaffaqiyatsiz bo'lsa stash qolib ketmasligi kerak — aks holda
      // ilova o'zini impersonatsiyadaman deb hisoblab qoladi.
      clearAdminStash();
      setStarting(false);
      throw err;
    }
  }, []);

  const stop = useCallback(async () => {
    setStopping(true);
    const refresh = Cookies.get("refresh_token");
    try {
      if (refresh) {
        await authApi.stopImpersonation(refresh);
      }
    } catch {
      // Server tomondagi bekor qilish yiqilsa ham adminni target hisobida
      // qamab qo'ymaymiz: seansni baribir tiklaymiz. Impersonatsiya tokeni
      // o'z muddati bilan tugaydi.
    }
    const restored = restoreAdminSession();
    window.location.href = restored ? "/admin/users" : "/login";
  }, []);

  return {
    /** Klient tomondagi belgi — saqlangan admin seansi bor. */
    isImpersonating: hasStashedAdminSession(),
    /** Banner matni uchun: impersonatsiyani boshlagan admin. */
    admin: getStashedAdmin(),
    start,
    stop,
    starting,
    stopping,
  };
}
