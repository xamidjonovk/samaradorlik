import { create } from "zustand";
import type { Task, TaskStatus } from "@/types";

interface TaskStore {
  tasks: Record<string, Task>;
  setTasks: (tasks: Task[]) => void;
  upsertTask: (task: Task) => void;
  updateTaskStatus: (taskId: string, status: TaskStatus) => void;
  removeTask: (taskId: string) => void;

  // Kanban — tasks grouped by status
  byStatus: (status: TaskStatus) => Task[];
}

export const useTaskStore = create<TaskStore>((set, get) => ({
  tasks: {},

  setTasks: (tasks) => {
    const map: Record<string, Task> = {};
    tasks.forEach((t) => (map[t.id] = t));
    set({ tasks: map });
  },

  upsertTask: (task) =>
    set((state) => ({ tasks: { ...state.tasks, [task.id]: task } })),

  updateTaskStatus: (taskId, status) =>
    set((state) => {
      const task = state.tasks[taskId];
      if (!task) return state;
      return { tasks: { ...state.tasks, [taskId]: { ...task, status } } };
    }),

  removeTask: (taskId) =>
    set((state) => {
      const { [taskId]: _, ...rest } = state.tasks;
      return { tasks: rest };
    }),

  byStatus: (status) =>
    Object.values(get().tasks)
      .filter((t) => t.status === status)
      .sort((a, b) => {
        // Sort by priority then deadline
        const pOrder = { high: 0, medium: 1, low: 2 };
        if (pOrder[a.priority] !== pOrder[b.priority]) {
          return pOrder[a.priority] - pOrder[b.priority];
        }
        if (a.deadline && b.deadline) {
          return new Date(a.deadline).getTime() - new Date(b.deadline).getTime();
        }
        return 0;
      }),
}));
