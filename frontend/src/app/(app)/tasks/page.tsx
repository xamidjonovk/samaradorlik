"use client";

/**
 * Barcha topshiriqlar — kechikkanlarsiz.
 *
 * Kechikkanlar o'z sahifalarida: `/tasks/kechikkan/bajarilmagan` va
 * `/tasks/kechikkan/bajarilgan`. Ilgari ular shu sahifada ochiluvchi filtr
 * bo'lgan — bitta narsa ikki joydan (menyu + filtr) boshqarilardi.
 */

import { TasksView } from "@/components/tasks/TasksView";

export default function TasksPage() {
  return <TasksView mode="all" />;
}
