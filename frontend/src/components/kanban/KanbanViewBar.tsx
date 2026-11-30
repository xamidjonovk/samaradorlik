"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { savedViewsApi } from "@hokimiyat/shared/api";
import type { KanbanSort, KanbanViewConfig, SavedView, TaskPriority, TaskStatus, TaskType } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { MobileFilterBar } from "@/components/ui/mobile-filter-bar";

// TASK_FLOW.md §2.1 — main columns. Cancelled/locked/archived live in side
// views; "blocked" is a sub-state flag rendered as a chip.
const ALL_COLUMNS: { status: TaskStatus; label: string }[] = [
  { status: "assigned", label: "Yangi" },
  { status: "in_progress", label: "Jarayonda" },
  { status: "in_review", label: "Tekshirishda" },
  { status: "completed", label: "Bajarildi" },
];

const SORT_OPTIONS: { value: KanbanSort; label: string }[] = [
  { value: "priority", label: "Muhimlik" },
  { value: "deadline", label: "Muddat" },
  { value: "created_at", label: "Yaratilgan" },
];

const PRIORITY_OPTIONS: { value: TaskPriority | "__all"; label: string }[] = [
  { value: "__all", label: "Barcha muhimlik" },
  { value: "high", label: "Yuqori" },
  { value: "medium", label: "O'rta" },
  { value: "low", label: "Past" },
];

const TYPE_OPTIONS: { value: TaskType | "__all"; label: string }[] = [
  { value: "__all", label: "Barcha turlari" },
  { value: "simple", label: "Oddiy" },
  { value: "linked", label: "Bog'liq" },
  { value: "urgent", label: "Tezkor" },
  { value: "recurring", label: "Takrorlanuvchi" },
  { value: "team", label: "Jamoaviy" },
];

export const DEFAULT_VIEW_CONFIG: Required<KanbanViewConfig> = {
  filters: { priority: null, type: null, assignee_id: null, search: "" },
  visible_columns: ALL_COLUMNS.map((c) => c.status),
  sort: "priority",
};

function configEqual(a: KanbanViewConfig, b: KanbanViewConfig): boolean {
  return JSON.stringify(normalize(a)) === JSON.stringify(normalize(b));
}

function normalize(c: KanbanViewConfig): Required<KanbanViewConfig> {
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

interface Props {
  config: KanbanViewConfig;
  onConfigChange: (next: KanbanViewConfig) => void;
  activeViewId: string | null;
  onActiveViewChange: (id: string | null) => void;
}

export function KanbanViewBar({ config, onConfigChange, activeViewId, onActiveViewChange }: Props) {
  const qc = useQueryClient();
  const [saveOpen, setSaveOpen] = useState(false);
  const [saveName, setSaveName] = useState("");
  const [saveError, setSaveError] = useState<string | null>(null);

  const { data: views = [] } = useQuery({
    queryKey: ["saved-views", "kanban"],
    queryFn: () =>
      savedViewsApi.list("kanban").then((r) => r.data as SavedView[]),
  });

  const activeView = views.find((v) => v.id === activeViewId) ?? null;
  const normConfig = normalize(config);
  const isDirty = activeView ? !configEqual(normalize(activeView.config), normConfig) : false;

  const createMutation = useMutation({
    mutationFn: (name: string) =>
      savedViewsApi
        .create({ name, scope: "kanban", config: normConfig })
        .then((r) => r.data as SavedView),
    onSuccess: (v) => {
      qc.invalidateQueries({ queryKey: ["saved-views", "kanban"] });
      onActiveViewChange(v.id);
      setSaveOpen(false);
      setSaveName("");
      setSaveError(null);
    },
    onError: (err: unknown) => {
      const e = err as { response?: { status?: number; data?: { detail?: string } } };
      if (e.response?.status === 409) {
        setSaveError("Bu nomli ko'rinish mavjud");
      } else {
        setSaveError(e.response?.data?.detail ?? "Saqlashda xatolik");
      }
    },
  });

  const updateMutation = useMutation({
    mutationFn: () => {
      if (!activeView) throw new Error("No active view");
      return savedViewsApi
        .update(activeView.id, { config: normConfig })
        .then((r) => r.data as SavedView);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["saved-views", "kanban"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => savedViewsApi.remove(id),
    onSuccess: (_, id) => {
      qc.invalidateQueries({ queryKey: ["saved-views", "kanban"] });
      if (activeViewId === id) {
        onActiveViewChange(null);
        onConfigChange(DEFAULT_VIEW_CONFIG);
      }
    },
  });

  const applyView = (v: SavedView | null) => {
    if (!v) {
      onActiveViewChange(null);
      onConfigChange(DEFAULT_VIEW_CONFIG);
      return;
    }
    onActiveViewChange(v.id);
    onConfigChange(normalize(v.config));
  };

  const toggleColumn = (status: TaskStatus) => {
    const current = normConfig.visible_columns;
    const next = current.includes(status)
      ? current.filter((s) => s !== status)
      : [...current, status];
    if (next.length === 0) return;
    onConfigChange({ ...normConfig, visible_columns: next });
  };

  const resetFilters = () => onConfigChange(DEFAULT_VIEW_CONFIG);

  const activeFilterCount =
    (normConfig.filters.priority ? 1 : 0) +
    (normConfig.filters.type ? 1 : 0) +
    (normConfig.filters.search?.trim() ? 1 : 0);

  return (
    <div className="mb-3 flex flex-col gap-2">
      <MobileFilterBar activeCount={activeFilterCount}>
        {/* Saved view picker */}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="sm" className="gap-1 min-h-9">
              <MSIcon name="bookmark" className="h-4 w-4" />
              <span className="max-w-[160px] truncate">
                {activeView ? activeView.name : "Ko'rinish"}
                {isDirty ? " *" : ""}
              </span>
              <MSIcon name="expand_more" className="h-3 w-3 opacity-60" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start" className="w-64">
            <DropdownMenuLabel>Saqlangan ko'rinishlar</DropdownMenuLabel>
            <DropdownMenuItem onClick={() => applyView(null)}>
              <span className="flex-1">Standart</span>
              {activeView === null && <MSIcon name="check" className="h-4 w-4" />}
            </DropdownMenuItem>
            {views.length > 0 && <DropdownMenuSeparator />}
            {views.map((v) => (
              <DropdownMenuItem
                key={v.id}
                onSelect={(e) => {
                  e.preventDefault();
                  applyView(v);
                }}
                className="flex items-center gap-1"
              >
                <span className="flex-1 truncate">{v.name}</span>
                {activeView?.id === v.id && <MSIcon name="check" className="h-4 w-4" />}
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    deleteMutation.mutate(v.id);
                  }}
                  aria-label={`${v.name} o'chirish`}
                  className="p-1 rounded hover:bg-destructive/10 text-muted-foreground hover:text-destructive"
                >
                  <MSIcon name="delete" className="h-3.5 w-3.5" />
                </button>
              </DropdownMenuItem>
            ))}
            <DropdownMenuSeparator />
            <DropdownMenuItem
              onSelect={(e) => {
                e.preventDefault();
                setSaveName("");
                setSaveError(null);
                setSaveOpen(true);
              }}
            >
              <MSIcon name="save" className="h-4 w-4" />
              Joriy filtrlarni saqlash
            </DropdownMenuItem>
            {activeView && isDirty && (
              <DropdownMenuItem
                onSelect={(e) => {
                  e.preventDefault();
                  updateMutation.mutate();
                }}
              >
                <MSIcon name="check" className="h-4 w-4" />
                &quot;{activeView.name}&quot; yangilash
              </DropdownMenuItem>
            )}
          </DropdownMenuContent>
        </DropdownMenu>

        {/* Sort */}
        <Select
          value={normConfig.sort}
          onValueChange={(v) =>
            onConfigChange({ ...normConfig, sort: v as KanbanSort })
          }
        >
          <SelectTrigger className="w-auto min-w-[140px] h-9 text-sm">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {SORT_OPTIONS.map((o) => (
              <SelectItem key={o.value} value={o.value}>
                {o.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        {/* Priority */}
        <Select
          value={normConfig.filters.priority ?? "__all"}
          onValueChange={(v) =>
            onConfigChange({
              ...normConfig,
              filters: {
                ...normConfig.filters,
                priority: v === "__all" ? null : (v as TaskPriority),
              },
            })
          }
        >
          <SelectTrigger className="w-auto min-w-[140px] h-9 text-sm">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {PRIORITY_OPTIONS.map((o) => (
              <SelectItem key={o.value} value={o.value}>
                {o.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        {/* Type */}
        <Select
          value={normConfig.filters.type ?? "__all"}
          onValueChange={(v) =>
            onConfigChange({
              ...normConfig,
              filters: {
                ...normConfig.filters,
                type: v === "__all" ? null : (v as TaskType),
              },
            })
          }
        >
          <SelectTrigger className="w-auto min-w-[140px] h-9 text-sm">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {TYPE_OPTIONS.map((o) => (
              <SelectItem key={o.value} value={o.value}>
                {o.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        {/* Columns visibility */}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="sm" className="gap-1 min-h-9">
              <MSIcon name="view_column" className="h-4 w-4" />
              Ustunlar ({normConfig.visible_columns.length})
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start">
            <DropdownMenuLabel>Ko'rinadigan ustunlar</DropdownMenuLabel>
            {ALL_COLUMNS.map((c) => (
              <DropdownMenuCheckboxItem
                key={c.status}
                checked={normConfig.visible_columns.includes(c.status)}
                onSelect={(e) => e.preventDefault()}
                onCheckedChange={() => toggleColumn(c.status)}
              >
                {c.label}
              </DropdownMenuCheckboxItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>

        {/* Search */}
        <div className="relative flex-1 min-w-[160px] max-w-xs">
          <MSIcon name="search" className="absolute left-2 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            value={normConfig.filters.search ?? ""}
            onChange={(e) =>
              onConfigChange({
                ...normConfig,
                filters: { ...normConfig.filters, search: e.target.value },
              })
            }
            placeholder="Qidiruv..."
            className="pl-8 h-9 text-sm"
          />
        </div>

        {(normConfig.filters.priority ||
          normConfig.filters.type ||
          normConfig.filters.search) && (
          <Button
            variant="ghost"
            size="sm"
            onClick={resetFilters}
            className="h-9 px-2 gap-1"
          >
            <MSIcon name="close" className="h-4 w-4" />
            Tozalash
          </Button>
        )}
      </MobileFilterBar>

      <Dialog open={saveOpen} onOpenChange={setSaveOpen}>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>Ko'rinishni saqlash</DialogTitle>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="view-name">Nom</Label>
            <Input
              id="view-name"
              autoFocus
              value={saveName}
              onChange={(e) => {
                setSaveName(e.target.value);
                setSaveError(null);
              }}
              placeholder="Masalan: Shoshilinch ishlarim"
            />
            {saveError && <p className="text-sm text-destructive">{saveError}</p>}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setSaveOpen(false)}>
              Bekor qilish
            </Button>
            <Button
              loading={createMutation.isPending}
              disabled={!saveName.trim()}
              onClick={() => createMutation.mutate(saveName.trim())}
            >
              Saqlash
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
