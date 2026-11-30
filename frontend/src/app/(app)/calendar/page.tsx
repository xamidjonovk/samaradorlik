"use client";
import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { calendarApi, adminApi, tasksApi } from "@hokimiyat/shared/api";
import { useAuthStore } from "@/store/authStore";
import type { Holiday, Task, WorkConfig } from "@hokimiyat/shared/types";
import {
  DEFAULT_WORK_CONFIG,
  holidayFor,
  indexHolidays,
  isWorkDay,
  jsDayToBackend,
  ymd,
} from "@/lib/businessCalendar";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import { listMonth } from "@/lib/majlisApi";

interface TasksResponse {
  total: number;
  page: number;
  page_size: number;
  items: Task[];
}

const WEEKDAY_LABELS = ["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"]; // Mon..Sun

const DAY_NUM_TO_LABEL: Record<number, string> = {
  0: "Dushanba",
  1: "Seshanba",
  2: "Chorshanba",
  3: "Payshanba",
  4: "Juma",
  5: "Shanba",
  6: "Yakshanba",
};

function startOfMonth(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth(), 1);
}

function buildMonthGrid(anchor: Date): Date[] {
  // Grid starts Monday of week containing first-of-month; 6 weeks × 7.
  const first = startOfMonth(anchor);
  const startShift = jsDayToBackend(first.getDay()); // how many days back to reach Monday
  const start = new Date(first);
  start.setDate(first.getDate() - startShift);
  const cells: Date[] = [];
  for (let i = 0; i < 42; i++) {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    cells.push(d);
  }
  return cells;
}

function sameDay(a: Date, b: Date): boolean {
  return (
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate()
  );
}

export default function CalendarPage() {
  const qc = useQueryClient();
  const router = useRouter();
  const { user } = useAuthStore();
  const isAdmin = user?.role === "super_admin" || user?.role === "rahbar";

  const [anchor, setAnchor] = useState<Date>(() => startOfMonth(new Date()));
  const [holidayDialog, setHolidayDialog] = useState<{
    date: string;
    name: string;
    is_recurring: boolean;
    existing: Holiday | null;
  } | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);

  const userDeptId = user?.department_id;
  const { data: cfg } = useQuery({
    queryKey: ["calendar", "work-config", userDeptId ?? null],
    queryFn: () =>
      calendarApi.workConfig(userDeptId).then((r) => r.data as WorkConfig),
  });
  const workConfig = cfg ?? DEFAULT_WORK_CONFIG;

  const { data: holidays } = useQuery({
    queryKey: ["calendar", "holidays", userDeptId ?? null],
    queryFn: () =>
      calendarApi.holidays(userDeptId).then((r) => r.data as Holiday[]),
  });
  const holIdx = useMemo(() => indexHolidays(holidays ?? []), [holidays]);

  const monthStart = anchor;
  const monthEnd = new Date(anchor.getFullYear(), anchor.getMonth() + 1, 0, 23, 59, 59);

  const { data: tasksResp } = useQuery({
    queryKey: ["tasks", "calendar", monthStart.toISOString(), monthEnd.toISOString()],
    queryFn: () =>
      tasksApi
        .list({
          page: 1,
          page_size: 500,
          deadline_from: monthStart.toISOString(),
          deadline_to: monthEnd.toISOString(),
        })
        .then((r) => r.data as TasksResponse),
  });

  const tasksByDay = useMemo(() => {
    const m = new Map<string, Task[]>();
    for (const t of tasksResp?.items ?? []) {
      if (!t.deadline) continue;
      const key = ymd(new Date(t.deadline));
      const arr = m.get(key) ?? [];
      arr.push(t);
      m.set(key, arr);
    }
    return m;
  }, [tasksResp]);

  const { data: monthMeetings } = useQuery({
    queryKey: ["majlis", "month", anchor.getFullYear(), anchor.getMonth()],
    queryFn: () => listMonth(anchor.getFullYear(), anchor.getMonth() + 1),
    staleTime: 30_000,
  });
  const meetingsByDay = useMemo(
    () =>
      new Map(
        (monthMeetings ?? []).map((meeting) => [
          meeting.day,
          meeting.count + (meeting.closed_count ?? 0),
        ]),
      ),
    [monthMeetings],
  );

  const grid = useMemo(() => buildMonthGrid(anchor), [anchor]);

  const createHolidayMut = useMutation({
    mutationFn: (data: { holiday_date: string; name: string; is_recurring: boolean }) =>
      adminApi.createHoliday(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["calendar", "holidays"] });
      setHolidayDialog(null);
    },
  });

  const deleteHolidayMut = useMutation({
    mutationFn: (id: string) => adminApi.deleteHoliday(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["calendar", "holidays"] });
      setHolidayDialog(null);
    },
  });

  function openDay(d: Date) {
    if (!isAdmin) return;
    const existing = holidayFor(d, holIdx);
    setHolidayDialog({
      date: ymd(d),
      name: existing?.name ?? "",
      is_recurring: existing?.is_recurring ?? false,
      existing,
    });
  }

  const today = new Date();
  const monthLabel = anchor.toLocaleDateString("uz-UZ", { year: "numeric", month: "long" });

  return (
    <div className="p-4 sm:p-6 space-y-4">
      <div className="flex items-center gap-2">
        <div className="flex-1">
          <h1 className="text-xl sm:text-2xl font-bold">Kalendar</h1>
          <p className="text-xs text-muted-foreground">
            Dam olish kunlari deadline hisobidan chiqariladi
          </p>
        </div>
        <Button
          variant="outline"
          size="icon"
          onClick={() =>
            setAnchor(new Date(anchor.getFullYear(), anchor.getMonth() - 1, 1))
          }
          aria-label="Oldingi oy"
        >
          <MSIcon name="chevron_left" className="h-4 w-4" />
        </Button>
        <Button
          variant="outline"
          onClick={() => setAnchor(startOfMonth(new Date()))}
        >
          Bugun
        </Button>
        <Button
          variant="outline"
          size="icon"
          onClick={() =>
            setAnchor(new Date(anchor.getFullYear(), anchor.getMonth() + 1, 1))
          }
          aria-label="Keyingi oy"
        >
          <MSIcon name="chevron_right" className="h-4 w-4" />
        </Button>
        {isAdmin && (
          <Button
            variant="outline"
            size="icon"
            onClick={() => setSettingsOpen(true)}
            aria-label="Sozlamalar"
          >
            <MSIcon name="settings" className="h-4 w-4" />
          </Button>
        )}
      </div>

      <div className="flex items-center gap-3 text-xs">
        <span className="font-medium text-sm capitalize">{monthLabel}</span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block w-3 h-3 rounded-sm bg-rose-100 border border-rose-200" />
          Dam olish
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block w-3 h-3 rounded-sm bg-amber-100 border border-amber-200" />
          Bayram
        </span>
        {isAdmin && (
          <span className="text-muted-foreground ml-auto">
            Kunni bosing → bayram qo&apos;shish
          </span>
        )}
      </div>

      <Card className="overflow-hidden">
        <div className="grid grid-cols-7 bg-muted/50 text-xs font-semibold">
          {WEEKDAY_LABELS.map((w, i) => {
            const isRestCol = !workConfig.work_days.includes(i);
            return (
              <div
                key={w}
                className={cn(
                  "px-2 py-2 text-center border-r last:border-r-0",
                  isRestCol && "text-rose-700",
                )}
              >
                {w}
              </div>
            );
          })}
        </div>
        <div className="grid grid-cols-7">
          {grid.map((d, idx) => {
            const inMonth = d.getMonth() === anchor.getMonth();
            const isToday = sameDay(d, today);
            const holiday = holidayFor(d, holIdx);
            const isRest = !isWorkDay(d, workConfig, holIdx);
            const day = ymd(d);
            const dayTasks = tasksByDay.get(day) ?? [];
            const meetingCount = meetingsByDay.get(day) ?? 0;
            return (
              <div
                key={idx}
                className={cn(
                  "min-h-24 sm:min-h-28 border-r border-b last:border-r-0 p-1.5 text-left",
                  !inMonth && "bg-muted/20 text-muted-foreground/60",
                  isRest && inMonth && (holiday ? "bg-amber-50" : "bg-rose-50"),
                  isToday && "ring-2 ring-inset ring-primary",
                )}
              >
                <div className="flex items-start justify-between gap-1">
                  <button
                    type="button"
                    onClick={() => openDay(d)}
                    disabled={!isAdmin}
                    className={cn(
                      "text-xs font-semibold disabled:cursor-default",
                      isAdmin && "rounded px-0.5 hover:bg-muted/60",
                      isRest && inMonth && "text-rose-700",
                    )}
                  >
                    {d.getDate()}
                  </button>
                  {isRest && inMonth && (
                    <Badge
                      variant="secondary"
                      className={cn(
                        "h-4 px-1 text-[9px] font-medium",
                        holiday
                          ? "bg-amber-100 text-amber-800 hover:bg-amber-100"
                          : "bg-rose-100 text-rose-700 hover:bg-rose-100",
                      )}
                    >
                      Dam olish
                    </Badge>
                  )}
                </div>
                {holiday && inMonth && (
                  <p className="mt-0.5 text-[10px] text-amber-800 truncate">
                    {holiday.name}
                  </p>
                )}
                <div className="mt-1 flex flex-col items-start gap-0.5">
                  {inMonth && meetingCount > 0 && (
                    <button
                      type="button"
                      onClick={() => router.push(`/majlis?day=${day}`)}
                      className="max-w-full truncate rounded px-1 text-left text-[9px] font-medium text-violet-700 hover:bg-violet-100 hover:underline sm:text-[10px]"
                    >
                      <span className="sm:hidden">{meetingCount} majlis</span>
                      <span className="hidden sm:inline">{meetingCount} ta majlis</span>
                    </button>
                  )}
                  {inMonth && dayTasks.length > 0 && (
                    <button
                      type="button"
                      onClick={() =>
                        router.push(`/tasks?deadline_from=${day}&deadline_to=${day}`)
                      }
                      className="max-w-full truncate rounded px-1 text-left text-[9px] font-medium text-sky-700 hover:bg-sky-100 hover:underline sm:text-[10px]"
                    >
                      <span className="sm:hidden">{dayTasks.length} topshiriq</span>
                      <span className="hidden sm:inline">{dayTasks.length} ta topshiriq</span>
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </Card>

      <Dialog open={holidayDialog !== null} onOpenChange={(o) => !o && setHolidayDialog(null)}>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>
              {holidayDialog?.existing ? "Bayram kuni" : "Bayram qo'shish"}
            </DialogTitle>
          </DialogHeader>
          {holidayDialog && (
            <div className="space-y-3">
              <div className="space-y-1">
                <Label className="text-xs">Sana</Label>
                <Input value={holidayDialog.date} disabled />
              </div>
              <div className="space-y-1">
                <Label className="text-xs">Nomi</Label>
                <Input
                  value={holidayDialog.name}
                  disabled={!!holidayDialog.existing}
                  onChange={(e) =>
                    setHolidayDialog({ ...holidayDialog, name: e.target.value })
                  }
                  placeholder="Masalan: Mustaqillik kuni"
                />
              </div>
              <label className="flex items-center gap-2 text-xs">
                <input
                  type="checkbox"
                  checked={holidayDialog.is_recurring}
                  disabled={!!holidayDialog.existing}
                  onChange={(e) =>
                    setHolidayDialog({
                      ...holidayDialog,
                      is_recurring: e.target.checked,
                    })
                  }
                />
                Har yili takrorlansin
              </label>
            </div>
          )}
          <DialogFooter>
            {holidayDialog?.existing ? (
              <Button
                variant="destructive"
                onClick={() => deleteHolidayMut.mutate(holidayDialog.existing!.id)}
                loading={deleteHolidayMut.isPending}
              >
                <MSIcon name="delete" className="h-4 w-4 mr-1" />
                O&apos;chirish
              </Button>
            ) : (
              <>
                <Button variant="outline" onClick={() => setHolidayDialog(null)}>
                  Bekor qilish
                </Button>
                <Button
                  onClick={() => {
                    if (!holidayDialog || !holidayDialog.name.trim()) return;
                    createHolidayMut.mutate({
                      holiday_date: holidayDialog.date,
                      name: holidayDialog.name.trim(),
                      is_recurring: holidayDialog.is_recurring,
                    });
                  }}
                  loading={createHolidayMut.isPending}
                  disabled={!holidayDialog?.name.trim()}
                >
                  <MSIcon name="add" className="h-4 w-4 mr-1" />
                  Qo&apos;shish
                </Button>
              </>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {isAdmin && settingsOpen && (
        <WorkConfigDialog
          open={settingsOpen}
          onClose={() => setSettingsOpen(false)}
          current={workConfig}
          onSaved={() => {
            qc.invalidateQueries({ queryKey: ["calendar", "work-config"] });
            setSettingsOpen(false);
          }}
        />
      )}
    </div>
  );
}

function WorkConfigDialog({
  open,
  onClose,
  current,
  onSaved,
}: {
  open: boolean;
  onClose: () => void;
  current: WorkConfig;
  onSaved: () => void;
}) {
  const [form, setForm] = useState<WorkConfig>(current);
  const [error, setError] = useState<string | null>(null);

  const saveMut = useMutation({
    mutationFn: (data: WorkConfig) =>
      adminApi.updateSystemConfig({
        work_start_hour: data.work_start_hour,
        work_end_hour: data.work_end_hour,
        work_days: data.work_days,
        timezone: data.timezone,
      }),
    onSuccess: () => {
      setError(null);
      onSaved();
    },
    onError: (err: unknown) => {
      const detail =
        (err as { response?: { data?: { detail?: string } } }).response?.data?.detail ??
        "Xatolik";
      setError(typeof detail === "string" ? detail : JSON.stringify(detail));
    },
  });

  function toggleDay(d: number) {
    const next = form.work_days.includes(d)
      ? form.work_days.filter((x) => x !== d)
      : [...form.work_days, d].sort((a, b) => a - b);
    setForm({ ...form, work_days: next });
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!o) onClose();
        else setForm(current);
      }}
    >
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>Ish jadvali sozlamalari</DialogTitle>
        </DialogHeader>
        <div className="space-y-3">
          <div>
            <Label className="text-xs mb-1.5 block">Ish kunlari</Label>
            <div className="flex gap-1 flex-wrap">
              {[0, 1, 2, 3, 4, 5, 6].map((d) => {
                const on = form.work_days.includes(d);
                return (
                  <Button
                    key={d}
                    type="button"
                    variant={on ? "default" : "outline"}
                    size="sm"
                    onClick={() => toggleDay(d)}
                  >
                    {DAY_NUM_TO_LABEL[d].slice(0, 2)}
                  </Button>
                );
              })}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label className="text-xs">Ish boshlanishi</Label>
              <Input
                type="number"
                min={0}
                max={23}
                value={form.work_start_hour}
                onChange={(e) =>
                  setForm({ ...form, work_start_hour: parseInt(e.target.value || "0", 10) })
                }
              />
            </div>
            <div className="space-y-1">
              <Label className="text-xs">Ish tugashi</Label>
              <Input
                type="number"
                min={1}
                max={24}
                value={form.work_end_hour}
                onChange={(e) =>
                  setForm({ ...form, work_end_hour: parseInt(e.target.value || "1", 10) })
                }
              />
            </div>
          </div>
          <div className="space-y-1">
            <Label className="text-xs">Vaqt zonasi</Label>
            <Input
              value={form.timezone}
              onChange={(e) => setForm({ ...form, timezone: e.target.value })}
            />
          </div>
          {error && (
            <p className="text-xs text-destructive bg-destructive/10 rounded p-2">{error}</p>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Bekor qilish
          </Button>
          <Button onClick={() => saveMut.mutate(form)} loading={saveMut.isPending}>
            Saqlash
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
