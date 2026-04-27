import type {
  KanbanSort,
  KanbanViewConfig,
  Task,
  TaskStatus,
} from "@hokimiyat/shared/types";

export const KANBAN_COLUMNS: TaskStatus[] = [
  "assigned",
  "in_progress",
  "blocker",
  "review",
  "done",
];

export const DEFAULT_VIEW_CONFIG: Required<KanbanViewConfig> = {
  filters: { priority: null, type: null, assignee_id: null, search: "" },
  visible_columns: KANBAN_COLUMNS,
  sort: "priority",
};

const P_ORDER: Record<string, number> = { high: 0, medium: 1, low: 2 };

export function normalizeViewConfig(
  c: KanbanViewConfig,
): Required<KanbanViewConfig> {
  return {
    filters: {
      priority: c.filters?.priority ?? null,
      type: c.filters?.type ?? null,
      assignee_id: c.filters?.assignee_id ?? null,
      search: c.filters?.search ?? "",
    },
    visible_columns:
      c.visible_columns && c.visible_columns.length > 0
        ? c.visible_columns
        : DEFAULT_VIEW_CONFIG.visible_columns,
    sort: c.sort ?? DEFAULT_VIEW_CONFIG.sort,
  };
}

export function viewConfigEqual(
  a: KanbanViewConfig,
  b: KanbanViewConfig,
): boolean {
  return (
    JSON.stringify(normalizeViewConfig(a)) ===
    JSON.stringify(normalizeViewConfig(b))
  );
}

export function applyFilters(tasks: Task[], config: KanbanViewConfig): Task[] {
  const f = config.filters ?? {};
  const search = f.search?.trim().toLowerCase() ?? "";
  return tasks.filter((t) => {
    if (f.priority && t.priority !== f.priority) return false;
    if (f.type && t.type !== f.type) return false;
    if (
      f.assignee_id &&
      !t.assignees.some((a) => a.user_id === f.assignee_id)
    ) {
      return false;
    }
    if (search) {
      const hay = `${t.title} ${t.description ?? ""}`.toLowerCase();
      if (!hay.includes(search)) return false;
    }
    return true;
  });
}

export function sortTasks(tasks: Task[], sort: KanbanSort): Task[] {
  return [...tasks].sort((a, b) => {
    if (sort === "priority") {
      if (P_ORDER[a.priority] !== P_ORDER[b.priority]) {
        return P_ORDER[a.priority] - P_ORDER[b.priority];
      }
      if (a.deadline && b.deadline) {
        return (
          new Date(a.deadline).getTime() - new Date(b.deadline).getTime()
        );
      }
      return 0;
    }
    if (sort === "deadline") {
      if (a.deadline && b.deadline) {
        return (
          new Date(a.deadline).getTime() - new Date(b.deadline).getTime()
        );
      }
      if (a.deadline) return -1;
      if (b.deadline) return 1;
      return 0;
    }
    return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
  });
}
