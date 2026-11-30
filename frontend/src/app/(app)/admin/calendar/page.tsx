"use client";
import { useEffect, useMemo, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { MSIcon } from "@/components/ui/ms-icon";
import { adminApi, calendarApi, departmentsApi } from "@hokimiyat/shared/api";
import type {
  Department,
  DepartmentHolidayOverride,
  DepartmentWorkConfigOverride,
  DeptHolidayOverrideKind,
  Holiday,
  WorkConfig,
} from "@hokimiyat/shared/types";
import { useAuthStore } from "@/store/authStore";
import { useHasPermission } from "@/hooks/use-permissions";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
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
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";

interface DeptTree extends Department {
  children: DeptTree[];
  member_count?: number;
}

const DAY_LABELS_SHORT = ["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"];

function flattenTree(nodes: DeptTree[], depth = 0): Array<DeptTree & { depth: number }> {
  const out: Array<DeptTree & { depth: number }> = [];
  for (const n of nodes) {
    out.push({ ...n, depth });
    if (n.children?.length) out.push(...flattenTree(n.children, depth + 1));
  }
  return out;
}

function buildIndex(depts: Department[]): Map<string, Department> {
  const m = new Map<string, Department>();
  for (const d of depts) m.set(d.id, d);
  return m;
}

function ancestryPath(
  deptId: string,
  index: Map<string, Department>,
): Department[] {
  const chain: Department[] = [];
  let cur = index.get(deptId);
  while (cur) {
    chain.push(cur);
    cur = cur.parent_id ? index.get(cur.parent_id) : undefined;
  }
  return chain;
}

export default function AdminCalendarPage() {
  const { user: _user } = useAuthStore();
  const isAdmin = useHasPermission("admin:departments");

  const [deptId, setDeptId] = useState<string | null>(null);

  if (!isAdmin) {
    return (
      <div className="p-6">
        <p className="text-sm text-muted-foreground">
          Ruxsat yo&apos;q.
        </p>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6 space-y-4 max-w-5xl">
      <div className="flex items-center gap-2">
        <Link href="/admin">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <MSIcon name="arrow_back" className="h-4 w-4" />
          </Button>
        </Link>
        <div>
          <h1 className="text-xl sm:text-2xl font-bold">
            Bo&apos;lim kalendari
          </h1>
          <p className="text-xs text-muted-foreground">
            Har bir bo&apos;lim uchun ish jadvalini va bayram kunlarini
            boshqarish. Bo&apos;sh qoldirilgan qiymatlar — ota bo&apos;limdan /
            umumiy sozlamalardan meros olinadi.
          </p>
        </div>
      </div>

      <DeptPicker value={deptId} onChange={setDeptId} />

      {deptId && <DeptEditor deptId={deptId} />}
    </div>
  );
}

function DeptPicker({
  value,
  onChange,
}: {
  value: string | null;
  onChange: (id: string | null) => void;
}) {
  const { data: tree, isLoading } = useQuery({
    queryKey: ["departments", "tree"],
    queryFn: () => departmentsApi.tree().then((r) => r.data as DeptTree[]),
  });

  const flat = useMemo(() => flattenTree(tree ?? []), [tree]);

  return (
    <Card className="p-3 space-y-2">
      <Label className="text-xs">Bo&apos;lim</Label>
      <Select
        value={value ?? ""}
        onValueChange={(v) => onChange(v || null)}
        disabled={isLoading || flat.length === 0}
      >
        <SelectTrigger>
          <SelectValue
            placeholder={
              isLoading ? "Yuklanmoqda…" : "Bo'limni tanlang"
            }
          />
        </SelectTrigger>
        <SelectContent>
          {flat.map((d) => (
            <SelectItem key={d.id} value={d.id}>
              {"  ".repeat(d.depth)}
              {d.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </Card>
  );
}

function DeptEditor({ deptId }: { deptId: string }) {
  const qc = useQueryClient();

  const { data: depts } = useQuery({
    queryKey: ["departments", "list"],
    queryFn: () =>
      departmentsApi.list().then((r) => r.data as Department[]),
  });
  const deptIndex = useMemo(() => buildIndex(depts ?? []), [depts]);
  const chain = useMemo(
    () => ancestryPath(deptId, deptIndex),
    [deptId, deptIndex],
  );
  const self = chain[0];
  const parent = chain[1] ?? null;

  // Effective (with inheritance applied by backend)
  const { data: effective } = useQuery({
    queryKey: ["calendar", "work-config", deptId],
    queryFn: () =>
      calendarApi.workConfig(deptId).then((r) => r.data as WorkConfig),
  });

  // Parent's effective (for "inherits from <parent>" preview)
  const { data: parentEffective } = useQuery({
    queryKey: ["calendar", "work-config", parent?.id ?? "__root__"],
    queryFn: () =>
      parent
        ? calendarApi.workConfig(parent.id).then((r) => r.data as WorkConfig)
        : calendarApi.workConfig().then((r) => r.data as WorkConfig),
    enabled: !!self,
  });

  // Raw override (nulls = inherit)
  const { data: override, isLoading: overrideLoading } = useQuery({
    queryKey: ["admin", "dept-work-config", deptId],
    queryFn: () =>
      adminApi
        .getDepartmentWorkConfig(deptId)
        .then((r) => r.data as DepartmentWorkConfigOverride),
  });

  // Department's own holiday overrides
  const { data: deptHolidays } = useQuery({
    queryKey: ["admin", "dept-holidays", deptId],
    queryFn: () =>
      adminApi
        .listDepartmentHolidays(deptId)
        .then((r) => r.data as DepartmentHolidayOverride[]),
  });

  // Global holidays (inherited) — for reference table
  const { data: globalHolidays } = useQuery({
    queryKey: ["admin", "holidays"],
    queryFn: () =>
      adminApi.listHolidays().then((r) => r.data as Holiday[]),
  });

  return (
    <div className="space-y-4">
      {parent && (
        <p className="text-xs text-muted-foreground">
          Ota bo&apos;lim:{" "}
          <span className="font-medium text-foreground">{parent.name}</span>.
          Bo&apos;sh qiymatlar undan meros olinadi.
        </p>
      )}

      <WorkConfigCard
        deptId={deptId}
        override={override ?? null}
        effective={effective ?? null}
        parentEffective={parentEffective ?? null}
        loading={overrideLoading}
        onSaved={() => {
          qc.invalidateQueries({ queryKey: ["admin", "dept-work-config", deptId] });
          qc.invalidateQueries({ queryKey: ["calendar", "work-config", deptId] });
        }}
      />

      <HolidaysCard
        deptId={deptId}
        deptHolidays={deptHolidays ?? []}
        globalHolidays={globalHolidays ?? []}
        onChanged={() => {
          qc.invalidateQueries({ queryKey: ["admin", "dept-holidays", deptId] });
          qc.invalidateQueries({ queryKey: ["calendar", "holidays", deptId] });
        }}
      />
    </div>
  );
}

interface Draft {
  work_start_hour: string; // "" = inherit
  work_end_hour: string;
  work_days: number[] | null; // null = inherit
  timezone: string; // "" = inherit
}

function overrideToDraft(ov: DepartmentWorkConfigOverride | null): Draft {
  return {
    work_start_hour:
      ov?.work_start_hour === null || ov?.work_start_hour === undefined
        ? ""
        : String(ov.work_start_hour),
    work_end_hour:
      ov?.work_end_hour === null || ov?.work_end_hour === undefined
        ? ""
        : String(ov.work_end_hour),
    work_days: ov?.work_days ?? null,
    timezone: ov?.timezone ?? "",
  };
}

function draftDiffers(
  d: Draft,
  ov: DepartmentWorkConfigOverride | null,
): boolean {
  const startOv = ov?.work_start_hour ?? null;
  const endOv = ov?.work_end_hour ?? null;
  const daysOv = ov?.work_days ?? null;
  const tzOv = ov?.timezone ?? null;
  const startD = d.work_start_hour === "" ? null : Number(d.work_start_hour);
  const endD = d.work_end_hour === "" ? null : Number(d.work_end_hour);
  const tzD = d.timezone === "" ? null : d.timezone;
  const daysEq =
    (daysOv === null && d.work_days === null) ||
    (daysOv !== null &&
      d.work_days !== null &&
      daysOv.length === d.work_days.length &&
      daysOv.every((x, i) => x === d.work_days![i]));
  return !(startD === startOv && endD === endOv && daysEq && tzD === tzOv);
}

function WorkConfigCard({
  deptId,
  override,
  effective,
  parentEffective,
  loading,
  onSaved,
}: {
  deptId: string;
  override: DepartmentWorkConfigOverride | null;
  effective: WorkConfig | null;
  parentEffective: WorkConfig | null;
  loading: boolean;
  onSaved: () => void;
}) {
  const [draft, setDraft] = useState<Draft>(() => overrideToDraft(override));
  const [error, setError] = useState<string | null>(null);
  const [savedTick, setSavedTick] = useState(0);

  useEffect(() => {
    setDraft(overrideToDraft(override));
  }, [override]);

  const dirty = draftDiffers(draft, override);

  const saveMut = useMutation({
    mutationFn: () => {
      const body: {
        work_start_hour: number | null;
        work_end_hour: number | null;
        work_days: number[] | null;
        timezone: string | null;
      } = {
        work_start_hour:
          draft.work_start_hour === "" ? null : Number(draft.work_start_hour),
        work_end_hour:
          draft.work_end_hour === "" ? null : Number(draft.work_end_hour),
        work_days: draft.work_days,
        timezone: draft.timezone === "" ? null : draft.timezone,
      };
      return adminApi.upsertDepartmentWorkConfig(deptId, body);
    },
    onSuccess: () => {
      setError(null);
      setSavedTick(Date.now());
      onSaved();
    },
    onError: (err: unknown) => {
      const detail =
        (err as { response?: { data?: { detail?: string } } }).response?.data
          ?.detail ?? "Xatolik";
      setError(typeof detail === "string" ? detail : JSON.stringify(detail));
    },
  });

  const clearAllMut = useMutation({
    mutationFn: () => adminApi.clearDepartmentWorkConfig(deptId),
    onSuccess: () => {
      setError(null);
      setSavedTick(Date.now());
      onSaved();
    },
    onError: (err: unknown) => {
      const detail =
        (err as { response?: { data?: { detail?: string } } }).response?.data
          ?.detail ?? "Xatolik";
      setError(typeof detail === "string" ? detail : JSON.stringify(detail));
    },
  });

  function toggleDay(d: number) {
    const base = draft.work_days ?? effective?.work_days ?? [];
    const next = base.includes(d)
      ? base.filter((x) => x !== d)
      : [...base, d].sort((a, b) => a - b);
    setDraft({ ...draft, work_days: next });
  }

  function inheritDays() {
    setDraft({ ...draft, work_days: null });
  }

  const startInherited = draft.work_start_hour === "";
  const endInherited = draft.work_end_hour === "";
  const daysInherited = draft.work_days === null;
  const tzInherited = draft.timezone === "";

  const inheritedStart =
    override?.work_start_hour === null
      ? (parentEffective?.work_start_hour ?? effective?.work_start_hour)
      : effective?.work_start_hour;
  const inheritedEnd =
    override?.work_end_hour === null
      ? (parentEffective?.work_end_hour ?? effective?.work_end_hour)
      : effective?.work_end_hour;
  const inheritedDays =
    override?.work_days === null
      ? (parentEffective?.work_days ?? effective?.work_days)
      : effective?.work_days;
  const inheritedTz =
    override?.timezone === null
      ? (parentEffective?.timezone ?? effective?.timezone)
      : effective?.timezone;

  return (
    <Card className="p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-semibold">Ish jadvali</h2>
          <p className="text-xs text-muted-foreground">
            Bo&apos;sh maydon meros olinadi
          </p>
        </div>
        {savedTick > 0 && !dirty && !saveMut.isPending && (
          <Badge variant="secondary" className="text-[10px]">
            Saqlandi
          </Badge>
        )}
      </div>

      {loading && (
        <p className="text-xs text-muted-foreground">Yuklanmoqda…</p>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div className="space-y-1">
          <div className="flex items-center justify-between">
            <Label className="text-xs">Ish boshlanishi</Label>
            {!startInherited && (
              <button
                type="button"
                className="text-[10px] text-muted-foreground hover:text-foreground"
                onClick={() =>
                  setDraft({ ...draft, work_start_hour: "" })
                }
              >
                Meros olish
              </button>
            )}
          </div>
          <Input
            type="number"
            min={0}
            max={23}
            value={draft.work_start_hour}
            onChange={(e) =>
              setDraft({ ...draft, work_start_hour: e.target.value })
            }
            placeholder={
              inheritedStart !== undefined && inheritedStart !== null
                ? `Meros: ${inheritedStart}`
                : ""
            }
            className={cn(startInherited && "bg-muted/40")}
          />
        </div>

        <div className="space-y-1">
          <div className="flex items-center justify-between">
            <Label className="text-xs">Ish tugashi</Label>
            {!endInherited && (
              <button
                type="button"
                className="text-[10px] text-muted-foreground hover:text-foreground"
                onClick={() => setDraft({ ...draft, work_end_hour: "" })}
              >
                Meros olish
              </button>
            )}
          </div>
          <Input
            type="number"
            min={1}
            max={24}
            value={draft.work_end_hour}
            onChange={(e) =>
              setDraft({ ...draft, work_end_hour: e.target.value })
            }
            placeholder={
              inheritedEnd !== undefined && inheritedEnd !== null
                ? `Meros: ${inheritedEnd}`
                : ""
            }
            className={cn(endInherited && "bg-muted/40")}
          />
        </div>
      </div>

      <div className="space-y-1">
        <div className="flex items-center justify-between">
          <Label className="text-xs">Ish kunlari</Label>
          {!daysInherited && (
            <button
              type="button"
              className="text-[10px] text-muted-foreground hover:text-foreground"
              onClick={inheritDays}
            >
              Meros olish
            </button>
          )}
        </div>
        <div className="flex gap-1 flex-wrap">
          {[0, 1, 2, 3, 4, 5, 6].map((d) => {
            const sourceDays =
              draft.work_days ?? inheritedDays ?? [0, 1, 2, 3, 4];
            const on = sourceDays.includes(d);
            return (
              <Button
                key={d}
                type="button"
                variant={on ? "default" : "outline"}
                size="sm"
                onClick={() => toggleDay(d)}
                className={cn(
                  daysInherited && "opacity-70",
                )}
              >
                {DAY_LABELS_SHORT[d]}
              </Button>
            );
          })}
        </div>
        {daysInherited && inheritedDays && (
          <p className="text-[10px] text-muted-foreground">
            Meros: {inheritedDays.map((d) => DAY_LABELS_SHORT[d]).join(", ")}
          </p>
        )}
      </div>

      <div className="space-y-1">
        <div className="flex items-center justify-between">
          <Label className="text-xs">Vaqt zonasi</Label>
          {!tzInherited && (
            <button
              type="button"
              className="text-[10px] text-muted-foreground hover:text-foreground"
              onClick={() => setDraft({ ...draft, timezone: "" })}
            >
              Meros olish
            </button>
          )}
        </div>
        <Input
          value={draft.timezone}
          onChange={(e) => setDraft({ ...draft, timezone: e.target.value })}
          placeholder={
            inheritedTz ? `Meros: ${inheritedTz}` : "Asia/Tashkent"
          }
          className={cn(tzInherited && "bg-muted/40")}
        />
      </div>

      {error && (
        <p className="text-xs text-destructive bg-destructive/10 rounded p-2">
          {error}
        </p>
      )}

      <div className="flex items-center gap-2">
        <Button
          onClick={() => saveMut.mutate()}
          loading={saveMut.isPending}
          disabled={!dirty}
        >
          <MSIcon name="save" className="h-4 w-4 mr-1" />
          Saqlash
        </Button>
        {(override?.work_start_hour !== null ||
          override?.work_end_hour !== null ||
          override?.work_days !== null ||
          override?.timezone !== null) && (
          <Button
            variant="outline"
            onClick={() => clearAllMut.mutate()}
            loading={clearAllMut.isPending}
            title="Barcha override qiymatlarni tozalash"
          >
            <MSIcon name="history" className="h-4 w-4 mr-1" />
            Hammasini merosga qaytarish
          </Button>
        )}
      </div>
    </Card>
  );
}

function HolidaysCard({
  deptId,
  deptHolidays,
  globalHolidays,
  onChanged,
}: {
  deptId: string;
  deptHolidays: DepartmentHolidayOverride[];
  globalHolidays: Holiday[];
  onChanged: () => void;
}) {
  const [dialogOpen, setDialogOpen] = useState(false);
  const [form, setForm] = useState<{
    holiday_date: string;
    kind: DeptHolidayOverrideKind;
    name: string;
  }>({
    holiday_date: "",
    kind: "add",
    name: "",
  });
  const [error, setError] = useState<string | null>(null);

  const createMut = useMutation({
    mutationFn: () =>
      adminApi.createDepartmentHoliday(deptId, {
        holiday_date: form.holiday_date,
        kind: form.kind,
        name: form.name.trim() || null,
      }),
    onSuccess: () => {
      setError(null);
      setDialogOpen(false);
      onChanged();
    },
    onError: (err: unknown) => {
      const detail =
        (err as { response?: { data?: { detail?: string } } }).response?.data
          ?.detail ?? "Xatolik";
      setError(typeof detail === "string" ? detail : JSON.stringify(detail));
    },
  });

  const deleteMut = useMutation({
    mutationFn: (item: DepartmentHolidayOverride) =>
      adminApi.deleteDepartmentHoliday(deptId, item.holiday_date, item.kind),
    onSuccess: () => onChanged(),
  });

  function openDialog() {
    const today = new Date();
    const y = today.getFullYear();
    const m = String(today.getMonth() + 1).padStart(2, "0");
    const d = String(today.getDate()).padStart(2, "0");
    setForm({ holiday_date: `${y}-${m}-${d}`, kind: "add", name: "" });
    setError(null);
    setDialogOpen(true);
  }

  return (
    <Card className="p-4 space-y-3">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-semibold">Bayram va dam olish kunlari</h2>
          <p className="text-xs text-muted-foreground">
            <span className="font-medium">ADD</span> — qo&apos;shimcha bayram.{" "}
            <span className="font-medium">SKIP</span> — umumiy bayramni bekor
            qilish.
          </p>
        </div>
        <Button size="sm" onClick={openDialog}>
          <MSIcon name="add" className="h-4 w-4 mr-1" />
          Qo&apos;shish
        </Button>
      </div>

      {deptHolidays.length === 0 ? (
        <p className="text-xs text-muted-foreground">
          Bu bo&apos;lim uchun override yo&apos;q. Umumiy bayramlar qo&apos;llaniladi.
        </p>
      ) : (
        <div className="border rounded-md overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-muted/40 text-xs">
              <tr>
                <th className="text-left px-3 py-2 font-medium">Sana</th>
                <th className="text-left px-3 py-2 font-medium">Turi</th>
                <th className="text-left px-3 py-2 font-medium">Nomi</th>
                <th className="w-10" />
              </tr>
            </thead>
            <tbody>
              {deptHolidays.map((h) => (
                <tr key={h.id} className="border-t">
                  <td className="px-3 py-2">{h.holiday_date}</td>
                  <td className="px-3 py-2">
                    <Badge
                      variant={h.kind === "add" ? "default" : "secondary"}
                      className="text-[10px]"
                    >
                      {h.kind.toUpperCase()}
                    </Badge>
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {h.name ?? "—"}
                  </td>
                  <td className="px-3 py-2">
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => deleteMut.mutate(h)}
                      loading={deleteMut.isPending}
                      aria-label="O'chirish"
                    >
                      <MSIcon name="delete" className="h-4 w-4 text-destructive" />
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {globalHolidays.length > 0 && (
        <details className="text-xs">
          <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
            Umumiy bayramlar ({globalHolidays.length}) — meros
          </summary>
          <ul className="mt-2 grid grid-cols-1 sm:grid-cols-2 gap-1 text-muted-foreground">
            {globalHolidays.map((h) => (
              <li key={h.id} className="flex items-center gap-2">
                <span className="font-mono text-[11px]">
                  {h.is_recurring ? h.holiday_date.slice(5) : h.holiday_date}
                </span>
                <span>{h.name}</span>
                {h.is_recurring && (
                  <Badge variant="outline" className="text-[9px] h-4 px-1">
                    har yili
                  </Badge>
                )}
              </li>
            ))}
          </ul>
        </details>
      )}

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>Override qo&apos;shish</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1">
              <Label className="text-xs">Sana</Label>
              <Input
                type="date"
                value={form.holiday_date}
                onChange={(e) =>
                  setForm({ ...form, holiday_date: e.target.value })
                }
              />
            </div>
            <div className="space-y-1">
              <Label className="text-xs">Turi</Label>
              <Select
                value={form.kind}
                onValueChange={(v) =>
                  setForm({ ...form, kind: v as DeptHolidayOverrideKind })
                }
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="add">ADD — bayram qo&apos;shish</SelectItem>
                  <SelectItem value="skip">
                    SKIP — umumiy bayramni bekor qilish
                  </SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label className="text-xs">Nomi (ixtiyoriy)</Label>
              <Input
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="Masalan: Bo'lim sayohat kuni"
              />
            </div>
            {error && (
              <p className="text-xs text-destructive bg-destructive/10 rounded p-2">
                {error}
              </p>
            )}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDialogOpen(false)}>
              Bekor qilish
            </Button>
            <Button
              onClick={() => createMut.mutate()}
              loading={createMut.isPending}
              disabled={!form.holiday_date}
            >
              Qo&apos;shish
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
