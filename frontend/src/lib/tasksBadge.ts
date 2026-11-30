"use client";

/**
 * `Topshiriqlar` sidebar belgisining sanog'i.
 *
 * NIMA SANALADI: faol `delayed` bayrog'i bor VA bajarilmagan topshiriqlar —
 * ya'ni sahifadagi `Kechikkan → Bajarilmagan` filtrining aynan o'zi.
 *
 * Nega bayroq, `deadline < hozir` emas: sahifadagi `Kechikkan: N` va
 * `Bajarilmagan (N)` sanoqlari `active_flags` ichidagi `delayed` bayrog'iga
 * qaraydi (Celery qo'yadi, hech qachon tozalamaydi). Muddat bo'yicha
 * hisoblansa, belgi yonidagi sahifadan BOSHQA son ko'rsatardi.
 *
 * Nega sahifaning o'z so'rovi qayta ishlatilmadi: u sahifalangan
 * (`page_size: 50`) va mijoz filtrlaridan keyin hisoblanadi. Sidebar belgisi
 * esa global va filtrlarga bog'liq bo'lmasligi kerak — 51-topshiriqdan
 * keyingi kechikkanlar sanalmay qolardi. Shu sababli server tomonda
 * `GET /v1/tasks/overdue-count`, u `list_tasks` bilan AYNAN bir xil
 * `_mine_filter` doirasini ishlatadi.
 *
 * Ko'rinish uchun `PendingBadge` qayta ishlatiladi — `Ko'rib chiqish`
 * belgisining aynan o'zi, ikkinchi o'xshash komponent emas.
 */

import { useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "./apiClient";
import { wsClient } from "./ws";

export const OVERDUE_COUNT_KEY = ["tasks", "overdue-count"] as const;

async function fetchOverdueCount(): Promise<number> {
  const res = await apiFetch("/api/v1/tasks/overdue-count");
  if (!res.ok) return 0;
  const body = (await res.json()) as { count?: number };
  return body?.count ?? 0;
}

export function useOverdueCount(): number {
  const qc = useQueryClient();

  const { data } = useQuery({
    queryKey: OVERDUE_COUNT_KEY,
    queryFn: fetchOverdueCount,
    staleTime: 30_000,
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
  });

  // Mavjud WebSocket kanali qayta ishlatiladi — yangi polling sikli yo'q.
  // (WS 4 ta uvicorn workerda ishonchsiz, sabab `PendingBadge` da yozilgan,
  // shuning uchun yuqoridagi zaxira so'rov ham qoladi.)
  useEffect(() => {
    const refresh = () => {
      void qc.invalidateQueries({ queryKey: OVERDUE_COUNT_KEY });
    };
    const offs = [
      wsClient.on("task.created", refresh),
      wsClient.on("task.status_changed", refresh),
      wsClient.on("task.cancelled", refresh),
      wsClient.on("task.updated", refresh),
      wsClient.on("task.deadline_changed", refresh),
    ];
    return () => offs.forEach((off) => off());
  }, [qc]);

  return data ?? 0;
}
