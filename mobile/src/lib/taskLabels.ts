import type { TaskPriority } from "@hokimiyat/shared/types";
import { t } from "../i18n";

export function priorityLabel(p: TaskPriority): string {
  return t(`tasks.priority.${p}`);
}

export const PRIORITY_BG: Record<TaskPriority, string> = {
  high: "bg-rose-100",
  medium: "bg-yellow-100",
  low: "bg-emerald-100",
};

export const PRIORITY_FG: Record<TaskPriority, string> = {
  high: "text-rose-700",
  medium: "text-yellow-800",
  low: "text-emerald-700",
};

export const PRIORITY_ORDER: Record<TaskPriority, number> = {
  high: 0,
  medium: 1,
  low: 2,
};
