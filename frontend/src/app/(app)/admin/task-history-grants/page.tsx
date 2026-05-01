"use client";
import { useMemo, useState } from "react";
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import Link from "next/link";
import { ArrowLeft, ShieldCheck, Trash2, User as UserIcon, UsersRound } from "lucide-react";
import { adminTaskHistoryGrantsApi, usersApi } from "@hokimiyat/shared/api";
import type {
  TaskHistoryGrantAdminList,
  User,
} from "@hokimiyat/shared/types";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useDebounce } from "@/hooks/use-debounce";

// projects-g8yb: keep aligned with backend Role enum + _ROLE_LABEL_UZ map.
const ROLE_OPTIONS: { value: string; label: string }[] = [
  { value: "super_admin", label: "Super admin" },
  { value: "rahbar", label: "Rahbar" },
  { value: "bolim_boshlighi", label: "Bo'lim boshlig'i" },
  { value: "xodim", label: "Xodim" },
  { value: "kuzatuvchi", label: "Kuzatuvchi" },
];

const ALL = "__all__";
const PAGE_SIZE = 30;

function formatDateTime(iso?: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("uz-UZ", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function AdminTaskHistoryGrantsPage() {
  const qc = useQueryClient();
  const [page, setPage] = useState(1);
  const [granteeType, setGranteeType] = useState<string>(ALL);
  const [granteeId, setGranteeId] = useState<string>(ALL);
  const [searchRaw, setSearchRaw] = useState("");
  const search = useDebounce(searchRaw, 250);
  const [revokeError, setRevokeError] = useState<string | null>(null);

  const { data: users } = useQuery({
    queryKey: ["users", "active"],
    queryFn: () =>
      usersApi.list({ is_active: true }).then((r) => r.data as User[]),
  });

  const params = useMemo(() => {
    const p: Record<string, unknown> = { page, page_size: PAGE_SIZE };
    if (granteeType !== ALL) p.grantee_type = granteeType;
    if (granteeId !== ALL) p.grantee_id = granteeId;
    if (search.trim()) p.search = search.trim();
    return p;
  }, [page, granteeType, granteeId, search]);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["admin", "task-history-grants", params],
    queryFn: () =>
      adminTaskHistoryGrantsApi
        .list(params)
        .then((r) => r.data as TaskHistoryGrantAdminList),
    placeholderData: keepPreviousData,
  });

  const revoke = useMutation({
    mutationFn: ({ taskId, grantId }: { taskId: string; grantId: string }) =>
      adminTaskHistoryGrantsApi.revoke(taskId, grantId),
    onSuccess: () => {
      setRevokeError(null);
      qc.invalidateQueries({ queryKey: ["admin", "task-history-grants"] });
    },
    onError: (err) => {
      setRevokeError(
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Bekor qilib bo'lmadi",
      );
    },
  });

  const totalPages = data
    ? Math.max(1, Math.ceil(data.total / data.page_size))
    : 1;

  // projects-g8yb: grantee selector contents depend on the selected type.
  // Switching type clears the id so we don't send a stale role value as a
  // user UUID (or vice versa).
  function onGranteeTypeChange(next: string) {
    setGranteeType(next);
    setGranteeId(ALL);
    setPage(1);
  }

  return (
    <div className="p-4 sm:p-6 space-y-4">
      <div className="flex items-center gap-2">
        <Link href="/admin">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <ArrowLeft className="h-4 w-4" />
          </Button>
        </Link>
        <div className="flex-1">
          <h1 className="text-xl sm:text-2xl font-bold">
            Topshiriq tarixiga ruxsat
          </h1>
          <p className="text-xs text-muted-foreground">
            Topshiriq tarixini ko'rish uchun berilgan ruxsatlar — har bir
            yozuvni alohida bekor qilish mumkin (faqat Super admin)
          </p>
        </div>
      </div>

      <Card className="p-3 sm:p-4 space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          <div className="space-y-1">
            <Label className="text-xs">Topshiriq nomi</Label>
            <Input
              placeholder="qidirish..."
              value={searchRaw}
              onChange={(e) => {
                setSearchRaw(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <div className="space-y-1">
            <Label className="text-xs">Ruxsat turi</Label>
            <Select value={granteeType} onValueChange={onGranteeTypeChange}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL}>Barchasi</SelectItem>
                <SelectItem value="user">Foydalanuvchi</SelectItem>
                <SelectItem value="role">Rol</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1">
            <Label className="text-xs">Kim uchun</Label>
            <Select
              value={granteeId}
              onValueChange={(v) => {
                setGranteeId(v);
                setPage(1);
              }}
              disabled={granteeType === ALL}
            >
              <SelectTrigger>
                <SelectValue
                  placeholder={
                    granteeType === ALL ? "Avval turini tanlang" : "Tanlang"
                  }
                />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL}>Barchasi</SelectItem>
                {granteeType === "user"
                  ? (users ?? []).map((u) => (
                      <SelectItem key={u.id} value={u.id}>
                        {u.full_name} ({u.email})
                      </SelectItem>
                    ))
                  : ROLE_OPTIONS.map((r) => (
                      <SelectItem key={r.value} value={r.value}>
                        {r.label}
                      </SelectItem>
                    ))}
              </SelectContent>
            </Select>
          </div>
        </div>
      </Card>

      {revokeError && (
        <Card className="p-3 border-destructive/40 bg-destructive/5 text-sm text-destructive">
          {revokeError}
        </Card>
      )}

      <Card className="overflow-hidden">
        <div className="px-3 py-2 text-xs text-muted-foreground border-b flex items-center justify-between">
          <span>
            Jami: {data?.total ?? 0}
            {isFetching && " · yuklanmoqda..."}
          </span>
          <span>
            Sahifa {data?.page ?? page} / {totalPages}
          </span>
        </div>
        <ul className="divide-y">
          {isLoading ? (
            Array.from({ length: 6 }).map((_, i) => (
              <li key={i} className="p-3">
                <Skeleton className="h-5 w-full mb-2" />
                <Skeleton className="h-4 w-2/3" />
              </li>
            ))
          ) : (data?.items ?? []).length === 0 ? (
            <li className="p-8 text-center text-sm text-muted-foreground">
              Ruxsat topilmadi
            </li>
          ) : (
            data!.items.map((g) => (
              <li
                key={g.id}
                className="p-3 flex items-start gap-3 hover:bg-muted/40"
              >
                <div className="p-1.5 rounded-md bg-primary/10 text-primary mt-0.5">
                  {g.grantee_type === "user" ? (
                    <UserIcon className="h-4 w-4" />
                  ) : (
                    <UsersRound className="h-4 w-4" />
                  )}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap mb-0.5">
                    <Badge
                      variant="secondary"
                      className={
                        g.grantee_type === "user"
                          ? "bg-blue-100 text-blue-700"
                          : "bg-violet-100 text-violet-700"
                      }
                    >
                      {g.grantee_type === "user" ? "Foydalanuvchi" : "Rol"}
                    </Badge>
                    <span className="font-medium text-sm">
                      {g.grantee_label}
                    </span>
                    {g.grantee_email && (
                      <span className="text-xs text-muted-foreground truncate">
                        {g.grantee_email}
                      </span>
                    )}
                  </div>
                  <p className="text-sm truncate">
                    <span className="text-muted-foreground">Topshiriq:</span>{" "}
                    {g.task_title}
                  </p>
                  <p className="text-xs text-muted-foreground mt-0.5 flex items-center gap-1.5 flex-wrap">
                    <ShieldCheck className="h-3 w-3" />
                    {g.granter_name ?? g.granter_email ?? "—"} ·{" "}
                    {formatDateTime(g.granted_at)}
                  </p>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label="Bekor qilish"
                  disabled={revoke.isPending}
                  onClick={() =>
                    revoke.mutate({ taskId: g.task_id, grantId: g.id })
                  }
                >
                  <Trash2 className="h-4 w-4 text-destructive" />
                </Button>
              </li>
            ))
          )}
        </ul>
      </Card>

      {totalPages > 1 && (
        <div className="flex items-center justify-end gap-2">
          <Button
            variant="outline"
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            Oldingi
          </Button>
          <Button
            variant="outline"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
          >
            Keyingi
          </Button>
        </div>
      )}
    </div>
  );
}
