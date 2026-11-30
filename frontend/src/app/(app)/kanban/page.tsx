"use client";
import { useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  DndContext,
  DragOverlay,
  PointerSensor,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import { MSIcon } from "@/components/ui/ms-icon";
import { tasksApi } from "@hokimiyat/shared/api";
import { useTaskStore } from "@/store/taskStore";
import { CreateTaskForm } from "@/components/tasks/CreateTaskForm";
import { TaskDrawer } from "@/components/tasks/TaskDrawer";
import { KanbanViewBar, DEFAULT_VIEW_CONFIG } from "@/components/kanban/KanbanViewBar";
import type { KanbanSort, KanbanViewConfig, Task, TaskStatus } from "@hokimiyat/shared/types";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { canTransition, transitionNeedsReason } from "@/lib/taskTransitions";
import { formatUzDate } from "@/lib/businessCalendar";
import { FLAG_CLASS, FLAG_LABEL } from "@/lib/taskStatus";

// TASK_FLOW.md §2.1 + §3 — kanban shows the canonical state path.
// CANCELLED + LOCKED + ARCHIVED are off the board (filtered to side panels);
// "blocked" is a sub-state flag rendered as a chip on the card, not a column.
const COLUMNS: { status: TaskStatus; label: string; color: string }[] = [
  { status: "assigned", label: "Yangi", color: "border-slate-400" },
  { status: "in_progress", label: "Jarayonda", color: "border-primary" },
  { status: "in_review", label: "Tekshirishda", color: "border-purple-400" },
  { status: "completed", label: "Bajarildi", color: "border-emerald-500" },
];

const PRIORITY_COLORS: Record<string, string> = {
  high: "bg-destructive/10 border-l-destructive",
  medium: "bg-yellow-50 border-l-yellow-400",
  low: "bg-emerald-50 border-l-emerald-400",
};

const P_ORDER: Record<string, number> = { high: 0, medium: 1, low: 2 };

function sortTasks(tasks: Task[], sort: KanbanSort): Task[] {
  return [...tasks].sort((a, b) => {
    if (sort === "priority") {
      if (P_ORDER[a.priority] !== P_ORDER[b.priority]) {
        return P_ORDER[a.priority] - P_ORDER[b.priority];
      }
      if (a.deadline && b.deadline) {
        return new Date(a.deadline).getTime() - new Date(b.deadline).getTime();
      }
      return 0;
    }
    if (sort === "deadline") {
      if (a.deadline && b.deadline) {
        return new Date(a.deadline).getTime() - new Date(b.deadline).getTime();
      }
      if (a.deadline) return -1;
      if (b.deadline) return 1;
      return 0;
    }
    return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
  });
}

function applyFilters(tasks: Task[], config: KanbanViewConfig): Task[] {
  const f = config.filters ?? {};
  const search = f.search?.trim().toLowerCase() ?? "";
  return tasks.filter((t) => {
    if (f.priority && t.priority !== f.priority) return false;
    if (f.type && t.type !== f.type) return false;
    if (f.assignee_id && !t.assignees.some((a) => a.user_id === f.assignee_id)) {
      return false;
    }
    if (search) {
      const hay = `${t.title} ${t.description ?? ""}`.toLowerCase();
      if (!hay.includes(search)) return false;
    }
    return true;
  });
}

const TERMINAL_STATUSES: TaskStatus[] = ["completed", "cancelled", "archived"];

function TaskCardContent({ task }: { task: Task }) {
  const flags = task.active_flags ?? [];
  const isTerminal = TERMINAL_STATUSES.includes(task.status);
  const isDelayedFlag = flags.includes("delayed");
  const isOverdueDate =
    !!task.deadline && new Date(task.deadline) < new Date() && !isTerminal;
  const deadlineSoon =
    task.deadline &&
    new Date(task.deadline).getTime() - Date.now() < 24 * 60 * 60 * 1000 &&
    !isOverdueDate;

  return (
    <>
      <p className="text-sm font-semibold leading-snug mb-1">{task.title}</p>

      <div className="flex items-center gap-1 flex-wrap mt-2">
        {task.type === "urgent" && (
          <Badge
            variant="secondary"
            className="text-xs font-semibold bg-destructive/15 text-destructive hover:bg-destructive/15 gap-0.5"
          >
            <MSIcon name="bolt" className="h-3 w-3" />
            Tezkor
          </Badge>
        )}
        {flags.map((f) => (
          <Badge
            key={f}
            variant="secondary"
            className={cn("text-xs font-normal", FLAG_CLASS[f])}
          >
            {FLAG_LABEL[f]}
          </Badge>
        ))}
        {task.tags.slice(0, 2).map((tag) => (
          <Badge key={tag} variant="secondary" className="text-xs font-normal">
            {tag}
          </Badge>
        ))}
      </div>

      {/* Kim berdi → kimga. Kartada faqat bosh harflar bo'lgani uchun
          «bu topshiriq kimniki?» degan savol javobsiz qolardi. */}
      <div className="mt-2 space-y-0.5 text-[11px] text-muted-foreground">
        <p className="truncate">
          <span className="font-medium text-foreground">Yaratdi:</span>{" "}
          {task.creator_name ?? "—"}
        </p>
        <p className="truncate">
          <span className="font-medium text-foreground">Ijrochi:</span>{" "}
          {task.assignees.map((a) => a.full_name).join(", ") || "—"}
        </p>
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
              isDelayedFlag || isOverdueDate
                ? "text-destructive font-bold"
                : deadlineSoon
                ? "text-primary animate-pulse"
                : "text-muted-foreground"
            )}
          >
            {formatUzDate(task.deadline)}
          </span>
        )}
      </div>

      {task.active_blocker_count > 0 && (
        <div className="mt-1 text-xs text-destructive font-semibold flex items-center gap-1">
          <MSIcon name="report" className="h-3 w-3" /> Bloker mavjud
        </div>
      )}
    </>
  );
}

function TaskCardOverlay({ task }: { task: Task }) {
  const isTerminal = TERMINAL_STATUSES.includes(task.status);
  const isOverdueTask =
    task.deadline && new Date(task.deadline) < new Date() && !isTerminal;
  return (
    <Card
      className={cn(
        "p-3 border-l-4 shadow-lg rotate-2 cursor-grabbing min-h-[88px] select-none",
        PRIORITY_COLORS[task.priority] ?? "border-l-border",
        isOverdueTask && "ring-2 ring-destructive/60"
      )}
    >
      <TaskCardContent task={task} />
    </Card>
  );
}

function TaskCard({ task, onOpen }: { task: Task; onOpen: (id: string) => void }) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({
    id: task.id,
    data: { status: task.status },
  });

  const isTerminalTask = TERMINAL_STATUSES.includes(task.status);
  const isOverdueTask =
    task.deadline && new Date(task.deadline) < new Date() && !isTerminalTask;

  return (
    <Card
      ref={setNodeRef}
      {...attributes}
      {...listeners}
      onClick={() => {
        if (!isDragging) onOpen(task.id);
      }}
      className={cn(
        "p-3 border-l-4 shadow-sm cursor-grab active:cursor-grabbing hover:shadow-md transition-shadow min-h-[88px] touch-none select-none",
        PRIORITY_COLORS[task.priority] ?? "border-l-border",
        isOverdueTask && "ring-2 ring-destructive/60",
        isDragging && "opacity-40"
      )}
    >
      <TaskCardContent task={task} />
    </Card>
  );
}

function KanbanColumn({
  status,
  label,
  color,
  tasks,
  onOpen,
  dragSourceStatus,
}: {
  status: TaskStatus;
  label: string;
  color: string;
  tasks: Task[];
  onOpen: (id: string) => void;
  dragSourceStatus: TaskStatus | null;
}) {
  const isDragActive = dragSourceStatus !== null;
  const isSameColumn = dragSourceStatus === status;
  const isAllowed =
    dragSourceStatus !== null &&
    !isSameColumn &&
    canTransition(dragSourceStatus, status) &&
    !transitionNeedsReason(dragSourceStatus, status);
  const isDisabledTarget = isDragActive && !isSameColumn && !isAllowed;

  const { setNodeRef, isOver } = useDroppable({
    id: `col:${status}`,
    data: { status },
    disabled: isDisabledTarget,
  });

  return (
    <div className="shrink-0 w-[75vw] sm:flex-1 sm:w-auto sm:min-w-[220px] sm:max-w-xs snap-start">
      <div
        className={cn(
          "mb-3 pb-2 border-b-2 flex items-center justify-between sticky top-0 z-10 bg-background",
          color
        )}
      >
        <h3 className="text-sm font-semibold text-muted-foreground uppercase tracking-wide">
          {label}
        </h3>
        <Badge variant="secondary" className="rounded-full">
          {tasks.length}
        </Badge>
      </div>
      <div
        ref={setNodeRef}
        className={cn(
          "space-y-2 min-h-[200px] rounded-md transition-colors p-1 -m-1",
          isAllowed && "bg-primary/5 ring-2 ring-primary/30 ring-dashed",
          isOver && isAllowed && "bg-primary/10 ring-primary/60",
          isDisabledTarget && "opacity-40 bg-muted/30"
        )}
      >
        {tasks.map((task) => (
          <TaskCard key={task.id} task={task} onOpen={onOpen} />
        ))}
      </div>
    </div>
  );
}

export default function KanbanPage() {
  const setTasks = useTaskStore((s) => s.setTasks);
  const allTasks = useTaskStore((s) => s.tasks);
  const updateTaskStatus = useTaskStore((s) => s.updateTaskStatus);
  const qc = useQueryClient();

  const [showCreate, setShowCreate] = useState(false);
  const [openTaskId, setOpenTaskId] = useState<string | null>(null);
  const [viewConfig, setViewConfig] = useState<KanbanViewConfig>(DEFAULT_VIEW_CONFIG);
  const [activeViewId, setActiveViewId] = useState<string | null>(null);
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);
  const [dndError, setDndError] = useState<string | null>(null);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } })
  );

  const { data, isLoading } = useQuery({
    queryKey: ["tasks"],
    queryFn: () => tasksApi.list({ page_size: 100 }).then((r) => r.data.items as Task[]),
  });

  useEffect(() => {
    if (data) setTasks(data);
  }, [data, setTasks]);

  const visibleColumns = useMemo(
    () =>
      COLUMNS.filter((c) =>
        (viewConfig.visible_columns ?? COLUMNS.map((x) => x.status)).includes(c.status)
      ),
    [viewConfig.visible_columns]
  );

  const tasksByColumn = useMemo(() => {
    const filtered = applyFilters(Object.values(allTasks), viewConfig);
    const sort = viewConfig.sort ?? "priority";
    const map: Record<string, Task[]> = {};
    for (const col of visibleColumns) {
      map[col.status] = sortTasks(
        filtered.filter((t) => t.status === col.status),
        sort
      );
    }
    return map;
  }, [allTasks, viewConfig, visibleColumns]);

  const activeTask = activeTaskId ? allTasks[activeTaskId] : null;
  const dragSourceStatus: TaskStatus | null = activeTask?.status ?? null;

  function handleDragStart(e: DragStartEvent) {
    setDndError(null);
    setActiveTaskId(String(e.active.id));
  }

  async function handleDragEnd(e: DragEndEvent) {
    const taskId = String(e.active.id);
    setActiveTaskId(null);
    if (!e.over) return;

    const target = e.over.data.current as { status?: TaskStatus } | undefined;
    const targetStatus = target?.status;
    const task = allTasks[taskId];
    if (!task || !targetStatus || task.status === targetStatus) return;

    if (!canTransition(task.status, targetStatus) || transitionNeedsReason(task.status, targetStatus)) {
      return;
    }

    // TASK_FLOW.md §7: a late task may only move forward with an overdue
    // reason, and drag-and-drop has nowhere to type one. Say so in Uzbek
    // instead of letting the backend answer with its English 400.
    if ((task.active_flags ?? []).includes("delayed") && targetStatus === "in_review") {
      setDndError(
        "Kechikkan topshiriqni bu yerdan ko'chirib bo'lmaydi — uni oching va kechikish sababini kiriting.",
      );
      return;
    }

    const prevStatus = task.status;
    updateTaskStatus(taskId, targetStatus);
    try {
      await tasksApi.updateStatus(taskId, targetStatus);
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["task", taskId] });
    } catch (err: unknown) {
      updateTaskStatus(taskId, prevStatus);
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setDndError(detail ?? "O'tkazishda xatolik");
    }
  }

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
          <MSIcon name="add" className="h-4 w-4 mr-1" />
          <span className="hidden sm:inline">Topshiriq qo&apos;shish</span>
          <span className="sm:hidden">Qo&apos;shish</span>
        </Button>
      </div>

      <KanbanViewBar
        config={viewConfig}
        onConfigChange={setViewConfig}
        activeViewId={activeViewId}
        onActiveViewChange={setActiveViewId}
      />

      {dndError && (
        <div className="mb-3 px-3 py-2 text-sm rounded-md border border-destructive/40 bg-destructive/10 text-destructive">
          {dndError}
        </div>
      )}

      <DndContext sensors={sensors} onDragStart={handleDragStart} onDragEnd={handleDragEnd}>
        <div className="flex gap-3 sm:gap-4 overflow-x-auto pb-4 -mx-4 sm:mx-0 px-4 sm:px-0 snap-x">
          {visibleColumns.map((col) => (
            <KanbanColumn
              key={col.status}
              {...col}
              tasks={tasksByColumn[col.status] ?? []}
              onOpen={setOpenTaskId}
              dragSourceStatus={dragSourceStatus}
            />
          ))}
        </div>
        <DragOverlay dropAnimation={null}>
          {activeTask ? <TaskCardOverlay task={activeTask} /> : null}
        </DragOverlay>
      </DndContext>

      {showCreate && <CreateTaskForm open={showCreate} onClose={() => setShowCreate(false)} />}
      {openTaskId && <TaskDrawer taskId={openTaskId} onClose={() => setOpenTaskId(null)} />}
    </div>
  );
}
