"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { departmentsApi, usersApi } from "@hokimiyat/shared/api";
import type {
  DepartmentTreeNode,
  Role,
  User,
} from "@hokimiyat/shared/types";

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
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useImpersonation } from "@/hooks/use-impersonation";
import { useAuthStore } from "@/store/authStore";

const ROLES: { value: Role; label: string }[] = [
  { value: "super_admin", label: "Super admin" },
  { value: "rahbar", label: "Rahbar" },
  { value: "bolim_boshlighi", label: "Bo'lim boshlig'i" },
  { value: "reviewer", label: "Ko'rib chiquvchi" },
  { value: "xodim", label: "Xodim" },
  { value: "kuzatuvchi", label: "Kuzatuvchi" },
];

// 1 = highest seniority, 9 = lowest. Stored as int on users.level.
const LEVELS: { value: number; label: string }[] = [
  { value: 1, label: "1 — eng yuqori" },
  { value: 2, label: "2" },
  { value: 3, label: "3" },
  { value: 4, label: "4" },
  { value: 5, label: "5 — o'rta" },
  { value: 6, label: "6" },
  { value: 7, label: "7" },
  { value: 8, label: "8" },
  { value: 9, label: "9 — eng past" },
];

// Same limits the backend enforces on /users/{id}/avatar.
const AVATAR_MAX_BYTES = 5 * 1024 * 1024;
const AVATAR_TYPES = ["image/jpeg", "image/png", "image/webp"];

function initials(name: string): string {
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");
}

// Ro'yxat qatoridagi kichik avatar. Rasm yo'q bo'lsa — initsiallar.
function UserAvatar({
  user,
  className = "h-8 w-8 text-[11px]",
}: {
  user: Pick<User, "full_name" | "avatar_url">;
  className?: string;
}) {
  return (
    <div
      className={`${className} shrink-0 overflow-hidden rounded-full bg-muted flex items-center justify-center font-semibold text-muted-foreground`}
    >
      {user.avatar_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={user.avatar_url}
          alt=""
          className="h-full w-full object-cover"
        />
      ) : (
        <span>{initials(user.full_name)}</span>
      )}
    </div>
  );
}

function levelBadgeClass(level: number): string {
  if (level <= 2) return "bg-red-100 text-red-700 hover:bg-red-100";
  if (level <= 4) return "bg-orange-100 text-orange-700 hover:bg-orange-100";
  if (level <= 6) return "bg-amber-100 text-amber-700 hover:bg-amber-100";
  return "bg-slate-100 text-slate-700 hover:bg-slate-100";
}

type ActiveFilter = "active" | "inactive" | "all";

const NO_DEPT_KEY = "__no_dept__";

interface DeptOption {
  id: string;
  name: string;
  depth: number;
}

// DFS flatten of the department tree, carrying depth for indented rendering.
function flattenDeptTree(
  nodes: DepartmentTreeNode[],
  depth = 0,
): DeptOption[] {
  const out: DeptOption[] = [];
  for (const n of nodes) {
    out.push({ id: n.id, name: n.name, depth });
    out.push(...flattenDeptTree(n.children ?? [], depth + 1));
  }
  return out;
}

// Non-breaking spaces so leading indentation survives in Select option text.
const deptIndent = (depth: number) => "  ".repeat(depth);

export default function AdminUsersPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<Role | "all">("all");
  const [deptFilter, setDeptFilter] = useState<string>("all");
  const [activeFilter, setActiveFilter] = useState<ActiveFilter>("active");
  const [createOpen, setCreateOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<User | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<User | null>(null);
  const [resetTarget, setResetTarget] = useState<User | null>(null);
  const [impersonateTarget, setImpersonateTarget] = useState<User | null>(null);
  const [collapsedDepts, setCollapsedDepts] = useState<Set<string>>(new Set());

  // Impersonatsiya faqat super_admin uchun (backend ham shuni talab qiladi;
  // bu yerda menyuni yashirish uchun).
  const me = useAuthStore((st) => st.user);
  const canImpersonate = me?.role === "super_admin";

  const toggleDept = (key: string) =>
    setCollapsedDepts((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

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

  const { data: deptTree } = useQuery({
    queryKey: ["departments", "tree"],
    queryFn: () =>
      departmentsApi.tree().then((r) => r.data as DepartmentTreeNode[]),
  });

  // Flat, depth-tagged list for filter + dialog selects (indented rendering).
  const deptOptions = useMemo(
    () => flattenDeptTree(deptTree ?? []),
    [deptTree],
  );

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

  // Group users by department, then emit groups in tree (DFS) order with the
  // department's depth so the list mirrors the real hierarchy. Sub-departments
  // nest under their parent instead of becoming separate alphabetical groups.
  const groups = useMemo(() => {
    const buckets = new Map<string, User[]>();
    for (const u of users ?? []) {
      const key = u.department_id ?? NO_DEPT_KEY;
      if (!buckets.has(key)) buckets.set(key, []);
      buckets.get(key)!.push(u);
    }
    for (const arr of buckets.values()) {
      arr.sort((a, c) => {
        const al = a.level ?? 9;
        const cl = c.level ?? 9;
        if (al !== cl) return al - cl;
        return a.full_name.localeCompare(c.full_name);
      });
    }

    const out: Array<{
      key: string;
      name: string;
      depth: number;
      users: User[];
    }> = [];
    const emitted = new Set<string>();

    const walk = (nodes: DepartmentTreeNode[], depth: number) => {
      for (const n of nodes) {
        const arr = buckets.get(n.id);
        if (arr?.length) {
          out.push({ key: n.id, name: n.name, depth, users: arr });
          emitted.add(n.id);
        }
        walk(n.children ?? [], depth + 1);
      }
    };
    walk(deptTree ?? [], 0);

    // Departments with users but missing from the tree (stale/orphan) — keep
    // them visible rather than silently dropping their members.
    for (const [key, arr] of buckets) {
      if (key === NO_DEPT_KEY || emitted.has(key)) continue;
      out.push({ key, name: "—", depth: 0, users: arr });
    }

    const noDept = buckets.get(NO_DEPT_KEY);
    if (noDept?.length) {
      out.push({
        key: NO_DEPT_KEY,
        name: "Bo'limsiz",
        depth: 0,
        users: noDept,
      });
    }
    return out;
  }, [users, deptTree]);

  return (
    <div className="p-4 sm:p-6 space-y-4 max-w-6xl">
      <div className="flex items-center gap-2 flex-wrap">
        <Link href="/admin">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <MSIcon name="arrow_back" className="h-4 w-4" />
          </Button>
        </Link>
        <div className="flex-1 min-w-0">
          <h1 className="text-xl sm:text-2xl font-bold">Foydalanuvchilar</h1>
          <p className="text-xs text-muted-foreground">
            Yangi foydalanuvchi yaratish, faollashtirish va o&apos;chirish
          </p>
        </div>
        <Button onClick={() => setCreateOpen(true)}>
          <MSIcon name="add" className="h-4 w-4 mr-1" />
          Yangi foydalanuvchi
        </Button>
      </div>

      <Card className="p-3 grid gap-2 sm:grid-cols-4">
        <div className="relative sm:col-span-2">
          <MSIcon name="search" className="h-3.5 w-3.5 absolute left-2 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Ism, foydalanuvchi nomi yoki email bo'yicha qidirish"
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
            {deptOptions.map((d) => (
              <SelectItem key={d.id} value={d.id}>
                {deptIndent(d.depth)}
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
      ) : groups.length === 0 ? (
        <Card>
          <p className="p-8 text-center text-xs text-muted-foreground">
            Foydalanuvchilar topilmadi.
          </p>
        </Card>
      ) : (
        <Card className="overflow-hidden">
          <div className="grid grid-cols-[40px_1fr_120px_100px_60px_40px] items-center gap-2 px-3 py-2 bg-muted/40 text-[10px] uppercase tracking-wide text-muted-foreground font-medium border-b">
            <span />
            <span>Foydalanuvchi</span>
            <span>Rol</span>
            <span className="text-center">Daraja</span>
            <span className="text-center">Holat</span>
            <span />
          </div>
          <div className="divide-y">
            {groups.map((group) => {
              const key = group.key;
              const collapsed = collapsedDepts.has(key);
              return (
                <div key={key}>
                  <button
                    type="button"
                    onClick={() => toggleDept(key)}
                    className="w-full flex items-center gap-2 px-3 py-2 bg-muted/20 hover:bg-muted/40 text-left"
                    style={{ paddingLeft: `${12 + group.depth * 20}px` }}
                  >
                    {collapsed ? (
                      <MSIcon name="chevron_right" className="h-3.5 w-3.5" />
                    ) : (
                      <MSIcon name="expand_more" className="h-3.5 w-3.5" />
                    )}
                    <span className="font-semibold text-sm">{group.name}</span>
                    <Badge variant="outline" className="text-[10px]">
                      {group.users.length}
                    </Badge>
                  </button>
                  {!collapsed &&
                    group.users.map((u) => (
                      <div
                        key={u.id}
                        className="grid grid-cols-[40px_1fr_120px_100px_60px_40px] items-center gap-2 px-3 py-2 hover:bg-muted/20"
                        style={{ paddingLeft: `${12 + group.depth * 20}px` }}
                      >
                        <UserAvatar user={u} />
                        <div className="min-w-0">
                          <div className="flex items-center gap-2 flex-wrap">
                            <p className="font-medium text-sm truncate">
                              {u.full_name}
                            </p>
                            {u.totp_enabled && (
                              <MSIcon name="verified_user"
                                className="h-3.5 w-3.5 text-emerald-600"
                                aria-label="2FA yoqilgan"
                              />
                            )}
                            {u.job_title && (
                              <span className="text-[11px] text-muted-foreground truncate">
                                · {u.job_title}
                              </span>
                            )}
                          </div>
                          <p className="text-[11px] text-muted-foreground truncate">
                            @{u.username} · {u.email}
                          </p>
                        </div>
                        <Badge
                          variant="secondary"
                          className="text-[10px] justify-self-start"
                        >
                          {ROLES.find((r) => r.value === u.role)?.label ?? u.role}
                        </Badge>
                        <div className="flex justify-center">
                          <Badge
                            className={`${levelBadgeClass(u.level ?? 9)} text-[10px] tabular-nums`}
                            title={`Daraja ${u.level ?? 9} (1=yuqori, 9=past)`}
                          >
                            L{u.level ?? 9}
                          </Badge>
                        </div>
                        <div className="flex justify-center gap-1">
                          {u.is_active ? (
                            <span className="text-[10px] text-emerald-700">
                              faol
                            </span>
                          ) : (
                            <Badge className="bg-amber-100 text-amber-700 hover:bg-amber-100 text-[10px]">
                              o&apos;chirilgan
                            </Badge>
                          )}
                          {u.assignment_locked && (
                            <Badge
                              className="bg-rose-100 text-rose-700 hover:bg-rose-100 text-[10px]"
                              title={u.locked_reason ?? "Topshiriq qulflangan"}
                            >
                              qulflangan
                            </Badge>
                          )}
                        </div>
                        <UserRowMenu
                          user={u}
                          disabled={
                            setActive.isPending || deleteUser.isPending
                          }
                          onEdit={() => setEditTarget(u)}
                          onToggleActive={() =>
                            setActive.mutate({
                              id: u.id,
                              active: !u.is_active,
                            })
                          }
                          onResetPassword={() => setResetTarget(u)}
                          onImpersonate={
                            canImpersonate &&
                            u.role !== "super_admin" &&
                            u.id !== me?.id &&
                            u.is_active !== false
                              ? () => setImpersonateTarget(u)
                              : undefined
                          }
                          onDelete={() => setDeleteTarget(u)}
                        />
                      </div>
                    ))}
                </div>
              );
            })}
          </div>
        </Card>
      )}

      <CreateUserDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        departments={deptOptions}
        onCreated={() => qc.invalidateQueries({ queryKey: ["admin-users"] })}
      />

      <EditUserDialog
        user={editTarget}
        departments={deptOptions}
        onClose={() => setEditTarget(null)}
        onUpdated={() => qc.invalidateQueries({ queryKey: ["admin-users"] })}
      />

      <DeleteUserDialog
        user={deleteTarget}
        onClose={() => setDeleteTarget(null)}
        isPending={deleteUser.isPending}
        onConfirm={() => deleteTarget && deleteUser.mutate(deleteTarget.id)}
      />

      <ResetPasswordDialog
        user={resetTarget}
        onClose={() => setResetTarget(null)}
      />

      <ImpersonateDialog
        user={impersonateTarget}
        admin={me}
        onClose={() => setImpersonateTarget(null)}
      />
    </div>
  );
}

function UserRowMenu({
  user,
  disabled,
  onEdit,
  onToggleActive,
  onResetPassword,
  onImpersonate,
  onDelete,
}: {
  user: User;
  disabled: boolean;
  onEdit: () => void;
  onToggleActive: () => void;
  onResetPassword: () => void;
  /** undefined — joriy admin bu foydalanuvchiga kira olmaydi (menyu yashiriladi). */
  onImpersonate?: () => void;
  onDelete: () => void;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" disabled={disabled}>
          <MSIcon name="more_horiz" className="h-4 w-4" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuItem onClick={onEdit}>
          <MSIcon name="edit" className="h-4 w-4 mr-2" />
          Tahrirlash
        </DropdownMenuItem>
        <DropdownMenuItem onClick={onToggleActive}>
          {user.is_active ? (
            <>
              <MSIcon name="person_off" className="h-4 w-4 mr-2" />
              Faolsizlantirish
            </>
          ) : (
            <>
              <MSIcon name="how_to_reg" className="h-4 w-4 mr-2" />
              Faollashtirish
            </>
          )}
        </DropdownMenuItem>
        <DropdownMenuItem onClick={onResetPassword}>
          <MSIcon name="key" className="h-4 w-4 mr-2" />
          Parolni tiklash
        </DropdownMenuItem>
        {onImpersonate && (
          <DropdownMenuItem onClick={onImpersonate}>
            <MSIcon name="switch_account" className="h-4 w-4 mr-2" />
            Hisobiga kirish
          </DropdownMenuItem>
        )}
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

function ImpersonateDialog({
  user,
  admin,
  onClose,
}: {
  user: User | null;
  admin: User | null;
  onClose: () => void;
}) {
  const { start, starting } = useImpersonation();
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    if (!user || !admin) return;
    setError(null);
    try {
      // Muvaffaqiyatli bo'lsa sahifa to'liq qayta yuklanadi — onClose kerak emas.
      await start(user.id, admin);
    } catch (e) {
      const detail = (e as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      setError(detail ?? "Hisobga kirib bo'lmadi. Qayta urinib ko'ring.");
    }
  }

  return (
    <Dialog open={!!user} onOpenChange={(v) => !v && !starting && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Foydalanuvchi hisobiga kirish</DialogTitle>
          <DialogDescription>
            Siz <span className="font-semibold">{user?.full_name}</span> (
            {user?.username}) sifatida tizimdan foydalanasiz. Bu seansda
            qilingan har bir amal audit jurnalida sizning nomingizga yoziladi.
          </DialogDescription>
        </DialogHeader>

        <div className="rounded-md border border-[#f5c518]/40 bg-[#fff9e6] p-3 text-sm text-[#5c4800]">
          <div className="flex gap-2">
            <MSIcon name="warning" className="h-4 w-4 shrink-0 mt-0.5" />
            <p>
              Sizning o&apos;z seansingiz saqlanadi. Qaytish uchun yuqoridagi
              lentadan yoki profil menyusidan{" "}
              <span className="font-semibold">
                &laquo;Impersonatsiyani tugatish&raquo;
              </span>{" "}
              ni bosing.
            </p>
          </div>
        </div>

        {error && <p className="text-sm text-red-600">{error}</p>}

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={starting}>
            Bekor qilish
          </Button>
          <Button onClick={confirm} disabled={starting}>
            {starting ? "Kirilmoqda..." : "Hisobiga kirish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function ResetPasswordDialog({
  user,
  onClose,
}: {
  user: User | null;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<"generate" | "manual">("generate");
  const [manualPw, setManualPw] = useState("");
  const [issuedPw, setIssuedPw] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (user) {
      setMode("generate");
      setManualPw("");
      setIssuedPw(null);
      setErr(null);
      setCopied(false);
    }
  }, [user]);

  const reset = useMutation({
    mutationFn: () =>
      usersApi
        .resetPassword(
          user!.id,
          mode === "manual" ? manualPw : undefined,
        )
        .then(
          (r) => r.data as { temp_password: string; user_id: string },
        ),
    onSuccess: (d) => {
      setIssuedPw(d.temp_password);
      setErr(null);
    },
    onError: (e: unknown) => {
      const detail =
        (e as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Xatolik yuz berdi";
      setErr(detail);
    },
  });

  const canSubmit =
    !reset.isPending &&
    !issuedPw &&
    (mode === "generate" || manualPw.length >= 8);

  const copy = async () => {
    if (!issuedPw) return;
    try {
      await navigator.clipboard.writeText(issuedPw);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // clipboard API blocked — admin can still read the field
    }
  };

  return (
    <Dialog open={!!user} onOpenChange={(v) => !v && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Parolni tiklash</DialogTitle>
          <DialogDescription>
            <span className="font-medium">{user?.full_name}</span> uchun vaqtinchalik
            parol o&apos;rnatiladi. Foydalanuvchi keyingi tizimga kirishida yangi
            parol kiritishga majbur qilinadi. Vaqtinchalik parolni xavfsiz kanal
            orqali yetkazing — ekranda faqat bir marta ko&apos;rinadi.
          </DialogDescription>
        </DialogHeader>

        {!issuedPw ? (
          <div className="space-y-3">
            <div className="flex gap-2">
              <Button
                variant={mode === "generate" ? "default" : "outline"}
                size="sm"
                onClick={() => setMode("generate")}
              >
                Avtomatik yaratish
              </Button>
              <Button
                variant={mode === "manual" ? "default" : "outline"}
                size="sm"
                onClick={() => setMode("manual")}
              >
                Qo&apos;lda kiritish
              </Button>
            </div>
            {mode === "manual" && (
              <div className="space-y-1">
                <Label>Vaqtinchalik parol (kamida 8 belgi)</Label>
                <Input
                  type="text"
                  value={manualPw}
                  onChange={(e) => setManualPw(e.target.value)}
                  autoComplete="off"
                />
              </div>
            )}
            {err && <p className="text-xs text-red-600">{err}</p>}
          </div>
        ) : (
          <div className="space-y-2">
            <Label>Vaqtinchalik parol</Label>
            <div className="flex gap-2">
              <Input
                readOnly
                value={issuedPw}
                className="font-mono"
                onFocus={(e) => e.currentTarget.select()}
              />
              <Button variant="outline" size="icon" onClick={copy} aria-label="Nusxalash">
                <MSIcon name="content_copy" className="h-4 w-4" />
              </Button>
            </div>
            <p className="text-[11px] text-muted-foreground">
              {copied
                ? "Nusxalandi."
                : "Bu oyna yopilgach parol qayta ko'rsatilmaydi."}
            </p>
          </div>
        )}

        <DialogFooter>
          {!issuedPw ? (
            <>
              <Button variant="outline" onClick={onClose} disabled={reset.isPending}>
                Bekor qilish
              </Button>
              <Button
                loading={reset.isPending}
                disabled={!!issuedPw || (mode !== "generate" && manualPw.length < 8)}
                onClick={() => reset.mutate()}
              >
                {reset.isPending ? "Tiklanmoqda…" : "Parolni tiklash"}
              </Button>
            </>
          ) : (
            <Button onClick={onClose}>Yopish</Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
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
  departments: DeptOption[];
  onCreated: () => void;
}) {
  const [form, setForm] = useState({
    full_name: "",
    username: "",
    email: "",
    password: "",
    phone: "",
    role: "xodim" as Role,
    department_id: "",
    level: 9,
    role_description: "",
    job_title: "",
  });
  const [err, setErr] = useState<string | null>(null);

  const reset = () =>
    setForm({
      full_name: "",
      username: "",
      email: "",
      password: "",
      phone: "",
      role: "xodim",
      department_id: "",
      level: 9,
      role_description: "",
      job_title: "",
    });

  const create = useMutation({
    mutationFn: () =>
      usersApi.create({
        full_name: form.full_name.trim(),
        username: form.username.trim().toLowerCase(),
        email: form.email.trim(),
        password: form.password,
        phone: form.phone.trim() || undefined,
        role: form.role,
        department_id: form.department_id || undefined,
        level: form.level,
        role_description: form.role_description.trim(),
        job_title: form.job_title.trim() || null,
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
    /^[a-z0-9._-]{3,64}$/.test(form.username.trim().toLowerCase()) &&
    form.email.trim() &&
    form.password.length >= 8 &&
    form.role_description.trim() &&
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
      <DialogContent className="flex max-h-[90vh] w-[calc(100vw-1rem)] max-w-lg flex-col gap-0 overflow-hidden p-0">
        <DialogHeader className="shrink-0 border-b px-4 py-4 sm:px-6">
          <DialogTitle>Yangi foydalanuvchi</DialogTitle>
          <DialogDescription>
            Tizimga yangi foydalanuvchi qo&apos;shing — rol va bo&apos;limni
            belgilang.
          </DialogDescription>
        </DialogHeader>

        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-4 sm:px-6">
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
              <Label>Foydalanuvchi nomi</Label>
              <Input
                value={form.username}
                onChange={(e) =>
                  setForm((f) => ({ ...f, username: e.target.value }))
                }
                placeholder="username"
              />
              <p className="text-muted-foreground text-xs">
                Tizimga kirish uchun. 3–64 ta belgi: a-z, 0-9, . _ -
              </p>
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
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label>Email (aloqa)</Label>
              <Input
                type="email"
                value={form.email}
                onChange={(e) =>
                  setForm((f) => ({ ...f, email: e.target.value }))
                }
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
                      {deptIndent(d.depth)}
                      {d.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <div className="space-y-1">
            <Label>Daraja (1=eng yuqori, 9=eng past)</Label>
            <Select
              value={String(form.level)}
              onValueChange={(v) =>
                setForm((f) => ({ ...f, level: Number(v) }))
              }
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {LEVELS.map((l) => (
                  <SelectItem key={l.value} value={String(l.value)}>
                    {l.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1">
            <Label>Lavozim nomi</Label>
            <Input
              value={form.job_title}
              maxLength={255}
              placeholder="Masalan: Bosh mutaxassis"
              onChange={(e) =>
                setForm((f) => ({ ...f, job_title: e.target.value }))
              }
            />
            <p className="text-muted-foreground text-xs">
              Faqat ko&apos;rsatish uchun. AI hech qachon o&apos;qimaydi —
              vazifa tavsifidan farqli o&apos;laroq topshiriq taqsimlashga
              ta&apos;sir qilmaydi.
            </p>
          </div>
          <div className="space-y-1">
            <Label>Vazifa tavsifi *</Label>
            <Textarea
              value={form.role_description}
              rows={3}
              maxLength={2000}
              placeholder="Masalan: Byudjet rejalashtirish va moliyaviy hisobotlar"
              onChange={(e) =>
                setForm((f) => ({ ...f, role_description: e.target.value }))
              }
            />
            <p className="text-muted-foreground text-xs">
              Majburiy. Bu tavsif AI topshiriq bajaruvchisini tanlashda
              ishlatiladi.
            </p>
          </div>
          {err && <p className="text-xs text-red-600">{err}</p>}
        </div>

        <DialogFooter className="shrink-0 gap-2 border-t px-4 py-4 sm:px-6">
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Bekor qilish
          </Button>
          <Button
            loading={create.isPending}
            disabled={!canSubmit}
            onClick={() => create.mutate()}
          >
            {create.isPending ? "Yaratilmoqda…" : "Yaratish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function EditUserDialog({
  user,
  departments,
  onClose,
  onUpdated,
}: {
  user: User | null;
  departments: DeptOption[];
  onClose: () => void;
  onUpdated: () => void;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [form, setForm] = useState({
    full_name: "",
    phone: "",
    role: "xodim" as Role,
    department_id: "",
    level: 9,
    role_description: "",
    role_description_self: "",
    job_title: "",
  });
  const [err, setErr] = useState<string | null>(null);
  // Avatar changes apply immediately (like the profile page), so track the
  // current URL locally instead of waiting for the list query to refetch.
  const [avatarUrl, setAvatarUrl] = useState<string | null>(null);

  useEffect(() => {
    if (user) {
      setForm({
        full_name: user.full_name,
        phone: user.phone ?? "",
        role: user.role,
        department_id: user.department_id ?? "",
        level: user.level ?? 9,
        role_description: user.role_description ?? "",
        role_description_self: user.role_description_self ?? "",
        job_title: user.job_title ?? "",
      });
      setAvatarUrl(user.avatar_url ?? null);
      setErr(null);
    }
  }, [user]);

  const uploadAvatar = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      return usersApi.uploadUserAvatar(user!.id, fd);
    },
    onSuccess: (r) => {
      const url = (r.data as User).avatar_url ?? null;
      // Path is stable per user — bust the cache so the new image shows.
      setAvatarUrl(url ? `${url}?v=${Date.now()}` : null);
      onUpdated();
    },
    onError: (e: unknown) => {
      const detail =
        (e as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Rasm yuklanmadi";
      setErr(detail);
    },
  });

  const removeAvatar = useMutation({
    mutationFn: () => usersApi.deleteUserAvatar(user!.id),
    onSuccess: () => {
      setAvatarUrl(null);
      onUpdated();
    },
    onError: (e: unknown) => {
      const detail =
        (e as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Rasm o'chirilmadi";
      setErr(detail);
    },
  });

  function onPickFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = ""; // allow re-selecting the same file
    if (!file) return;
    if (!AVATAR_TYPES.includes(file.type)) {
      setErr("Faqat JPEG, PNG yoki WebP");
      return;
    }
    if (file.size > AVATAR_MAX_BYTES) {
      setErr("Rasm hajmi 5MB dan oshmasligi kerak");
      return;
    }
    setErr(null);
    uploadAvatar.mutate(file);
  }

  const update = useMutation({
    mutationFn: () =>
      usersApi.update(user!.id, {
        full_name: form.full_name.trim(),
        phone: form.phone.trim() || null,
        role: form.role,
        department_id: form.department_id || null,
        level: form.level,
        role_description: form.role_description.trim(),
        // Admin may clear the user-owned field — send explicit null, which the
        // backend keeps via its exclude_unset carve-out. It stays user-owned.
        role_description_self: form.role_description_self.trim() || null,
        // Display-only lavozim; an empty string clears it (explicit null).
        job_title: form.job_title.trim() || null,
      }),
    onSuccess: () => {
      onUpdated();
      onClose();
    },
    onError: (e: unknown) => {
      const detail =
        (e as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Xatolik yuz berdi";
      setErr(detail);
    },
  });

  return (
    <Dialog open={!!user} onOpenChange={(v) => !v && onClose()}>
      {/* Forma balandligi ekrandan oshsa — sarlavha va tugmalar joyida
          qoladi, faqat o'rta qism scroll bo'ladi. */}
      <DialogContent className="flex max-h-[90vh] w-[calc(100vw-1rem)] max-w-lg flex-col gap-0 overflow-hidden p-0">
        <DialogHeader className="shrink-0 border-b px-4 py-4 sm:px-6">
          <DialogTitle>Foydalanuvchini tahrirlash</DialogTitle>
          <DialogDescription>
            Ism, bo&apos;lim, rol va daraja tahrirlanadi. Foydalanuvchi nomi
            va parol bu yerdan o&apos;zgartirilmaydi.
          </DialogDescription>
        </DialogHeader>
        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-4 sm:px-6">
          {/* Profil rasmi — profil sahifasidagi bilan bir xil. Yuklash va
              o'chirish darhol qo'llanadi, "Saqlash" tugmasini kutmaydi. */}
          <div className="flex items-center gap-4">
            <UserAvatar
              user={{
                full_name: form.full_name || user?.full_name || "",
                avatar_url: avatarUrl,
              }}
              className="h-16 w-16 text-lg"
            />
            <div className="flex flex-col gap-2">
              <input
                ref={fileRef}
                type="file"
                accept={AVATAR_TYPES.join(",")}
                className="hidden"
                onChange={onPickFile}
              />
              <div className="flex gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => fileRef.current?.click()}
                  disabled={uploadAvatar.isPending}
                >
                  <MSIcon name="upload" className="mr-1" />
                  Rasm yuklash
                </Button>
                {avatarUrl && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => removeAvatar.mutate()}
                    disabled={removeAvatar.isPending}
                  >
                    O&apos;chirish
                  </Button>
                )}
              </div>
              <p className="text-muted-foreground text-xs">
                JPEG, PNG yoki WebP. Maksimal 5MB.
              </p>
            </div>
          </div>
          <div className="space-y-1">
            <Label>F.I.O.</Label>
            <Input
              value={form.full_name}
              onChange={(e) =>
                setForm((f) => ({ ...f, full_name: e.target.value }))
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
                      {deptIndent(d.depth)}
                      {d.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <div className="space-y-1">
            <Label>Daraja (1=eng yuqori, 9=eng past)</Label>
            <Select
              value={String(form.level)}
              onValueChange={(v) =>
                setForm((f) => ({ ...f, level: Number(v) }))
              }
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {LEVELS.map((l) => (
                  <SelectItem key={l.value} value={String(l.value)}>
                    {l.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1">
            <Label>Lavozim nomi</Label>
            <Input
              value={form.job_title}
              maxLength={255}
              placeholder="Masalan: Bosh mutaxassis"
              onChange={(e) =>
                setForm((f) => ({ ...f, job_title: e.target.value }))
              }
            />
            <p className="text-muted-foreground text-xs">
              Faqat ko&apos;rsatish uchun. AI hech qachon o&apos;qimaydi —
              vazifa tavsifidan farqli o&apos;laroq topshiriq taqsimlashga
              ta&apos;sir qilmaydi.
            </p>
          </div>
          <div className="space-y-1">
            <Label>Vazifa tavsifi *</Label>
            <Textarea
              value={form.role_description}
              rows={3}
              maxLength={2000}
              onChange={(e) =>
                setForm((f) => ({ ...f, role_description: e.target.value }))
              }
            />
            <p className="text-muted-foreground text-xs">
              Rahbariyat belgilagan mas&apos;uliyat. Bo&apos;sh qoldirib
              saqlanmaydi.
            </p>
          </div>
          <div className="space-y-1">
            <Label>Qo&apos;shimcha tavsif (foydalanuvchi kiritgan)</Label>
            <Textarea
              value={form.role_description_self}
              rows={2}
              maxLength={2000}
              onChange={(e) =>
                setForm((f) => ({
                  ...f,
                  role_description_self: e.target.value,
                }))
              }
            />
            <p className="text-muted-foreground text-xs">
              Foydalanuvchi o&apos;zi qo&apos;shgan. Tahrirlash va
              o&apos;chirish mumkin — egaligi foydalanuvchida qoladi.
            </p>
          </div>
          {err && <p className="text-xs text-red-600">{err}</p>}
        </div>
        <DialogFooter className="shrink-0 gap-2 border-t px-4 py-4 sm:px-6">
          <Button variant="outline" onClick={onClose}>
            Bekor qilish
          </Button>
          <Button
            loading={update.isPending}
            disabled={!form.full_name.trim() || !form.role_description.trim() || update.isPending}
            onClick={() => update.mutate()}
          >
            {update.isPending ? "Saqlanmoqda…" : "Saqlash"}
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
            loading={isPending}
          >
            {isPending ? "O'chirilmoqda…" : "O'chirish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
