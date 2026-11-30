import type {
  TaskFlagType,
  TaskStatus,
  Role,
} from "@hokimiyat/shared/types";

// TASK_FLOW.md §2.1 — global Task statuses (uz-Latn labels).
export const STATUS_LABEL: Record<TaskStatus, string> = {
  created: "Yaratildi",
  locked: "Bog'liqlik kutilmoqda",
  assigned: "Yangi",
  in_progress: "Jarayonda",
  in_review: "Tekshirishda",
  completed: "Bajarildi",
  cancelled: "Bekor qilindi",
  archived: "Arxiv",
  // per-executor only
  blocked: "Blokda",
};

export const STATUS_CLASS: Record<TaskStatus, string> = {
  created: "bg-slate-100 text-slate-700 hover:bg-slate-100",
  locked: "bg-zinc-200 text-zinc-700 hover:bg-zinc-200",
  assigned: "bg-slate-200 text-slate-800 hover:bg-slate-200",
  in_progress: "bg-primary/15 text-primary hover:bg-primary/15",
  in_review: "bg-purple-100 text-purple-700 hover:bg-purple-100",
  completed: "bg-emerald-100 text-emerald-700 hover:bg-emerald-100",
  cancelled: "bg-rose-100 text-rose-700 hover:bg-rose-100",
  archived: "bg-slate-50 text-slate-500 hover:bg-slate-50",
  blocked: "bg-destructive/15 text-destructive hover:bg-destructive/15",
};

// Hex versions for Recharts donut on dashboard.
export const STATUS_HEX: Record<TaskStatus, string> = {
  created: "#cbd5e1",
  locked: "#a1a1aa",
  assigned: "#94a3b8",
  in_progress: "#f0883e",
  in_review: "#bc8cff",
  completed: "#3fb950",
  cancelled: "#fb7185",
  archived: "#64748b",
  blocked: "#ff7b72",
};

// TASK_FLOW.md §2.2 — non-blocking sub-state flags rendered as chips
// alongside (not replacing) the main status pill.
export const FLAG_LABEL: Record<TaskFlagType, string> = {
  delayed: "Kechikdi",
  blocked: "Blokda",
  escalated: "Eskalatsiya",
  // samaradorlik-6fo: Gemini judged the submitted response off-topic.
  irrelevant_response: "Javob mos emas",
  // samaradorlik-hpj: estimate no longer fits the time left, still unstarted.
  at_risk_unstarted: "Boshlanmagan — xavf",
};

export const FLAG_CLASS: Record<TaskFlagType, string> = {
  delayed: "bg-amber-100 text-amber-800 hover:bg-amber-100",
  blocked: "bg-destructive/15 text-destructive hover:bg-destructive/15",
  escalated: "bg-orange-100 text-orange-700 hover:bg-orange-100",
  irrelevant_response: "bg-purple-100 text-purple-700 hover:bg-purple-100",
  at_risk_unstarted: "bg-rose-100 text-rose-700 hover:bg-rose-100",
};

export const FLAG_HEX: Record<TaskFlagType, string> = {
  delayed: "#f59e0b",
  blocked: "#ef4444",
  escalated: "#f97316",
  irrelevant_response: "#a855f7",
  at_risk_unstarted: "#f43f5e",
};

// TASK_FLOW.md §4 + §12 — only Rahbar / Bo'lim boshlig'i (and super_admin
// who can act on either's behalf) may cancel a non-terminal task.
const CANCEL_ROLES: Role[] = ["super_admin", "rahbar", "bolim_boshlighi"];

const CANCEL_BLOCKED_STATUSES: TaskStatus[] = [
  "completed",
  "cancelled",
  "archived",
];

export function canCancelTask(role: Role | undefined, status: TaskStatus): boolean {
  if (!role) return false;
  if (CANCEL_BLOCKED_STATUSES.includes(status)) return false;
  return CANCEL_ROLES.includes(role);
}
