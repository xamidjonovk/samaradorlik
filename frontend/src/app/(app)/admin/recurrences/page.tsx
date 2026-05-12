"use client";
import { useMemo, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { MSIcon } from "@/components/ui/ms-icon";
import { recurrencesApi, tasksApi } from "@hokimiyat/shared/api";
import type { Task, TaskRecurrence } from "@hokimiyat/shared/types";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

interface TasksResponse {
  total: number;
  page: number;
  page_size: number;
  items: Task[];
}

const PRESETS: { label: string; cron: string }[] = [
  { label: "Har kuni 09:00", cron: "0 9 * * *" },
  { label: "Har dushanba 09:00", cron: "0 9 * * 1" },
  { label: "Oyning 1-kuni 09:00", cron: "0 9 1 * *" },
  { label: "Har soat", cron: "0 * * * *" },
];

interface FormState {
  id?: string;
  name: string;
  description: string;
  cron_expr: string;
  timezone: string;
  template_task_id: string;
  deadline_offset_hours: number;
  active: boolean;
}

const EMPTY_FORM: FormState = {
  name: "",
  description: "",
  cron_expr: "0 9 * * *",
  timezone: "Asia/Tashkent",
  template_task_id: "",
  deadline_offset_hours: 24,
  active: true,
};

export default function RecurrencesPage() {
  const qc = useQueryClient();
  const [editing, setEditing] = useState<FormState | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { data: recurrences, isLoading } = useQuery({
    queryKey: ["recurrences"],
    queryFn: () => recurrencesApi.list().then((r) => r.data as TaskRecurrence[]),
  });

  const { data: tasksResp } = useQuery({
    queryKey: ["tasks", "for-recurrence"],
    queryFn: () =>
      tasksApi
        .list({ page: 1, page_size: 200 })
        .then((r) => r.data as TasksResponse),
  });

  const taskMap = useMemo(() => {
    const m = new Map<string, Task>();
    (tasksResp?.items ?? []).forEach((t) => m.set(t.id, t));
    return m;
  }, [tasksResp]);

  const createMut = useMutation({
    mutationFn: (data: FormState) =>
      recurrencesApi.create({
        name: data.name,
        description: data.description || undefined,
        cron_expr: data.cron_expr,
        timezone: data.timezone,
        template_task_id: data.template_task_id,
        deadline_offset_hours: data.deadline_offset_hours,
        active: data.active,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["recurrences"] });
      setEditing(null);
      setError(null);
    },
    onError: (err: unknown) => {
      const detail =
        (err as { response?: { data?: { detail?: string } } }).response?.data
          ?.detail ?? "Xatolik";
      setError(typeof detail === "string" ? detail : JSON.stringify(detail));
    },
  });

  const updateMut = useMutation({
    mutationFn: ({ id, data }: { id: string; data: Partial<FormState> }) =>
      recurrencesApi.update(id, {
        name: data.name,
        description: data.description,
        cron_expr: data.cron_expr,
        timezone: data.timezone,
        deadline_offset_hours: data.deadline_offset_hours,
        active: data.active,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["recurrences"] });
      setEditing(null);
      setError(null);
    },
    onError: (err: unknown) => {
      const detail =
        (err as { response?: { data?: { detail?: string } } }).response?.data
          ?.detail ?? "Xatolik";
      setError(typeof detail === "string" ? detail : JSON.stringify(detail));
    },
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => recurrencesApi.remove(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["recurrences"] }),
  });

  const runMut = useMutation({
    mutationFn: (id: string) => recurrencesApi.runNow(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["recurrences"] }),
  });

  function submit() {
    if (!editing) return;
    if (!editing.name.trim()) {
      setError("Nom kiritilishi shart");
      return;
    }
    if (!editing.template_task_id) {
      setError("Shablon topshiriq tanlang");
      return;
    }
    if (editing.id) {
      updateMut.mutate({ id: editing.id, data: editing });
    } else {
      createMut.mutate(editing);
    }
  }

  return (
    <div className="p-4 sm:p-6 space-y-4">
      <div className="flex items-center gap-2">
        <Link href="/admin">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <MSIcon name="arrow_back" className="h-4 w-4" />
          </Button>
        </Link>
        <div className="flex-1">
          <h1 className="text-xl sm:text-2xl font-bold">Takrorlanuvchi topshiriqlar</h1>
          <p className="text-xs text-muted-foreground">
            Cron jadvali bo&apos;yicha avtomatik yaratiladigan topshiriqlar (TZ §4)
          </p>
        </div>
        <Button
          onClick={() => {
            setEditing({ ...EMPTY_FORM });
            setError(null);
          }}
          className="min-h-11"
        >
          <MSIcon name="add" className="h-4 w-4 mr-1" />
          Yangi
        </Button>
      </div>

      <Card className="overflow-hidden">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Nom</TableHead>
              <TableHead>Cron</TableHead>
              <TableHead>Shablon</TableHead>
              <TableHead>Holat</TableHead>
              <TableHead>Keyingi</TableHead>
              <TableHead>Oxirgi</TableHead>
              <TableHead className="text-right">Amallar</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              Array.from({ length: 4 }).map((_, i) => (
                <TableRow key={i}>
                  {Array.from({ length: 7 }).map((__, j) => (
                    <TableCell key={j}>
                      <Skeleton className="h-4 w-full" />
                    </TableCell>
                  ))}
                </TableRow>
              ))
            ) : (recurrences ?? []).length === 0 ? (
              <TableRow>
                <TableCell colSpan={7} className="text-center text-sm text-muted-foreground py-10">
                  Hozircha takrorlanuvchi topshiriqlar yo&apos;q
                </TableCell>
              </TableRow>
            ) : (
              (recurrences ?? []).map((r) => {
                const tpl = taskMap.get(r.template_task_id);
                return (
                  <TableRow key={r.id}>
                    <TableCell className="font-medium">{r.name}</TableCell>
                    <TableCell className="font-mono text-xs">{r.cron_expr}</TableCell>
                    <TableCell className="max-w-[260px] truncate text-xs">
                      {tpl ? tpl.title : r.template_task_id}
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant="secondary"
                        className={
                          r.active
                            ? "bg-emerald-100 text-emerald-700 hover:bg-emerald-100"
                            : "bg-slate-100 text-slate-600 hover:bg-slate-100"
                        }
                      >
                        {r.active ? "Faol" : "O'chirilgan"}
                      </Badge>
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      {r.next_run_at
                        ? new Date(r.next_run_at).toLocaleString("uz-UZ", {
                            day: "numeric",
                            month: "short",
                            hour: "2-digit",
                            minute: "2-digit",
                          })
                        : "—"}
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      {r.last_run_at
                        ? new Date(r.last_run_at).toLocaleString("uz-UZ", {
                            day: "numeric",
                            month: "short",
                            hour: "2-digit",
                            minute: "2-digit",
                          })
                        : "—"}
                    </TableCell>
                    <TableCell className="text-right">
                      <div className="inline-flex gap-1">
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label="Hozir bajarish"
                          disabled={runMut.isPending}
                          onClick={() => runMut.mutate(r.id)}
                        >
                          <MSIcon name="play_arrow" className="h-4 w-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label="Tahrirlash"
                          onClick={() => {
                            setEditing({
                              id: r.id,
                              name: r.name,
                              description: r.description ?? "",
                              cron_expr: r.cron_expr,
                              timezone: r.timezone,
                              template_task_id: r.template_task_id,
                              deadline_offset_hours: r.deadline_offset_hours,
                              active: r.active,
                            });
                            setError(null);
                          }}
                        >
                          <MSIcon name="edit" className="h-4 w-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label="O'chirish"
                          onClick={() => {
                            if (confirm(`"${r.name}" o'chirilsinmi?`)) {
                              deleteMut.mutate(r.id);
                            }
                          }}
                        >
                          <MSIcon name="delete" className="h-4 w-4 text-destructive" />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                );
              })
            )}
          </TableBody>
        </Table>
      </Card>

      <Dialog open={editing !== null} onOpenChange={(o) => !o && setEditing(null)}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>
              {editing?.id ? "Tahrirlash" : "Yangi takrorlanuvchi topshiriq"}
            </DialogTitle>
          </DialogHeader>
          {editing && (
            <div className="space-y-3">
              <div className="space-y-1.5">
                <Label className="text-xs">Nom</Label>
                <Input
                  value={editing.name}
                  onChange={(e) => setEditing({ ...editing, name: e.target.value })}
                  placeholder="Masalan: Haftalik hisobot"
                />
              </div>

              <div className="space-y-1.5">
                <Label className="text-xs">Tavsif</Label>
                <Textarea
                  rows={2}
                  value={editing.description}
                  onChange={(e) =>
                    setEditing({ ...editing, description: e.target.value })
                  }
                />
              </div>

              <div className="space-y-1.5">
                <Label className="text-xs">Shablon topshiriq</Label>
                <Select
                  value={editing.template_task_id || undefined}
                  onValueChange={(v) =>
                    setEditing({ ...editing, template_task_id: v })
                  }
                  disabled={!!editing.id}
                >
                  <SelectTrigger>
                    <SelectValue placeholder="Tanlang" />
                  </SelectTrigger>
                  <SelectContent>
                    {(tasksResp?.items ?? []).map((t) => (
                      <SelectItem key={t.id} value={t.id}>
                        {t.title}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                {editing.id && (
                  <p className="text-[10px] text-muted-foreground">
                    Shablonni o&apos;zgartirish uchun yangi yarating
                  </p>
                )}
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label className="text-xs">Cron</Label>
                  <Input
                    className="font-mono"
                    value={editing.cron_expr}
                    onChange={(e) =>
                      setEditing({ ...editing, cron_expr: e.target.value })
                    }
                    placeholder="0 9 * * *"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label className="text-xs">Vaqt zonasi</Label>
                  <Input
                    value={editing.timezone}
                    onChange={(e) =>
                      setEditing({ ...editing, timezone: e.target.value })
                    }
                  />
                </div>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {PRESETS.map((p) => (
                  <Button
                    key={p.cron}
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setEditing({ ...editing, cron_expr: p.cron })}
                  >
                    {p.label}
                  </Button>
                ))}
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label className="text-xs">Deadline (soat)</Label>
                  <Input
                    type="number"
                    min={1}
                    value={editing.deadline_offset_hours}
                    onChange={(e) =>
                      setEditing({
                        ...editing,
                        deadline_offset_hours: Math.max(
                          1,
                          parseInt(e.target.value || "1", 10),
                        ),
                      })
                    }
                  />
                </div>
                <div className="space-y-1.5">
                  <Label className="text-xs">Holat</Label>
                  <Select
                    value={editing.active ? "1" : "0"}
                    onValueChange={(v) =>
                      setEditing({ ...editing, active: v === "1" })
                    }
                  >
                    <SelectTrigger>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="1">Faol</SelectItem>
                      <SelectItem value="0">O&apos;chirilgan</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>

              {error && (
                <p className="text-xs text-destructive bg-destructive/10 rounded p-2">
                  {error}
                </p>
              )}
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setEditing(null)}>
              Bekor qilish
            </Button>
            <Button
              onClick={submit}
              disabled={createMut.isPending || updateMut.isPending}
            >
              Saqlash
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
