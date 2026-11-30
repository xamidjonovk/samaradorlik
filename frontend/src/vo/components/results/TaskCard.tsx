"use client";

import { CalendarDays } from "lucide-react";
import { PriorityBadge, StatusBadge } from "@vo/components/ui/Badge";
import { formatDateShort } from "@vo/lib/format";
import type { Task, TaskStatus } from "@vo/lib/types";
import { useState } from "react";

interface TaskCardProps {
  task: Task;
  onStatusChange?: (taskId: number, status: TaskStatus) => void;
}

const STATUS_OPTIONS: { value: TaskStatus; label: string }[] = [
  { value: "yangi", label: "Yangi" },
  { value: "jarayonda", label: "Jarayonda" },
  { value: "bajarildi", label: "Bajarildi" },
];

export function TaskCard({ task, onStatusChange }: TaskCardProps) {
  const [status, setStatus] = useState<TaskStatus>(task.status);

  function handleStatusChange(e: React.ChangeEvent<HTMLSelectElement>) {
    const newStatus = e.target.value as TaskStatus;
    setStatus(newStatus);
    onStatusChange?.(task.id, newStatus);
  }

  return (
    <article
      className="border border-border rounded-xl p-4 bg-white dark:bg-zinc-900 hover:shadow-sm transition-shadow space-y-3"
      aria-label={`Topshiriq: ${task.title}`}
    >
      {/* Header row */}
      <div className="flex items-start justify-between gap-3">
        <h4 className="font-medium text-base leading-snug">{task.title}</h4>
        <div className="shrink-0">
          <PriorityBadge priority={task.priority} />
        </div>
      </div>

      {/* Description */}
      {task.description && (
        <p className="text-sm text-muted-foreground leading-relaxed">
          {task.description}
        </p>
      )}

      {/* Footer row */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
        <div className="flex items-center gap-4">
          {/* Due date */}
          {task.due_date && (
            <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <CalendarDays className="h-3.5 w-3.5" aria-hidden="true" />
              <time dateTime={task.due_date}>
                {formatDateShort(task.due_date)}
              </time>
            </div>
          )}

          {/* Current status badge (display only) */}
          <StatusBadge status={status} />
        </div>

        <select
          value={status}
          onChange={handleStatusChange}
          aria-label={`"${task.title}" topshirig'i holatini o'zgartirish`}
          className="text-xs border border-border rounded-lg px-2.5 py-2.5 min-h-[44px] bg-background text-foreground focus:outline-none focus:ring-2 focus:ring-primary-800 cursor-pointer"
        >
          {STATUS_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>
    </article>
  );
}
