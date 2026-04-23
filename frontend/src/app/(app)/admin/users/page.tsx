"use client";
import { useMemo, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  MoreHorizontal,
  Plus,
  Search,
  ShieldCheck,
  Trash2,
  UserCheck,
  UserX,
} from "lucide-react";
import { departmentsApi, usersApi } from "@hokimiyat/shared/api";
import type { Department, Role, User } from "@hokimiyat/shared/types";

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

const ROLES: { value: Role; label: string }[] = [
  { value: "super_admin", label: "Super admin" },
  { value: "rahbar", label: "Rahbar" },
  { value: "bolim_boshlighi", label: "Bo'lim boshlig'i" },
  { value: "xodim", label: "Xodim" },
  { value: "kuzatuvchi", label: "Kuzatuvchi" },
];

type ActiveFilter = "active" | "inactive" | "all";

export default function AdminUsersPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<Role | "all">("all");
  const [deptFilter, setDeptFilter] = useState<string>("all");
  const [activeFilter, setActiveFilter] = useState<ActiveFilter>("active");
  const [createOpen, setCreateOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<User | null>(null);

  const queryKey = useMemo(
    () =>
      [
        "admin-users",
        { roleFilter, deptFilter, activeFilter, search: search.trim() },
      ] as const,
    [roleFilter, deptFilter, activeFilter, search],
  );

  const { data: users, isLoading } = useQuery({
    queryKey,
    queryFn: () =>
      usersApi
        .list({
          role: roleFilter === "all" ? undefined : roleFilter,
          department_id: deptFilter === "all" ? undefined : deptFilter,
          is_active:
            activeFilter === "all"
              ? null
              : activeFilter === "active"
                ? true
                : false,
          search: search.trim() || undefined,
        })
        .then((r) => r.data as User[]),
  });

  const { data: departments } = useQuery({
    queryKey: ["departments", "flat"],
    queryFn: () => departmentsApi.list().then((r) => r.data as Department[]),
  });

  const setActive = useMutation({
    mutationFn: ({ id, active }: { id: string; active: boolean }) =>
      usersApi.setActive(id, active),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-users"] }),
  });

  const deleteUser = useMutation({
    mutationFn: (id: string) => usersApi.remove(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-users"] });
      setDeleteTarget(null);
    },
  });

  const deptName = (id?: string | null) =>
    (id && departments?.find((d) => d.id === id)?.name) || "—";

  return (
    <div className="p-4 sm:p-6 space-y-4 max-w-6xl">
      <div className="flex items-center gap-2 flex-wrap">
        <Link href="/admin">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <ArrowLeft className="h-4 w-4" />
          </Button>
        </Link>
        <div className="flex-1 min-w-0">
          <h1 className="text-xl sm:text-2xl font-bold">Foydalanuvchilar</h1>
          <p className="text-xs text-muted-foreground">
            Yangi foydalanuvchi yaratish, faollashtirish va o&apos;chirish
          </p>
        </div>
        <Button onClick={() => setCreateOpen(true)}>
          <Plus className="h-4 w-4 mr-1" />
          Yangi foydalanuvchi
        </Button>
      </div>

      <Card className="p-3 grid gap-2 sm:grid-cols-4">
        <div className="relative sm:col-span-2">
          <Search className="h-3.5 w-3.5 absolute left-2 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Ism yoki email bo'yicha qidirish"
            className="pl-7"
          />
        </div>
        <Select
          value={roleFilter}
          onValueChange={(v) => setRoleFilter(v as Role | "all")}
        >
          <SelectTrigger>
            <SelectValue placeholder="Rol" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Barcha rollar</SelectItem>
            {ROLES.map((r) => (
              <SelectItem key={r.value} value={r.value}>
                {r.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={deptFilter} onValueChange={setDeptFilter}>
          <SelectTrigger>
            <SelectValue placeholder="Bo'lim" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Barcha bo&apos;limlar</SelectItem>
            {(departments ?? []).map((d) => (
              <SelectItem key={d.id} value={d.id}>
                {d.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select
          value={activeFilter}
          onValueChange={(v) => setActiveFilter(v as ActiveFilter)}
        >
          <SelectTrigger>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="active">Faollar</SelectItem>
            <SelectItem value="inactive">Faol emas</SelectItem>
            <SelectItem value="all">Barchasi</SelectItem>
          </SelectContent>
        </Select>
      </Card>

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-14 w-full" />
          ))}
        </div>
      ) : (
        <Card className="overflow-hidden">
          <div className="divide-y">
            {(users ?? []).map((u) => (
              <div
                key={u.id}
                className="p-3 flex items-center gap-3 flex-wrap"
              >
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <p className="font-medium text-sm truncate">
                      {u.full_name}
                    </p>
                    <Badge variant="secondary" className="text-[10px]">
                      {u.role}
                    </Badge>
                    {!u.is_active && (
                      <Badge className="bg-amber-100 text-amber-700 hover:bg-amber-100 text-[10px]">
                        faol emas
                      </Badge>
                    )}
                    {u.totp_enabled && (
                      <ShieldCheck
                        className="h-3.5 w-3.5 text-emerald-600"
                        aria-label="2FA yoqilgan"
                      />
                    )}
                  </div>
                  <p className="text-[11px] text-muted-foreground truncate">
                    {u.email} · {deptName(u.department_id)}
                  </p>
                </div>
                <UserRowMenu
                  user={u}
                  disabled={setActive.isPending || deleteUser.isPending}
                  onToggleActive={() =>
                    setActive.mutate({ id: u.id, active: !u.is_active })
                  }
                  onDelete={() => setDeleteTarget(u)}
                />
              </div>
            ))}
            {(users ?? []).length === 0 && (
              <p className="p-8 text-center text-xs text-muted-foreground">
                Foydalanuvchilar topilmadi.
              </p>
            )}
          </div>
        </Card>
      )}

      <CreateUserDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        departments={departments ?? []}
        onCreated={() => qc.invalidateQueries({ queryKey: ["admin-users"] })}
      />

      <DeleteUserDialog
        user={deleteTarget}
        onClose={() => setDeleteTarget(null)}
        isPending={deleteUser.isPending}
        onConfirm={() => deleteTarget && deleteUser.mutate(deleteTarget.id)}
      />
    </div>
  );
}

function UserRowMenu({
  user,
  disabled,
  onToggleActive,
  onDelete,
}: {
  user: User;
  disabled: boolean;
  onToggleActive: () => void;
  onDelete: () => void;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" disabled={disabled}>
          <MoreHorizontal className="h-4 w-4" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-48">
        <DropdownMenuItem onClick={onToggleActive}>
          {user.is_active ? (
            <>
              <UserX className="h-4 w-4 mr-2" />
              Faolsizlantirish
            </>
          ) : (
            <>
              <UserCheck className="h-4 w-4 mr-2" />
              Faollashtirish
            </>
          )}
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          onClick={onDelete}
          className="text-red-600 focus:text-red-600"
        >
          <Trash2 className="h-4 w-4 mr-2" />
          O&apos;chirish
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function CreateUserDialog({
  open,
  onOpenChange,
  departments,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  departments: Department[];
  onCreated: () => void;
}) {
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    password: "",
    phone: "",
    role: "xodim" as Role,
    department_id: "",
  });
  const [err, setErr] = useState<string | null>(null);

  const reset = () =>
    setForm({
      full_name: "",
      email: "",
      password: "",
      phone: "",
      role: "xodim",
      department_id: "",
    });

  const create = useMutation({
    mutationFn: () =>
      usersApi.create({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        password: form.password,
        phone: form.phone.trim() || undefined,
        role: form.role,
        department_id: form.department_id || undefined,
      }),
    onSuccess: () => {
      onCreated();
      reset();
      setErr(null);
      onOpenChange(false);
    },
    onError: (e: unknown) => {
      const detail =
        (e as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Xatolik yuz berdi";
      setErr(detail);
    },
  });

  const canSubmit =
    form.full_name.trim() &&
    form.email.trim() &&
    form.password.length >= 8 &&
    !create.isPending;

  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        onOpenChange(v);
        if (!v) {
          reset();
          setErr(null);
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Yangi foydalanuvchi</DialogTitle>
          <DialogDescription>
            Tizimga yangi foydalanuvchi qo&apos;shing — rol va bo&apos;limni
            belgilang.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div className="space-y-1">
            <Label>F.I.O.</Label>
            <Input
              value={form.full_name}
              onChange={(e) =>
                setForm((f) => ({ ...f, full_name: e.target.value }))
              }
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label>Email</Label>
              <Input
                type="email"
                value={form.email}
                onChange={(e) =>
                  setForm((f) => ({ ...f, email: e.target.value }))
                }
              />
            </div>
            <div className="space-y-1">
              <Label>Telefon</Label>
              <Input
                value={form.phone}
                onChange={(e) =>
                  setForm((f) => ({ ...f, phone: e.target.value }))
                }
                placeholder="+998..."
              />
            </div>
          </div>
          <div className="space-y-1">
            <Label>Parol (kamida 8 belgi)</Label>
            <Input
              type="password"
              value={form.password}
              onChange={(e) =>
                setForm((f) => ({ ...f, password: e.target.value }))
              }
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label>Rol</Label>
              <Select
                value={form.role}
                onValueChange={(v) =>
                  setForm((f) => ({ ...f, role: v as Role }))
                }
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {ROLES.map((r) => (
                    <SelectItem key={r.value} value={r.value}>
                      {r.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label>Bo&apos;lim</Label>
              <Select
                value={form.department_id || "none"}
                onValueChange={(v) =>
                  setForm((f) => ({
                    ...f,
                    department_id: v === "none" ? "" : v,
                  }))
                }
              >
                <SelectTrigger>
                  <SelectValue placeholder="Tanlang" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">Tanlanmagan</SelectItem>
                  {departments.map((d) => (
                    <SelectItem key={d.id} value={d.id}>
                      {d.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          {err && <p className="text-xs text-red-600">{err}</p>}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Bekor qilish
          </Button>
          <Button disabled={!canSubmit} onClick={() => create.mutate()}>
            {create.isPending ? "Yaratilmoqda…" : "Yaratish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function DeleteUserDialog({
  user,
  onClose,
  onConfirm,
  isPending,
}: {
  user: User | null;
  onClose: () => void;
  onConfirm: () => void;
  isPending: boolean;
}) {
  return (
    <Dialog open={!!user} onOpenChange={(v) => !v && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Foydalanuvchini o&apos;chirish</DialogTitle>
          <DialogDescription>
            <span className="font-medium">{user?.full_name}</span> ro&apos;yxatlardan
            olib tashlanadi va tizimga kira olmaydi. Ma&apos;lumotlar bazasida
            yozuv saqlanib qoladi (vazifa tayinlanishlari va audit log uchun) —
            ma&apos;lumotlar bazasi orqali tiklash mumkin.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={isPending}>
            Bekor qilish
          </Button>
          <Button
            variant="destructive"
            onClick={onConfirm}
            disabled={isPending}
          >
            {isPending ? "O'chirilmoqda…" : "O'chirish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
