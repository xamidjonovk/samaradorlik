"use client";
import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus, AlertOctagon, Zap } from "lucide-react";
import { tasksApi } from "@/lib/api";
import { useTaskStore } from "@/store/taskStore";
import { sortTasksForBoard } from "@/store/taskStore";
import { CreateTaskForm } from "@/components/tasks/CreateTaskForm";
import { TaskDrawer } from "@/components/tasks/TaskDrawer";
import type { Task, TaskStatus } from "@/types";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

const COLUMNS: { status: TaskStatus; label: string; color: string }[] = [
  { status: "assigned", label: "Yangi", color: "border-slate-400" },
  { status: "in_progress", label: "Jarayonda", color: "border-primary" },
  { status: "blocker", label: "Bloker", color: "border-destructive" },
  { status: "review", label: "Tekshirish", color: "border-purple-400" },
  { status: "done", label: "Bajarildi", color: "border-emerald-500" },
];

const PRIORITY_COLORS: Record<string, string> = {
  high: "bg-destructive/10 border-l-destructive",
  medium: "bg-yellow-50 border-l-yellow-400",
  low: "bg-emerald-50 border-l-emerald-400",
};

function TaskCard({ task, onOpen }: { task: Task; onOpen: (id: string) => void }) {
  const isOverdue = task.deadline && new Date(task.deadline) < new Date() && task.status !== "done";
  const deadlineSoon =
    task.deadline &&
    new Date(task.deadline).getTime() - Date.now() < 24 * 60 * 60 * 1000 &&
    !isOverdue;

  return (
    <Card
      onClick={() => onOpen(task.id)}
      className={cn(
        "p-3 border-l-4 shadow-sm cursor-pointer hover:shadow-md active:shadow-none transition-shadow min-h-[88px]",
        PRIORITY_COLORS[task.priority] ?? "border-l-border",
        isOverdue && "ring-2 ring-destructive/60"
      )}
    >
      <p className="text-sm font-semibold leading-snug mb-1">{task.title}</p>

      <div className="flex items-center gap-1 flex-wrap mt-2">
        {task.type === "urgent" && (
          <Badge
            variant="secondary"
            className="text-xs font-semibold bg-destructive/15 text-destructive hover:bg-destructive/15 gap-0.5"
          >
            <Zap className="h-3 w-3" />
            Tezkor
          </Badge>
        )}
        {task.tags.slice(0, 2).map((tag) => (
          <Badge key={tag} variant="secondary" className="text-xs font-normal">
            {tag}
          </Badge>
        ))}
      </div>

      <div className="flex items-center justify-between mt-2">
        <div className="flex -space-x-1">
          {task.assignees.slice(0, 3).map((a) => (
            <div
              key={a.user_id}
              title={a.full_name}
              className="w-6 h-6 rounded-full bg-blue-500 text-white text-xs flex items-center justify-center border-2 border-background"
            >
              {a.full_name[0]}
            </div>
          ))}
        </div>

        {task.deadline && (
          <span
            className={cn(
              "text-xs font-mono",
              isOverdue
                ? "text-destructive font-bold"
                : deadlineSoon
                ? "text-primary animate-pulse"
                : "text-muted-foreground"
            )}
          >
            {new Date(task.deadline).toLocaleDateString("uz-UZ", { month: "short", day: "numeric" })}
          </span>
        )}
      </div>

      {task.active_blocker_count > 0 && (
        <div className="mt-1 text-xs text-destructive font-semibold flex items-center gap-1">
          <AlertOctagon className="h-3 w-3" /> Bloker mavjud
        </div>
      )}
    </Card>
  );
}

function KanbanColumn({
  status,
  label,
  color,
  onOpen,
}: {
  status: TaskStatus;
  label: string;
  color: string;
  onOpen: (id: string) => void;
}) {
  const allTasks = useTaskStore((s) => s.tasks);
  const tasks = useMemo(
    () => sortTasksForBoard(Object.values(allTasks).filter((t) => t.status === status)),
    [allTasks, status]
  );
  return (
    <div className="shrink-0 w-[75vw] sm:flex-1 sm:w-auto sm:min-w-[220px] sm:max-w-xs snap-start">
      <div
        className={cn(
          "mb-3 pb-2 border-b-2 flex items-center justify-between sticky top-0 z-10 bg-background",
          color
        )}
      >
        <h3 className="text-sm font-semibold text-muted-foreground uppercase tracking-wide">{label}</h3>
        <Badge variant="secondary" className="rounded-full">
          {tasks.length}
        </Badge>
      </div>
      <div className="space-y-2 min-h-[200px]">
        {tasks.map((task) => (
          <TaskCard key={task.id} task={task} onOpen={onOpen} />
        ))}
      </div>
    </div>
  );
}

export default function KanbanPage() {
  const setTasks = useTaskStore((s) => s.setTasks);
  const [showCreate, setShowCreate] = useState(false);
  const [openTaskId, setOpenTaskId] = useState<string | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["tasks"],
    queryFn: () => tasksApi.list({ page_size: 100 }).then((r) => r.data.items as Task[]),
  });

  useEffect(() => {
    if (data) setTasks(data);
  }, [data, setTasks]);

  if (isLoading) {
    return (
      <div className="p-4 sm:p-6">
        <div className="mb-4 sm:mb-6 flex items-center justify-between gap-2">
          <Skeleton className="h-8 w-32 sm:w-48" />
          <Skeleton className="h-11 w-40" />
        </div>
        <div className="flex gap-3 sm:gap-4 overflow-x-auto pb-4 -mx-4 sm:mx-0 px-4 sm:px-0 snap-x">
          {COLUMNS.map((c) => (
            <div
              key={c.status}
              className="shrink-0 w-[75vw] sm:flex-1 sm:w-auto sm:min-w-[220px] sm:max-w-xs space-y-2 snap-start"
            >
              <Skeleton className="h-6 w-full" />
              <Skeleton className="h-24 w-full" />
              <Skeleton className="h-24 w-full" />
            </div>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6">
      <div className="mb-4 sm:mb-6 flex items-center justify-between gap-2">
        <h1 className="text-xl sm:text-2xl font-bold">Kanban Board</h1>
        <Button onClick={() => setShowCreate(true)} className="min-h-11">
          <Plus className="h-4 w-4 mr-1" />
          <span className="hidden sm:inline">Topshiriq qo'shish</span>
          <span className="sm:hidden">Qo'shish</span>
        </Button>
      </div>
      <div className="flex gap-3 sm:gap-4 overflow-x-auto pb-4 -mx-4 sm:mx-0 px-4 sm:px-0 snap-x">
        {COLUMNS.map((col) => (
          <KanbanColumn key={col.status} {...col} onOpen={setOpenTaskId} />
        ))}
      </div>

      {showCreate && <CreateTaskForm open={showCreate} onClose={() => setShowCreate(false)} />}
      {openTaskId && <TaskDrawer taskId={openTaskId} onClose={() => setOpenTaskId(null)} />}
    </div>
  );
}
