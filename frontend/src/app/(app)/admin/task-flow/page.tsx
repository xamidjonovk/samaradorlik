"use client";
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { taskFlowApi, departmentsApi } from "@hokimiyat/shared/api";
import type { TaskFlowRule, Department, Role } from "@hokimiyat/shared/types";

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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";

const ROLE_OPTIONS: { value: Role; label: string }[] = [
  { value: "rahbar", label: "Rahbar" },
  { value: "bolim_boshlighi", label: "Bo'lim boshlig'i" },
  { value: "reviewer", label: "Reviewer" },
  { value: "xodim", label: "Xodim" },
  { value: "kuzatuvchi", label: "Kuzatuvchi" },
  { value: "super_admin", label: "Super admin" },
];

const ANY = "__any__";

function roleLabel(r?: Role | null) {
  if (!r) return "Har qanday rol";
  return ROLE_OPTIONS.find((o) => o.value === r)?.label ?? r;
}

interface RuleDraft {
  name: string;
  scope_role: string; // ANY | Role
  scope_department_id: string; // ANY | uuid
  min_level: number;
  max_level: number;
  allow_cross_dept: boolean;
  allow_assign_creator: boolean;
  enabled: boolean;
  priority: number;
}

const EMPTY_DRAFT: RuleDraft = {
  name: "",
  scope_role: ANY,
  scope_department_id: ANY,
  min_level: 1,
  max_level: 9,
  allow_cross_dept: false,
  allow_assign_creator: false,
  enabled: true,
  priority: 100,
};

function draftToPayload(d: RuleDraft) {
  return {
    name: d.name.trim(),
    scope_role: d.scope_role === ANY ? null : d.scope_role,
    scope_department_id:
      d.scope_department_id === ANY ? null : d.scope_department_id,
    min_level: d.min_level,
    max_level: d.max_level,
    allow_cross_dept: d.allow_cross_dept,
    allow_assign_creator: d.allow_assign_creator,
    enabled: d.enabled,
    priority: d.priority,
  };
}

export default function AdminTaskFlowPage() {
  const isAdmin = useHasPermission("taskflow:config");
  const qc = useQueryClient();

  const [createOpen, setCreateOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<TaskFlowRule | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<TaskFlowRule | null>(null);

  const { data: rules, isLoading } = useQuery({
    queryKey: ["task-flow", "rules"],
    queryFn: () => taskFlowApi.listRules().then((r) => r.data as TaskFlowRule[]),
  });

  const { data: departments } = useQuery({
    queryKey: ["departments"],
    queryFn: () => departmentsApi.list().then((r) => r.data as Department[]),
  });

  const deptName = useMemo(() => {
    const m = new Map<string, string>();
    for (const d of departments ?? []) m.set(d.id, d.name);
    return m;
  }, [departments]);

  const refetch = () => qc.invalidateQueries({ queryKey: ["task-flow"] });

  if (!isAdmin) {
    return (
      <div className="p-6">
        <p className="text-sm text-muted-foreground">Faqat super admin uchun.</p>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6 space-y-4 max-w-5xl">
      <div className="flex items-center gap-2 flex-wrap">
        <Link href="/admin">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <MSIcon name="arrow_back" className="h-4 w-4" />
          </Button>
        </Link>
        <div className="flex-1 min-w-0">
          <h1 className="text-xl sm:text-2xl font-bold">Topshiriq oqimi</h1>
          <p className="text-xs text-muted-foreground">
            Kim kimga vazifa tayinlay olishini belgilang — rol, daraja va bo&apos;lim
            bo&apos;yicha. Mos qoida topilmasa: bo&apos;lim boshlig&apos;i faqat o&apos;z bo&apos;limiga,
            rahbar/super admin hammaga. Yaratuvchi har doim ro&apos;yxatdan chiqariladi.
          </p>
        </div>
        <Button onClick={() => setCreateOpen(true)}>
          <MSIcon name="add" className="h-4 w-4 mr-1" />
          Yangi qoida
        </Button>
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-16 w-full" />
          ))}
        </div>
      ) : (rules?.length ?? 0) === 0 ? (
        <Card className="p-8 text-center">
          <MSIcon
            name="account_tree"
            className="h-8 w-8 mx-auto text-muted-foreground mb-2"
          />
          <p className="text-sm text-muted-foreground mb-3">
            Hali qoida yo&apos;q — standart oqim amal qiladi (bo&apos;lim boshlig&apos;i → o&apos;z bo&apos;limi).
          </p>
          <Button onClick={() => setCreateOpen(true)}>
            <MSIcon name="add" className="h-4 w-4 mr-1" />
            Birinchi qoidani yaratish
          </Button>
        </Card>
      ) : (
        <Card className="overflow-hidden">
          <div className="divide-y">
            {rules!.map((rule) => (
              <div
                key={rule.id}
                className="p-3 flex items-center gap-3 hover:bg-muted/30"
              >
                <MSIcon
                  name="account_tree"
                  className="h-4 w-4 text-muted-foreground shrink-0"
                />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <p className="font-medium text-sm truncate">{rule.name}</p>
                    {!rule.enabled && (
                      <Badge variant="secondary" className="text-[10px]">
                        o&apos;chirilgan
                      </Badge>
                    )}
                    <Badge variant="outline" className="text-[10px]">
                      prio {rule.priority}
                    </Badge>
                  </div>
                  <p className="text-[11px] text-muted-foreground flex items-center gap-x-3 gap-y-0.5 flex-wrap">
                    <span>{roleLabel(rule.scope_role)}</span>
                    <span>
                      {rule.scope_department_id
                        ? (deptName.get(rule.scope_department_id) ?? "bo'lim")
                        : "Har qanday bo'lim"}
                    </span>
                    <span>
                      daraja {rule.min_level}–{rule.max_level}
                    </span>
                    <span>
                      {rule.allow_cross_dept ? "bo'limlararo ✓" : "faqat o'z bo'limi"}
                    </span>
                    <span>
                      {rule.allow_assign_creator
                        ? "yaratuvchi kiritiladi"
                        : "yaratuvchi chiqariladi"}
                    </span>
                  </p>
                </div>
                <RuleRowMenu
                  onEdit={() => setEditTarget(rule)}
                  onDelete={() => setDeleteTarget(rule)}
                />
              </div>
            ))}
          </div>
        </Card>
      )}

      <RuleDialog
        mode="create"
        open={createOpen}
        departments={departments ?? []}
        onClose={() => setCreateOpen(false)}
        onSaved={refetch}
      />

      <RuleDialog
        mode="edit"
        open={!!editTarget}
        rule={editTarget}
        departments={departments ?? []}
        onClose={() => setEditTarget(null)}
        onSaved={refetch}
      />

      <DeleteRuleDialog
        target={deleteTarget}
        onClose={() => setDeleteTarget(null)}
        onDeleted={refetch}
      />
    </div>
  );
}

function RuleRowMenu({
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
      <DropdownMenuContent align="end" className="w-48">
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

function RuleDialog({
  mode,
  open,
  rule,
  departments,
  onClose,
  onSaved,
}: {
  mode: "create" | "edit";
  open: boolean;
  rule?: TaskFlowRule | null;
  departments: Department[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [draft, setDraft] = useState<RuleDraft>(EMPTY_DRAFT);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    if (mode === "edit" && rule) {
      setDraft({
        name: rule.name,
        scope_role: rule.scope_role ?? ANY,
        scope_department_id: rule.scope_department_id ?? ANY,
        min_level: rule.min_level,
        max_level: rule.max_level,
        allow_cross_dept: rule.allow_cross_dept,
        allow_assign_creator: rule.allow_assign_creator,
        enabled: rule.enabled,
        priority: rule.priority,
      });
    } else {
      setDraft(EMPTY_DRAFT);
    }
    setErr(null);
  }, [open, mode, rule]);

  const set = <K extends keyof RuleDraft>(k: K, v: RuleDraft[K]) =>
    setDraft((d) => ({ ...d, [k]: v }));

  const save = useMutation({
    mutationFn: () => {
      const payload = draftToPayload(draft);
      return mode === "create"
        ? taskFlowApi.createRule(payload)
        : taskFlowApi.updateRule(rule!.id, payload);
    },
    onSuccess: () => {
      onSaved();
      onClose();
    },
    onError: (e: unknown) => {
      const detail =
        (e as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Xatolik yuz berdi";
      setErr(typeof detail === "string" ? detail : "Xatolik yuz berdi");
    },
  });

  const invalidBand = draft.min_level > draft.max_level;

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {mode === "create" ? "Yangi qoida" : "Qoidani tahrirlash"}
          </DialogTitle>
          <DialogDescription>
            Qoida tayinlovchining roli VA bo&apos;limiga mos kelganda ishlaydi (eng
            aniq mos qoida g&apos;olib). Ruxsat etilgan ijrochilar daraja oralig&apos;i va
            bo&apos;lim doirasi bilan cheklanadi.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div className="space-y-1">
            <Label>Nomi</Label>
            <Input
              value={draft.name}
              onChange={(e) => set("name", e.target.value)}
              placeholder="masalan: Bo'lim boshlig'i — o'z bo'limi"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label>Tayinlovchi roli</Label>
              <Select
                value={draft.scope_role}
                onValueChange={(v) => set("scope_role", v)}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ANY}>Har qanday rol</SelectItem>
                  {ROLE_OPTIONS.map((o) => (
                    <SelectItem key={o.value} value={o.value}>
                      {o.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-1">
              <Label>Tayinlovchi bo&apos;limi</Label>
              <Select
                value={draft.scope_department_id}
                onValueChange={(v) => set("scope_department_id", v)}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ANY}>Har qanday bo&apos;lim</SelectItem>
                  {departments.map((d) => (
                    <SelectItem key={d.id} value={d.id}>
                      {d.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div className="space-y-1">
              <Label>Min daraja</Label>
              <Input
                type="number"
                min={1}
                max={9}
                value={draft.min_level}
                onChange={(e) =>
                  set("min_level", Number(e.target.value) || 1)
                }
              />
            </div>
            <div className="space-y-1">
              <Label>Max daraja</Label>
              <Input
                type="number"
                min={1}
                max={9}
                value={draft.max_level}
                onChange={(e) =>
                  set("max_level", Number(e.target.value) || 9)
                }
              />
            </div>
            <div className="space-y-1">
              <Label>Prioritet</Label>
              <Input
                type="number"
                min={0}
                value={draft.priority}
                onChange={(e) =>
                  set("priority", Number(e.target.value) || 0)
                }
              />
            </div>
          </div>
          <p className="text-[10px] text-muted-foreground">
            Daraja 1 = eng yuqori, 9 = eng quyi. Past prioritet qiymati avval
            tekshiriladi.
          </p>

          <label className="flex items-center gap-2 text-sm cursor-pointer">
            <input
              type="checkbox"
              checked={draft.allow_cross_dept}
              onChange={(e) => set("allow_cross_dept", e.target.checked)}
              className="h-4 w-4 rounded border-input"
            />
            Bo&apos;limlararo tayinlashga ruxsat (aks holda faqat o&apos;z bo&apos;limi va
            ichki bo&apos;limlari)
          </label>

          <label className="flex items-center gap-2 text-sm cursor-pointer">
            <input
              type="checkbox"
              checked={draft.allow_assign_creator}
              onChange={(e) => set("allow_assign_creator", e.target.checked)}
              className="h-4 w-4 rounded border-input"
            />
            Yaratuvchini o&apos;ziga tayinlashga ruxsat (standart: yo&apos;q)
          </label>

          <label className="flex items-center gap-2 text-sm cursor-pointer">
            <input
              type="checkbox"
              checked={draft.enabled}
              onChange={(e) => set("enabled", e.target.checked)}
              className="h-4 w-4 rounded border-input"
            />
            Yoqilgan
          </label>

          {invalidBand && (
            <p className="text-xs text-red-600">
              Min daraja Max darajadan katta bo&apos;lmasligi kerak.
            </p>
          )}
          {err && <p className="text-xs text-red-600">{err}</p>}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Bekor qilish
          </Button>
          <Button
            loading={save.isPending}
            disabled={!draft.name.trim() || invalidBand}
            onClick={() => save.mutate()}
          >
            {save.isPending ? "Saqlanmoqda…" : "Saqlash"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function DeleteRuleDialog({
  target,
  onClose,
  onDeleted,
}: {
  target: TaskFlowRule | null;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const [err, setErr] = useState<string | null>(null);

  const remove = useMutation({
    mutationFn: () => taskFlowApi.removeRule(target!.id),
    onSuccess: () => {
      onDeleted();
      onClose();
      setErr(null);
    },
    onError: (e: unknown) => {
      const detail =
        (e as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Xatolik yuz berdi";
      setErr(typeof detail === "string" ? detail : "Xatolik yuz berdi");
    },
  });

  return (
    <Dialog open={!!target} onOpenChange={(v) => !v && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Qoidani o&apos;chirish</DialogTitle>
          <DialogDescription>
            <span className="font-medium">{target?.name}</span> o&apos;chiriladi.
            Bu qoida bilan boshqarilgan oqim standartga qaytadi.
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
