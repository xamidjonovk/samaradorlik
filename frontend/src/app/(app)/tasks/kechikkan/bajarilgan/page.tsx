"use client";

/**
 * Kechikkan, lekin oxiri bajarilgan topshiriqlar.
 *
 * DELAYED bayrog'i o'chirilmaydi, shuning uchun topshiriq bajarilgach ham
 * kechikkanlar orasida qoladi — faqat shu sahifaga o'tadi.
 */

import { TasksView } from "@/components/tasks/TasksView";

export default function DelayedDonePage() {
  return <TasksView mode="delayed_done" />;
}
