import { create } from "zustand";
import type { Task, TaskStatus } from "@hokimiyat/shared/types";

interface TaskStore {
  tasks: Record<string, Task>;
  setTasks: (tasks: Task[]) => void;
  upsertTask: (task: Task) => void;
  updateTaskStatus: (taskId: string, status: TaskStatus) => void;
  removeTask: (taskId: string) => void;

}

export function sortTasksForBoard(tasks: Task[]): Task[] {
  const pOrder: Record<string, number> = { high: 0, medium: 1, low: 2 };
  return [...tasks].sort((a, b) => {
    if (pOrder[a.priority] !== pOrder[b.priority]) {
      return pOrder[a.priority] - pOrder[b.priority];
    }
    if (a.deadline && b.deadline) {
      return new Date(a.deadline).getTime() - new Date(b.deadline).getTime();
    }
    return 0;
  });
}

export const useTaskStore = create<TaskStore>((set) => ({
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
}));
