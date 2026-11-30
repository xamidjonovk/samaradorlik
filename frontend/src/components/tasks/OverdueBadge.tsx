"use client";

/**
 * `Topshiriqlar` sidebar yozuvi yonidagi qizil sanoq.
 *
 * Ko'rinish `PendingBadge` dan olinadi — `Ko'rib chiqish` belgisining AYNAN
 * o'zi: bir xil qizil, bir xil o'lcham, bir xil shakl. Ikkinchi, deyarli
 * o'xshash komponent yozilmadi.
 *
 * Nol bo'lsa umuman chizilmaydi.
 */

import { PendingBadge } from "@/components/assistant/PendingBadge";
import { useOverdueCount } from "@/lib/tasksBadge";

export function OverdueBadge() {
  const count = useOverdueCount();
  return (
    <PendingBadge
      count={count}
      tone="sidebar"
      label={`Topshiriqlar — ${count} ta kechikkan, bajarilmagan topshiriq`}
    />
  );
}
