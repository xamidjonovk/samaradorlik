"use client";

/**
 * ReviewBadge — sidebardagi `Ko'rib chiqish` yonidagi qizil sanoq.
 *
 * Mantiq va ko'rinish `PendingBadge.tsx` ga ko'chirildi: `Topshiriq tahlili`
 * tabidagi belgi ham AYNAN o'sha komponentni va o'sha react-query kalitini
 * ishlatadi. Ikkita o'xshash, lekin alohida belgi bo'lsa, ular bir kun kelib
 * har xil son ko'rsatardi.
 *
 * Bu fayl o'chirilmadi — `layout.tsx` va boshqa shoxchalardagi importlar
 * ishlayveradi.
 */

import { PendingBadge, usePendingCount } from "./PendingBadge";
import { S } from "./strings";

// Qayta eksport: eski import yo'llari (`from "./ReviewBadge"`) buzilmasin.
export { PENDING_COUNT_KEY, useAdjustPendingCount, usePendingCount } from "./PendingBadge";

export function ReviewBadge() {
  const count = usePendingCount();
  return <PendingBadge count={count} tone="sidebar" label={S.badgeAria(count)} />;
}
