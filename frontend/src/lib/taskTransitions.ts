import type { TaskStatus } from "@hokimiyat/shared/types";

// Mirror of backend STATUS_TRANSITIONS in backend/app/domains/tasks/models.py
// per TASK_FLOW.md §3 + §11 + §12. Backend remains authoritative; this map
// is only used for client-side gating (kanban DnD, drawer button list).
//
// LOCKED has no public transitions — backend flips LOCKED → ASSIGNED when
// the last parent dependency reaches COMPLETED. CANCELLED is reachable
// from any non-terminal state (Rahbar / Bo'lim boshlig'i only) but is
// surfaced via a dedicated cancel CTA, not the generic transition list.
export const STATUS_TRANSITIONS: Record<TaskStatus, TaskStatus[]> = {
  created: ["assigned"],
  locked: [],
  assigned: ["in_progress"],
  in_progress: ["in_review"],
  in_review: ["completed", "in_progress"],
  completed: ["archived"],
  cancelled: ["archived"],
  archived: [],
  // per-executor only — never set on Task.status
  blocked: [],
};

export function canTransition(from: TaskStatus, to: TaskStatus): boolean {
  return STATUS_TRANSITIONS[from]?.includes(to) ?? false;
}

// Reasons collected via dedicated CTAs, not generic DnD:
//  - cancel: requires reason (TaskCancelRequest, §12)
//  - in_review → completed: requires creator role (§4) + approval chain (§9)
//  - in_review → in_progress: rejection path, surfaced via Reject button (§9)
//  - deadline change while DELAYED flag active: requires overdue_reason (§7)
export function transitionNeedsReason(from: TaskStatus, to: TaskStatus): boolean {
  if (to === "completed") return true;
  if (from === "in_review" && to === "in_progress") return true;
  return false;
}
