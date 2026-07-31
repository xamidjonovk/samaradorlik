"use client";

/**
 * Kutayotgan topshiriqlar sanog'i — BITTA manba, BITTA ko'rinish.
 *
 * Sidebardagi `Ko'rib chiqish` yonidagi belgi ham, `Topshiriq tahlili` tabidagi
 * belgi ham shu fayldan chiqadi. Ikkalasi bir xil react-query kaliti bilan
 * bir xil so'rovni o'qiydi, shuning uchun ular hech qachon bir-biriga zid
 * qiymat ko'rsata olmaydi — zid bo'lishi mumkin bo'lgan dizayn noto'g'ri
 * dizayn.
 *
 * NIMA SANALADI: `state = 'editing'` va `deleted_at IS NULL` bo'lgan qatorlar,
 * BARCHA kunlar bo'ylab. Yo'naltirilgan qatorlar sanalmaydi — ular endi
 * `Yo'naltirilgan` tabida va xodim zimmasidagi ish emas. O'chirilganlar ham
 * sanalmaydi.
 *
 * YANGILANISH ikki qatlamli — sabab `ReviewBadge` da batafsil yozilgan:
 * WebSocket tez yo'l (4 workerda ishonchsiz), 60 soniyalik so'rov + oynaga
 * qaytilganda yangilash esa kafolat.
 *
 * Nolda hech narsa chizilmaydi.
 */

import { useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { getPendingCount } from "@/lib/assistantApi";
import { useHasPermission } from "@/hooks/use-permissions";
import { wsClient } from "@/lib/ws";

import { S } from "./strings";

export const PENDING_COUNT_KEY = ["assistant", "pending-count"] as const;

/** Sanoq — ikkala belgi ham, panel ham shu hookdan oladi. */
export function usePendingCount(): number {
  // Aynan `Ko'rib chiqish` menyusi va tablari bilan bir xil shart. Faqat
  // `candidate:read` bo'lsa, bo'lim boshlig'ida tablar ochilib turar, lekin
  // yonidagi sanoq chizilmasdi — u so'rovni umuman yubormasdi.
  const canCreateTask = useHasPermission("task:create");
  const canReadCandidates = useHasPermission("candidate:read");
  const canReview = canCreateTask || canReadCandidates;
  const qc = useQueryClient();

  const { data } = useQuery({
    queryKey: PENDING_COUNT_KEY,
    queryFn: getPendingCount,
    enabled: canReview,
    staleTime: 30_000,
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
  });

  useEffect(() => {
    if (!canReview) return;
    const refresh = () => {
      void qc.invalidateQueries({ queryKey: PENDING_COUNT_KEY });
    };
    const offs = [
      wsClient.on("assistant.draft.created", refresh),
      wsClient.on("assistant.draft.changed", refresh),
      wsClient.on("assistant.draft.routed", refresh),
    ];
    return () => offs.forEach((off) => off());
  }, [canReview, qc]);

  return canReview ? (data ?? 0) : 0;
}

/** Yo'naltirilgandan keyin darhol kamaytirish uchun. */
export function useAdjustPendingCount() {
  const qc = useQueryClient();
  return (delta: number) => {
    qc.setQueryData(PENDING_COUNT_KEY, (prev: number | undefined) =>
      typeof prev === "number" ? Math.max(0, prev + delta) : prev,
    );
    // Optimistik qiymat darhol ko'rinadi, keyin server bilan solishtiriladi.
    void qc.invalidateQueries({ queryKey: PENDING_COUNT_KEY });
  };
}

/**
 * Belgining o'zi. `tone="sidebar"` navy fonda (oq halqa bilan), `tone="tab"`
 * oq fonda — shakl, rang va o'lcham bir xil, faqat kontrast halqasi farq
 * qiladi.
 */
export function PendingBadge({
  count,
  tone = "tab",
  label,
}: {
  count: number;
  tone?: "sidebar" | "tab";
  label?: string;
}) {
  if (count <= 0) return null;
  return (
    <span
      aria-label={label ?? S.tabBadgeAria(count)}
      className={`inline-flex h-5 min-w-5 shrink-0 items-center justify-center rounded-full bg-red-600 px-1.5 text-[11px] font-bold leading-none text-white ${
        tone === "sidebar" ? "ml-auto ring-1 ring-white/40" : "ml-2"
      }`}
    >
      {count > 99 ? "99+" : count}
    </span>
  );
}
