import type { TaskStatus } from "@hokimiyat/shared/types";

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

export function canTransition(from: TaskStatus, to: TaskStatus): boolean {
  return STATUS_TRANSITIONS[from]?.includes(to) ?? false;
}

// Transitions that need extra data beyond {status}. DnD should not be allowed
// for these; route through the task drawer's prompt instead.
export function transitionNeedsReason(from: TaskStatus, to: TaskStatus): boolean {
  return to === "overdue" || from === "overdue";
}
