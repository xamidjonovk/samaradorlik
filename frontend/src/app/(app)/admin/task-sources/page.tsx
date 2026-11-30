"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  DndContext,
  KeyboardSensor,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  arrayMove,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { MSIcon } from "@/components/ui/ms-icon";
import { taskSourcesApi } from "@hokimiyat/shared/api";
import type { TaskSource } from "@hokimiyat/shared/types";

import { useHasPermission } from "@/hooks/use-permissions";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";

function errorDetail(e: unknown): string {
  return (
    (e as { response?: { data?: { detail?: string } } })?.response?.data
      ?.detail ?? "Xatolik yuz berdi"
  );
}

export default function AdminTaskSourcesPage() {
  const isAdmin = useHasPermission("admin:settings");

  const qc = useQueryClient();
  const [createOpen, setCreateOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<TaskSource | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<TaskSource | null>(null);

  const { data: sources, isLoading } = useQuery({
    queryKey: ["task-sources", "with-counts"],
    queryFn: () => taskSourcesApi.list(true).then((r) => r.data as TaskSource[]),
  });

  const refetch = () => qc.invalidateQueries({ queryKey: ["task-sources"] });

  // Local copy so the row follows the pointer immediately; the server write is
  // fire-and-reconcile. On failure we drop back to the server's order rather
  // than leaving the admin looking at an order that was never saved.
  const [order, setOrder] = useState<TaskSource[] | null>(null);
  const rows = order ?? sources ?? [];
  useEffect(() => setOrder(null), [sources]);

  const reorder = useMutation({
    mutationFn: (ids: string[]) => taskSourcesApi.reorder(ids),
    onSuccess: () => {
      // The dashboard table reads the same order — drop its cache too.
      qc.invalidateQueries({ queryKey: ["task-sources"] });
      qc.invalidateQueries({ queryKey: ["tasks", "source-stats"] });
    },
    onError: () => setOrder(null),
  });

  const sensors = useSensors(
    // 6px activation distance: without it, a plain click on the row menu is
    // swallowed as a drag start.
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    }),
  );

  const onDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const from = rows.findIndex((s) => s.id === active.id);
    const to = rows.findIndex((s) => s.id === over.id);
    if (from < 0 || to < 0) return;
    const next = arrayMove(rows, from, to);
    setOrder(next);
    reorder.mutate(next.map((s) => s.id));
  };

  if (!isAdmin) {
    return (
      <div className="p-6">
        <p className="text-sm text-muted-foreground">
          Faqat super admin uchun.
        </p>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6 space-y-4 max-w-3xl">
      <div className="flex items-center gap-2 flex-wrap">
        <Link href="/admin">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <MSIcon name="arrow_back" className="h-4 w-4" />
          </Button>
        </Link>
        <div className="flex-1 min-w-0">
          <h1 className="text-xl sm:text-2xl font-bold">Topshiriq manbalari</h1>
          <p className="text-xs text-muted-foreground">
            Topshiriq yaratishda tanlanadigan manba nomlari · tartibni
            o&apos;zgartirish uchun ushlab suring
          </p>
        </div>
        <Button onClick={() => setCreateOpen(true)}>
          <MSIcon name="add" className="h-4 w-4 mr-1" />
          Yangi manba
        </Button>
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <Card className="p-8 text-center">
          <MSIcon
            name="source"
            className="h-8 w-8 mx-auto text-muted-foreground mb-2"
          />
          <p className="text-sm text-muted-foreground mb-3">
            Hali manba qo&apos;shilmagan
          </p>
          <Button onClick={() => setCreateOpen(true)}>
            <MSIcon name="add" className="h-4 w-4 mr-1" />
            Yangi manba
          </Button>
        </Card>
      ) : (
        <Card className="overflow-hidden">
          <DndContext
            sensors={sensors}
            collisionDetection={closestCenter}
            onDragEnd={onDragEnd}
          >
            <SortableContext
              items={rows.map((s) => s.id)}
              strategy={verticalListSortingStrategy}
            >
              <div className="divide-y">
                {rows.map((s, i) => (
                  <SortableSourceRow
                    key={s.id}
                    source={s}
                    position={i + 1}
                    onEdit={() => setEditTarget(s)}
                    onDelete={() => setDeleteTarget(s)}
                  />
                ))}
              </div>
            </SortableContext>
          </DndContext>
        </Card>
      )}

      {reorder.isError && (
        <p className="text-xs text-red-600">
          Tartibni saqlab bo&apos;lmadi — qayta urinib ko&apos;ring.
        </p>
      )}

      <CreateTaskSourceDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        onCreated={refetch}
      />

      <EditTaskSourceDialog
        target={editTarget}
        onClose={() => setEditTarget(null)}
        onUpdated={refetch}
      />

      <DeleteTaskSourceDialog
        target={deleteTarget}
        onClose={() => setDeleteTarget(null)}
        onDeleted={refetch}
      />
    </div>
  );
}

/**
 * One draggable source row.
 *
 * The drag listeners live on the handle only, not the whole row — attaching
 * them to the row would make the "…" menu unclickable on touch.
 */
function SortableSourceRow({
  source,
  position,
  onEdit,
  onDelete,
}: {
  source: TaskSource;
  position: number;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id: source.id });

  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={`p-3 flex items-center gap-2 bg-card hover:bg-muted/30 ${
        isDragging ? "relative z-10 shadow-lg opacity-90" : ""
      }`}
    >
      <button
        type="button"
        aria-label="Tartibni o'zgartirish"
        className="shrink-0 cursor-grab active:cursor-grabbing text-muted-foreground hover:text-foreground touch-none"
        {...attributes}
        {...listeners}
      >
        <MSIcon name="drag_indicator" className="h-4 w-4" />
      </button>
      <span className="shrink-0 w-5 text-center text-[11px] font-semibold text-muted-foreground tabular-nums">
        {position}
      </span>
      <MSIcon
        name="source"
        className="h-4 w-4 text-muted-foreground shrink-0"
      />
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <p className="font-medium text-sm break-words">{source.name}</p>
          {(source.task_count ?? 0) > 0 && (
            <Badge variant="outline" className="text-[10px]">
              {source.task_count} topshiriq
            </Badge>
          )}
        </div>
      </div>
      <TaskSourceRowMenu onEdit={onEdit} onDelete={onDelete} />
    </div>
  );
}

function TaskSourceRowMenu({
  onEdit,
  onDelete,
}: {
  onEdit: () => void;
  onDelete: () => void;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon">
          <MSIcon name="more_horiz" className="h-4 w-4" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-44">
        <DropdownMenuItem onClick={onEdit}>
          <MSIcon name="edit" className="h-4 w-4 mr-2" />
          Tahrirlash
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          onClick={onDelete}
          className="text-red-600 focus:text-red-600"
        >
          <MSIcon name="delete" className="h-4 w-4 mr-2" />
          O&apos;chirish
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function CreateTaskSourceDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  onCreated: () => void;
}) {
  const [name, setName] = useState("");
  const [err, setErr] = useState<string | null>(null);

  const reset = () => {
    setName("");
    setErr(null);
  };

  const create = useMutation({
    mutationFn: () => taskSourcesApi.create({ name: name.trim() }),
    onSuccess: () => {
      onCreated();
      reset();
      onOpenChange(false);
    },
    onError: (e: unknown) => setErr(errorDetail(e)),
  });

  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        onOpenChange(v);
        if (!v) reset();
        else setErr(null);
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Yangi manba</DialogTitle>
          <DialogDescription>
            Manba nomi topshiriq yaratish formasidagi ro&apos;yxatda va
            topshiriq ticketida ko&apos;rinadi.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1">
            <Label>Nomi</Label>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="masalan: Fuqaro murojaati"
            />
          </div>
          {err && <p className="text-xs text-red-600">{err}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Bekor qilish
          </Button>
          <Button
            loading={create.isPending}
            disabled={!name.trim()}
            onClick={() => create.mutate()}
          >
            {create.isPending ? "Yaratilmoqda…" : "Yaratish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function EditTaskSourceDialog({
  target,
  onClose,
  onUpdated,
}: {
  target: TaskSource | null;
  onClose: () => void;
  onUpdated: () => void;
}) {
  const [name, setName] = useState("");
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (target) {
      setName(target.name);
      setErr(null);
    }
  }, [target]);

  const update = useMutation({
    mutationFn: () => taskSourcesApi.update(target!.id, { name: name.trim() }),
    onSuccess: () => {
      onUpdated();
      onClose();
    },
    onError: (e: unknown) => setErr(errorDetail(e)),
  });

  return (
    <Dialog
      open={!!target}
      onOpenChange={(v) => {
        if (!v) {
          onClose();
          setErr(null);
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Manbani tahrirlash</DialogTitle>
          <DialogDescription>
            Nom o&apos;zgarishi shu manbani ishlatgan barcha topshiriqlarda
            aks etadi.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1">
            <Label>Nomi</Label>
            <Input value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          {err && <p className="text-xs text-red-600">{err}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Bekor qilish
          </Button>
          <Button
            loading={update.isPending}
            disabled={!name.trim()}
            onClick={() => update.mutate()}
          >
            {update.isPending ? "Saqlanmoqda…" : "Saqlash"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function DeleteTaskSourceDialog({
  target,
  onClose,
  onDeleted,
}: {
  target: TaskSource | null;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const [err, setErr] = useState<string | null>(null);

  const remove = useMutation({
    mutationFn: () => taskSourcesApi.remove(target!.id),
    onSuccess: () => {
      onDeleted();
      onClose();
      setErr(null);
    },
    onError: (e: unknown) => setErr(errorDetail(e)),
  });

  return (
    <Dialog
      open={!!target}
      onOpenChange={(v) => {
        if (!v) {
          onClose();
          setErr(null);
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Manbani o&apos;chirish</DialogTitle>
          <DialogDescription>
            <span className="font-medium">{target?.name}</span> o&apos;chiriladi.
            Biror topshiriqda ishlatilgan bo&apos;lsa, oldin ularni
            o&apos;zgartiring.
          </DialogDescription>
        </DialogHeader>
        {err && <p className="text-xs text-red-600">{err}</p>}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Bekor qilish
          </Button>
          <Button
            variant="destructive"
            loading={remove.isPending}
            onClick={() => remove.mutate()}
          >
            {remove.isPending ? "O'chirilmoqda…" : "O'chirish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
