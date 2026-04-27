import type { TaskStatus } from "@hokimiyat/shared/types";
import { t } from "../i18n";

// Mirrors backend STATUS_TRANSITIONS in backend/app/models/task.py.
// Keep in sync with that source of truth; backend still validates.
export const STATUS_TRANSITIONS: Record<TaskStatus, TaskStatus[]> = {
  created: ["assigned"],
  assigned: ["in_progress", "overdue"],
  in_progress: ["blocker", "review", "overdue"],
  blocker: ["in_progress"],
  review: ["done", "in_progress"],
  overdue: ["in_progress", "archived"],
  done: ["archived"],
  archived: [],
};

export function statusLabel(s: TaskStatus): string {
  return t(`tasks.status.${s}`);
}

export const STATUS_BG: Record<TaskStatus, string> = {
  created: "bg-slate-100",
  assigned: "bg-slate-200",
  in_progress: "bg-indigo-100",
  blocker: "bg-rose-100",
  review: "bg-purple-100",
  overdue: "bg-rose-200",
  done: "bg-emerald-100",
  archived: "bg-slate-100",
};

export const STATUS_FG: Record<TaskStatus, string> = {
  created: "text-slate-700",
  assigned: "text-slate-800",
  in_progress: "text-indigo-700",
  blocker: "text-rose-700",
  review: "text-purple-700",
  overdue: "text-rose-800",
  done: "text-emerald-700",
  archived: "text-slate-500",
};

export function transitionNeedsReason(from: TaskStatus, to: TaskStatus): boolean {
  return to === "overdue" || from === "overdue";
}

export function canTransition(from: TaskStatus, to: TaskStatus): boolean {
  return STATUS_TRANSITIONS[from]?.includes(to) ?? false;
}
