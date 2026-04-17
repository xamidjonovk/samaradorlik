"use client";
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { tasksApi } from "@/lib/api";
import { useTaskStore } from "@/store/taskStore";
import { CreateTaskForm } from "@/components/tasks/CreateTaskForm";
import { TaskDrawer } from "@/components/tasks/TaskDrawer";
import type { Task, TaskStatus } from "@/types";

const COLUMNS: { status: TaskStatus; label: string; color: string }[] = [
  { status: "assigned", label: "Yangi", color: "border-slate-400" },
  { status: "in_progress", label: "Jarayonda", color: "border-orange-400" },
  { status: "blocker", label: "Bloker", color: "border-red-500" },
  { status: "review", label: "Tekshirish", color: "border-purple-400" },
  { status: "done", label: "Bajarildi", color: "border-green-500" },
];

const PRIORITY_COLORS: Record<string, string> = {
  high: "bg-red-100 border-l-red-500",
  medium: "bg-yellow-50 border-l-yellow-400",
  low: "bg-green-50 border-l-green-400",
};

function TaskCard({ task, onOpen }: { task: Task; onOpen: (id: string) => void }) {
  const isOverdue = task.deadline && new Date(task.deadline) < new Date() && task.status !== "done";
  const deadlineSoon =
    task.deadline &&
    new Date(task.deadline).getTime() - Date.now() < 24 * 60 * 60 * 1000 &&
    !isOverdue;

  return (
    <div
      onClick={() => onOpen(task.id)}
      className={`p-3 rounded border-l-4 shadow-sm cursor-pointer hover:shadow-md transition-shadow
        ${PRIORITY_COLORS[task.priority] ?? "bg-white border-l-slate-300"}
        ${isOverdue ? "ring-2 ring-red-400" : ""}`}
    >
      <p className="text-sm font-semibold text-slate-800 leading-snug mb-1">{task.title}</p>

      <div className="flex items-center gap-1 flex-wrap mt-2">
        {task.tags.slice(0, 2).map((tag) => (
          <span key={tag} className="text-xs bg-slate-100 text-slate-500 px-1.5 py-0.5 rounded">
            {tag}
          </span>
        ))}
      </div>

      <div className="flex items-center justify-between mt-2">
        <div className="flex -space-x-1">
          {task.assignees.slice(0, 3).map((a) => (
            <div
              key={a.user_id}
              title={a.full_name}
              className="w-6 h-6 rounded-full bg-blue-500 text-white text-xs flex items-center justify-center border-2 border-white"
            >
              {a.full_name[0]}
            </div>
          ))}
        </div>

        {task.deadline && (
          <span
            className={`text-xs font-mono ${
              isOverdue ? "text-red-600 font-bold" : deadlineSoon ? "text-orange-500 animate-pulse" : "text-slate-400"
            }`}
          >
            {new Date(task.deadline).toLocaleDateString("uz-UZ", { month: "short", day: "numeric" })}
          </span>
        )}
      </div>

      {task.active_blocker_count > 0 && (
        <div className="mt-1 text-xs text-red-500 font-semibold">🚧 Bloker mavjud</div>
      )}
    </div>
  );
}

function KanbanColumn({ status, label, color, onOpen }: { status: TaskStatus; label: string; color: string; onOpen: (id: string) => void }) {
  const tasks = useTaskStore((s) => s.byStatus(status));
  return (
    <div className="flex-1 min-w-[220px] max-w-xs">
      <div className={`mb-3 pb-2 border-b-2 ${color} flex items-center justify-between`}>
        <h3 className="text-sm font-semibold text-slate-600 uppercase tracking-wide">{label}</h3>
        <span className="text-xs bg-slate-100 text-slate-500 px-2 py-0.5 rounded-full">{tasks.length}</span>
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
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-orange-500" />
      </div>
    );
  }

  return (
    <div className="p-6">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-bold text-slate-800">Kanban Board</h1>
        <button
          onClick={() => setShowCreate(true)}
          className="px-4 py-2 bg-orange-500 text-white rounded text-sm font-medium hover:bg-orange-600 transition-colors"
        >
          + Topshiriq qo'shish
        </button>
      </div>
      <div className="flex gap-4 overflow-x-auto pb-4">
        {COLUMNS.map((col) => (
          <KanbanColumn key={col.status} {...col} onOpen={setOpenTaskId} />
        ))}
      </div>

      {showCreate && <CreateTaskForm onClose={() => setShowCreate(false)} />}
      {openTaskId && <TaskDrawer taskId={openTaskId} onClose={() => setOpenTaskId(null)} />}
    </div>
  );
}
