import { cn } from "@vo/lib/cn";
import type { HTMLAttributes } from "react";
import type { TaskPriority, TaskStatus } from "@vo/lib/types";

type BadgeVariant =
  | "default"
  | "primary"
  | "success"
  | "warning"
  | "danger"
  | "muted";

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

const variantClasses: Record<BadgeVariant, string> = {
  default: "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300",
  primary: "bg-primary-100 text-primary-700 dark:bg-primary-900 dark:text-primary-300",
  success: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900 dark:text-emerald-300",
  warning: "bg-amber-100 text-amber-700 dark:bg-amber-900 dark:text-amber-300",
  danger: "bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300",
  /* FIX 2: text-zinc-500 on bg-zinc-100 is ~4.0:1 — fails WCAG AA for normal text. Bumped to zinc-600 (≈5.9:1). */
  muted: "bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300",
};

export function Badge({ variant = "default", className, ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium",
        variantClasses[variant],
        className
      )}
      {...props}
    />
  );
}

/** Priority badge with appropriate color */
export function PriorityBadge({ priority }: { priority: TaskPriority }) {
  const config: Record<TaskPriority, { variant: BadgeVariant; label: string }> = {
    yuqori: { variant: "danger", label: "Yuqori" },
    "o'rta": { variant: "warning", label: "O'rta" },
    past: { variant: "muted", label: "Past" },
  };
  const { variant, label } = config[priority];
  return <Badge variant={variant}>{label}</Badge>;
}

/** Status badge for task status */
export function StatusBadge({ status }: { status: TaskStatus }) {
  const config: Record<TaskStatus, { variant: BadgeVariant; label: string }> = {
    yangi: { variant: "primary", label: "Yangi" },
    jarayonda: { variant: "warning", label: "Jarayonda" },
    bajarildi: { variant: "success", label: "Bajarildi" },
  };
  const { variant, label } = config[status];
  return <Badge variant={variant}>{label}</Badge>;
}

/** Recording mode badge */
export function ModeBadge({ mode }: { mode: "batch" | "streaming" }) {
  return (
    <Badge variant={mode === "batch" ? "primary" : "success"}>
      {mode === "batch" ? "Batch" : "Streaming"}
    </Badge>
  );
}
