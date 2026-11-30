"use client";

/**
 * `Majlislar` sidebar belgisining sanog'i.
 *
 * NIMA SANALADI: BUGUN (Asia/Tashkent) belgilangan va HALI TUGAMAGAN
 * majlislar — foydalanuvchi ishtirok etadigan yoki o'zi yaratgan.
 *
 * Nega «tugamagan», «bugungi hammasi» emas: soat 16:00 da ertalabki uchta
 * majlis allaqachon o'tib ketgan bo'ladi. Ular ham sanalsa, belgi kun oxirigacha
 * o'zgarmay turadi va hech narsani anglatmay qoladi. Tugamaganlarni sanaganda
 * son kun davomida kamayib boradi — ya'ni «bugun yana shuncha ishing bor».
 *
 * Nega global emas: `majlis:view_all` bor rahbar ham o'zining kunini ko'radi.
 * Shaxsiy belgi yonida butun viloyatning soni turishi — noto'g'ri o'lchov.
 *
 * YANGILANISH ikki qatlamli, `tasksBadge.ts` dagi aynan sabab bilan:
 * WebSocket tez yo'l (4 ta uvicorn workerda registr xotirada, ya'ni
 * ishonchsiz), 60 soniyalik so'rov va oynaga qaytilganda yangilash esa
 * kafolat. Agressiv polling yo'q.
 *
 * Ko'rinish uchun `PendingBadge` qayta ishlatiladi — `Ko'rib chiqish` va
 * `Topshiriqlar` belgilarining AYNAN o'zi. Uchinchi o'xshash komponent
 * yozilmadi.
 */

import { useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { getTodayCount } from "./majlisApi";
import { wsClient } from "./ws";

export const MAJLIS_TODAY_COUNT_KEY = ["majlis", "today-count"] as const;

export function useMajlisTodayCount(): number {
  const qc = useQueryClient();

  const { data } = useQuery({
    queryKey: MAJLIS_TODAY_COUNT_KEY,
    queryFn: getTodayCount,
    staleTime: 30_000,
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
  });

  useEffect(() => {
    const refresh = () => {
      void qc.invalidateQueries({ queryKey: MAJLIS_TODAY_COUNT_KEY });
    };
    const offs = [
      wsClient.on("majlis.created", refresh),
      wsClient.on("majlis.updated", refresh),
      wsClient.on("majlis.cancelled", refresh),
    ];
    return () => offs.forEach((off) => off());
  }, [qc]);

  return data ?? 0;
}
