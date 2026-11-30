"use client";

/** Kechikkan va hali bajarilmagan topshiriqlar — sidebardagi alohida bo'lim. */

import { TasksView } from "@/components/tasks/TasksView";

export default function DelayedPendingPage() {
  return <TasksView mode="delayed_pending" />;
}
