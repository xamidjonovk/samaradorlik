"use client";
import { useMemo, useState } from "react";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { usersApi } from "@hokimiyat/shared/api";
import type { User } from "@hokimiyat/shared/types";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";

export default function ManualFcmUsersPage() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");

  const { data: users, isLoading } = useQuery({
    queryKey: ["users", "active"],
    queryFn: () =>
      usersApi.list({ is_active: true }).then((r) => r.data as User[]),
  });

  const mutation = useMutation({
    mutationFn: ({ id, allow }: { id: string; allow: boolean }) =>
      usersApi.setManualFcmPermission(id, allow),
    onMutate: async ({ id, allow }) => {
      await qc.cancelQueries({ queryKey: ["users", "active"] });
      const prev = qc.getQueryData<User[]>(["users", "active"]);
      qc.setQueryData<User[]>(["users", "active"], (old) =>
        (old ?? []).map((u) =>
          u.id === id ? { ...u, can_send_manual_fcm: allow } : u,
        ),
      );
      return { prev };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.prev) qc.setQueryData(["users", "active"], ctx.prev);
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["users", "active"] });
    },
  });

  const filtered = useMemo(() => {
    if (!users) return [];
    const needle = q.trim().toLowerCase();
    const base = needle
      ? users.filter(
          (u) =>
            u.full_name.toLowerCase().includes(needle) ||
            u.email.toLowerCase().includes(needle),
        )
      : users;
    return [...base].sort((a, b) => {
      const aOn = a.can_send_manual_fcm ? 1 : 0;
      const bOn = b.can_send_manual_fcm ? 1 : 0;
      if (aOn !== bOn) return bOn - aOn;
      return a.full_name.localeCompare(b.full_name);
    });
  }, [users, q]);

  return (
    <div className="p-4 sm:p-6 space-y-4 max-w-4xl">
      <div className="flex items-center gap-2">
        <Link href="/admin">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <MSIcon name="arrow_back" className="h-4 w-4" />
          </Button>
        </Link>
        <div>
          <h1 className="text-xl sm:text-2xl font-bold">
            Manual FCM ruxsati
          </h1>
          <p className="text-xs text-muted-foreground">
            Qaysi foydalanuvchilar manual push panelidan foydalanishi mumkin
          </p>
        </div>
      </div>

      <div className="relative">
        <MSIcon name="search" className="h-3.5 w-3.5 absolute left-2 top-1/2 -translate-y-1/2 text-muted-foreground" />
        <Input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Ism yoki email"
          className="pl-7"
        />
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      ) : (
        <div className="space-y-2">
          {filtered.map((u) => {
            const on = !!u.can_send_manual_fcm;
            const isSuper = u.role === "super_admin";
            return (
              <Card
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
                    {isSuper && (
                      <Badge className="bg-indigo-100 text-indigo-700 hover:bg-indigo-100 text-[10px]">
                        har doim ruxsat
                      </Badge>
                    )}
                    {on && !isSuper && (
                      <Badge className="bg-emerald-100 text-emerald-700 hover:bg-emerald-100 text-[10px]">
                        ruxsat berilgan
                      </Badge>
                    )}
                  </div>
                  <p className="text-[11px] text-muted-foreground truncate">
                    {u.email}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant={on ? "outline" : "default"}
                  loading={mutation.isPending}
                  disabled={isSuper}
                  onClick={() =>
                    mutation.mutate({ id: u.id, allow: !on })
                  }
                >
                  {isSuper
                    ? "super_admin"
                    : on
                      ? "Bekor qilish"
                      : "Ruxsat berish"}
                </Button>
              </Card>
            );
          })}
          {filtered.length === 0 && (
            <p className="text-xs text-muted-foreground p-4 text-center">
              Foydalanuvchilar topilmadi.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
