"use client";
import { useState } from "react";
import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import Link from "next/link";
import { MSIcon } from "@/components/ui/ms-icon";
import { adminTaskHistoryGrantsApi, usersApi } from "@hokimiyat/shared/api";
import type { TaskHistoryGlobalGrant, User } from "@hokimiyat/shared/types";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

// projects-g8yb: keep aligned with backend Role enum + _ROLE_LABEL_UZ map.
const ROLE_OPTIONS: { value: string; label: string }[] = [
  { value: "super_admin", label: "Super admin" },
  { value: "rahbar", label: "Rahbar" },
  { value: "bolim_boshlighi", label: "Bo'lim boshlig'i" },
  { value: "xodim", label: "Xodim" },
  { value: "kuzatuvchi", label: "Kuzatuvchi" },
];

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
  const [showAdd, setShowAdd] = useState(false);
  const [granteeType, setGranteeType] = useState<"user" | "role">("user");
  const [granteeId, setGranteeId] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  const { data: grants, isLoading } = useQuery({
    queryKey: ["admin", "task-history-global-grants"],
    queryFn: () =>
      adminTaskHistoryGrantsApi
        .list()
        .then((r) => r.data as TaskHistoryGlobalGrant[]),
  });

  const { data: users } = useQuery({
    queryKey: ["users", "active"],
    queryFn: () =>
      usersApi.list({ is_active: true }).then((r) => r.data as User[]),
    enabled: showAdd,
  });

  const create = useMutation({
    mutationFn: () =>
      adminTaskHistoryGrantsApi.create({
        grantee_type: granteeType,
        grantee_id: granteeId,
      }),
    onSuccess: () => {
      setError(null);
      setShowAdd(false);
      setGranteeId("");
      qc.invalidateQueries({
        queryKey: ["admin", "task-history-global-grants"],
      });
    },
    onError: (err) => {
      setError(asDetail(err));
    },
  });

  const revoke = useMutation({
    mutationFn: (grantId: string) =>
      adminTaskHistoryGrantsApi.revoke(grantId),
    onSuccess: () => {
      setError(null);
      qc.invalidateQueries({
        queryKey: ["admin", "task-history-global-grants"],
      });
    },
    onError: (err) => {
      setError(asDetail(err));
    },
  });

  function asDetail(err: unknown): string {
    return (
      (err as { response?: { data?: { detail?: string } } })?.response?.data
        ?.detail ?? "Xatolik"
    );
  }

  function onTypeChange(v: "user" | "role") {
    setGranteeType(v);
    setGranteeId("");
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
          <h1 className="text-xl sm:text-2xl font-bold">
            Topshiriq tarixiga ruxsat
          </h1>
          <p className="text-xs text-muted-foreground">
            Tanlangan foydalanuvchi yoki rol har qanday topshiriq tarixini
            ko'rishi mumkin (faqat Super admin)
          </p>
        </div>
        {!showAdd && (
          <Button type="button" onClick={() => setShowAdd(true)}>
            <MSIcon name="add" className="h-4 w-4 mr-1.5" />
            Ruxsat berish
          </Button>
        )}
      </div>

      {showAdd && (
        <Card className="p-3 sm:p-4 space-y-3">
          <div className="flex items-center justify-between">
            <p className="font-semibold text-sm">Yangi ruxsat</p>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Bekor qilish"
              onClick={() => {
                setShowAdd(false);
                setGranteeId("");
                setError(null);
              }}
            >
              <MSIcon name="close" className="h-4 w-4" />
            </Button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label className="text-xs">Tur</Label>
              <Select
                value={granteeType}
                onValueChange={(v) => onTypeChange(v as "user" | "role")}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="user">Foydalanuvchi</SelectItem>
                  <SelectItem value="role">Rol</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label className="text-xs">
                {granteeType === "user" ? "Foydalanuvchi" : "Rol"}
              </Label>
              <Select value={granteeId} onValueChange={setGranteeId}>
                <SelectTrigger>
                  <SelectValue placeholder="Tanlang" />
                </SelectTrigger>
                <SelectContent>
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
          <div className="flex items-center justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setShowAdd(false);
                setGranteeId("");
                setError(null);
              }}
            >
              Bekor qilish
            </Button>
            <Button
              type="button"
              loading={create.isPending}
              disabled={!granteeId}
              onClick={() => create.mutate()}
            >
              Saqlash
            </Button>
          </div>
        </Card>
      )}

      {error && (
        <Card className="p-3 border-destructive/40 bg-destructive/5 text-sm text-destructive">
          {error}
        </Card>
      )}

      <Card className="overflow-hidden">
        <ul className="divide-y">
          {isLoading ? (
            Array.from({ length: 4 }).map((_, i) => (
              <li key={i} className="p-3">
                <Skeleton className="h-5 w-2/3 mb-1" />
                <Skeleton className="h-4 w-1/2" />
              </li>
            ))
          ) : (grants ?? []).length === 0 ? (
            <li className="p-8 text-center text-sm text-muted-foreground">
              Hozircha ruxsatlar yo'q
            </li>
          ) : (
            grants!.map((g) => (
              <li
                key={g.id}
                className="p-3 flex items-start gap-3 hover:bg-muted/40"
              >
                <div className="p-1.5 rounded-md bg-primary/10 text-primary mt-0.5">
                  {g.grantee_type === "user" ? (
                    <MSIcon name="person" className="h-4 w-4" />
                  ) : (
                    <MSIcon name="group" className="h-4 w-4" />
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
                    <span className="font-medium text-sm truncate">
                      {g.grantee_label}
                    </span>
                    {g.grantee_email && (
                      <span className="text-xs text-muted-foreground truncate">
                        {g.grantee_email}
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-muted-foreground flex items-center gap-1.5 flex-wrap">
                    <MSIcon name="verified_user" className="h-3 w-3" />
                    {g.granter_name ?? g.granter_email ?? "—"} ·{" "}
                    {formatDateTime(g.granted_at)}
                  </p>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label="Bekor qilish"
                  loading={revoke.isPending}
                  onClick={() => revoke.mutate(g.id)}
                >
                  <MSIcon name="delete" className="h-4 w-4 text-destructive" />
                </Button>
              </li>
            ))
          )}
        </ul>
      </Card>
    </div>
  );
}
