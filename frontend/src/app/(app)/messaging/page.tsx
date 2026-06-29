"use client";
import { useMemo, useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import {
  departmentsApi,
  notificationsApi,
  usersApi,
} from "@hokimiyat/shared/api";
import type { Department, User } from "@hokimiyat/shared/types";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuthStore } from "@/store/authStore";
import { useHasPermission } from "@/hooks/use-permissions";

type ManualSendResponse = {
  recipient_count: number;
  user_ids: string[];
};

export default function MessagingPage() {
  const { user } = useAuthStore();
  const canFcm = useHasPermission("admin:fcm");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [deptIds, setDeptIds] = useState<Set<string>>(new Set());
  const [userIds, setUserIds] = useState<Set<string>>(new Set());
  const [userQuery, setUserQuery] = useState("");
  const [result, setResult] = useState<ManualSendResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Keep can_send_manual_fcm as user-level override; admin:fcm is the role permission
  const allowed = canFcm || !!user?.can_send_manual_fcm;

  const { data: departments, isLoading: deptsLoading } = useQuery({
    queryKey: ["departments"],
    queryFn: () => departmentsApi.list().then((r) => r.data as Department[]),
    enabled: !!allowed,
  });

  const { data: users, isLoading: usersLoading } = useQuery({
    queryKey: ["users", "active"],
    queryFn: () =>
      usersApi
        .list({ is_active: true })
        .then((r) => r.data as User[]),
    enabled: !!allowed,
  });

  const filteredUsers = useMemo(() => {
    if (!users) return [];
    const q = userQuery.trim().toLowerCase();
    if (!q) return users;
    return users.filter(
      (u) =>
        u.full_name.toLowerCase().includes(q) ||
        u.email.toLowerCase().includes(q),
    );
  }, [users, userQuery]);

  const selectedUsersFromDepts = useMemo(() => {
    if (!users || deptIds.size === 0) return new Set<string>();
    return new Set(
      users
        .filter((u) => u.department_id && deptIds.has(u.department_id))
        .map((u) => u.id),
    );
  }, [users, deptIds]);

  const totalRecipients = useMemo(() => {
    const s = new Set(selectedUsersFromDepts);
    userIds.forEach((id) => s.add(id));
    return s.size;
  }, [selectedUsersFromDepts, userIds]);

  const mutation = useMutation({
    mutationFn: () =>
      notificationsApi
        .manualSend({
          title: title.trim(),
          body: body.trim(),
          user_ids: Array.from(userIds),
          department_ids: Array.from(deptIds),
        })
        .then((r) => r.data as ManualSendResponse),
    onMutate: () => {
      setError(null);
      setResult(null);
    },
    onSuccess: (data) => {
      setResult(data);
      setTitle("");
      setBody("");
      setDeptIds(new Set());
      setUserIds(new Set());
    },
    onError: (err: unknown) => {
      const detail =
        (err as { response?: { data?: { detail?: string } } }).response?.data
          ?.detail ?? "Yuborishda xatolik";
      setError(typeof detail === "string" ? detail : JSON.stringify(detail));
    },
  });

  if (!allowed) {
    return (
      <div className="p-6">
        <Card className="p-6">
          <p className="text-sm text-muted-foreground">
            Sizda ushbu panelga ruxsat yo&apos;q.
          </p>
        </Card>
      </div>
    );
  }

  const canSubmit =
    title.trim().length > 0 &&
    body.trim().length > 0 &&
    totalRecipients > 0 &&
    !mutation.isPending;

  function toggleDept(id: string) {
    setDeptIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleUser(id: string) {
    setUserIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  return (
    <div className="p-4 sm:p-6 space-y-4 max-w-5xl">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold">
          Manual push xabarlari
        </h1>
        <p className="text-xs text-muted-foreground">
          Tanlangan foydalanuvchilar yoki butun bo&apos;limlarga FCM push
          jo&apos;natish
        </p>
      </div>

      <Card className="p-4 space-y-3">
        <div className="space-y-1.5">
          <Label className="text-xs" htmlFor="msg-title">
            Sarlavha
          </Label>
          <Input
            id="msg-title"
            maxLength={255}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Masalan: Shoshilinch yig'ilish"
          />
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs" htmlFor="msg-body">
            Matn
          </Label>
          <Textarea
            id="msg-body"
            maxLength={2000}
            rows={4}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Xabar matni..."
          />
        </div>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
        <Card className="p-4 space-y-3">
          <div className="flex items-center justify-between">
            <Label className="text-sm font-semibold">
              Bo&apos;limlar{" "}
              <span className="text-muted-foreground font-normal">
                ({deptIds.size})
              </span>
            </Label>
            {deptIds.size > 0 && (
              <Button
                size="sm"
                variant="ghost"
                onClick={() => setDeptIds(new Set())}
              >
                Tozalash
              </Button>
            )}
          </div>
          <p className="text-[11px] text-muted-foreground">
            Bo&apos;lim tanlansa, uning barcha faol xodimlari qo&apos;shiladi.
          </p>
          {deptsLoading ? (
            <div className="space-y-2">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-8 w-full" />
              ))}
            </div>
          ) : (
            <div className="space-y-1 max-h-80 overflow-y-auto">
              {(departments ?? []).map((d) => {
                const checked = deptIds.has(d.id);
                return (
                  <label
                    key={d.id}
                    className="flex items-center gap-2 px-2 py-1.5 rounded hover:bg-muted/40 cursor-pointer"
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleDept(d.id)}
                    />
                    <span className="text-sm flex-1">{d.name}</span>
                    {d.code && (
                      <Badge variant="secondary" className="text-[10px]">
                        {d.code}
                      </Badge>
                    )}
                  </label>
                );
              })}
              {(departments ?? []).length === 0 && (
                <p className="text-xs text-muted-foreground">
                  Bo&apos;limlar topilmadi.
                </p>
              )}
            </div>
          )}
        </Card>

        <Card className="p-4 space-y-3">
          <div className="flex items-center justify-between">
            <Label className="text-sm font-semibold">
              Foydalanuvchilar{" "}
              <span className="text-muted-foreground font-normal">
                ({userIds.size})
              </span>
            </Label>
            {userIds.size > 0 && (
              <Button
                size="sm"
                variant="ghost"
                onClick={() => setUserIds(new Set())}
              >
                Tozalash
              </Button>
            )}
          </div>
          <div className="relative">
            <MSIcon name="search" className="h-3.5 w-3.5 absolute left-2 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={userQuery}
              onChange={(e) => setUserQuery(e.target.value)}
              placeholder="Ism yoki email bo'yicha qidirish"
              className="pl-7"
            />
          </div>
          {usersLoading ? (
            <div className="space-y-2">
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-8 w-full" />
              ))}
            </div>
          ) : (
            <div className="space-y-1 max-h-80 overflow-y-auto">
              {filteredUsers.map((u) => {
                const checked = userIds.has(u.id);
                const viaDept = selectedUsersFromDepts.has(u.id);
                return (
                  <label
                    key={u.id}
                    className="flex items-center gap-2 px-2 py-1.5 rounded hover:bg-muted/40 cursor-pointer"
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleUser(u.id)}
                    />
                    <div className="flex-1 min-w-0">
                      <p className="text-sm truncate">{u.full_name}</p>
                      <p className="text-[10px] text-muted-foreground truncate">
                        {u.email}
                      </p>
                    </div>
                    {viaDept && (
                      <Badge
                        variant="secondary"
                        className="text-[10px] shrink-0"
                      >
                        bo&apos;limdan
                      </Badge>
                    )}
                  </label>
                );
              })}
              {filteredUsers.length === 0 && (
                <p className="text-xs text-muted-foreground">
                  Foydalanuvchilar topilmadi.
                </p>
              )}
            </div>
          )}
        </Card>
      </div>

      <Card className="p-4 flex flex-col sm:flex-row sm:items-center gap-3 sm:justify-between">
        <div>
          <p className="text-sm">
            Umumiy qabul qiluvchilar:{" "}
            <span className="font-bold">{totalRecipients}</span>
          </p>
          <p className="text-[11px] text-muted-foreground">
            Bo&apos;lim va foydalanuvchilar birlashtirilib, takrorlanmaydi.
          </p>
        </div>
        <Button
          loading={mutation.isPending}
          disabled={!(title.trim().length > 0 && body.trim().length > 0 && totalRecipients > 0)}
          onClick={() => mutation.mutate()}
          className="sm:w-auto"
        >
          {mutation.isPending ? (
            "Yuborilmoqda..."
          ) : (
            <>
              <MSIcon name="send" className="h-4 w-4 mr-2" />
              Yuborish
            </>
          )}
        </Button>
      </Card>

      {result && (
        <Card className="p-3 bg-emerald-50 border-emerald-200">
          <p className="text-sm text-emerald-800 flex items-center gap-2">
            <MSIcon name="check" className="h-4 w-4" />
            {result.recipient_count} foydalanuvchiga push navbatga
            qo&apos;yildi.
          </p>
        </Card>
      )}

      {error && (
        <Card className="p-3 bg-destructive/10 border-destructive/30">
          <p className="text-sm text-destructive">{error}</p>
        </Card>
      )}
    </div>
  );
}
