"use client";

/**
 * `Majlislar` sidebar yozuvi yonidagi qizil sanoq.
 *
 * Ko'rinish `PendingBadge` dan olinadi — `Ko'rib chiqish` va `Topshiriqlar`
 * belgilarining AYNAN o'zi: bir xil qizil, bir xil o'lcham, bir xil shakl.
 * Uchinchi, deyarli o'xshash komponent yozilmadi.
 *
 * Nol bo'lsa umuman chizilmaydi.
 */

import { PendingBadge } from "@/components/assistant/PendingBadge";
import { useMajlisTodayCount } from "@/lib/majlisBadge";

import { M } from "./strings";

export function MajlisBadge() {
  const count = useMajlisTodayCount();
  return <PendingBadge count={count} tone="sidebar" label={M.badgeAria(count)} />;
}
