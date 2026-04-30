"use client";
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock, ShieldOff } from "lucide-react";
import { adminUsersApi, usersApi } from "@hokimiyat/shared/api";
import type { User } from "@hokimiyat/shared/types";
import { useAuthStore } from "@/store/authStore";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

// TASK_FLOW.md §10 — admin screen to inspect and release repeat-offender
// assignment locks. Auto-lock fires from the escalation engine; only
// super_admin / rahbar can clear it.
export default function AssignmentLocksPage() {
  const me = useAuthStore((s) => s.user);
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);

  const canManage =
    me?.role === "super_admin" || me?.role === "rahbar";

  const { data, isLoading } = useQuery({
    queryKey: ["admin", "users", "for-locks"],
    queryFn: () => usersApi.list({ is_active: true }).then((r) => r.data as User[]),
    enabled: canManage,
  });

  const lockedUsers = useMemo(
    () => (data ?? []).filter((u) => u.assignment_locked),
    [data],
  );

  const unlockMut = useMutation({
    mutationFn: (userId: string) => adminUsersApi.unlockAssignments(userId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin", "users", "for-locks"] });
      qc.invalidateQueries({ queryKey: ["users"] });
      setError(null);
    },
    onError: (err: unknown) => {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(detail ?? "Xatolik");
    },
  });

  if (!canManage) {
    return (
      <div className="p-6">
        <Card>
          <CardContent className="p-6 text-sm text-muted-foreground">
            Bu sahifani faqat super_admin yoki rahbar ko'rishi mumkin.
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6 space-y-4">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold flex items-center gap-2">
          <Lock className="h-5 w-5" />
          Topshiriq qulflari
        </h1>
        <p className="text-xs text-muted-foreground mt-1">
          TASK_FLOW §10: takroriy eskalatsiya natijasida yangi topshiriq
          qabul qila olmaydigan xodimlar. Qulfni qo'lda yechish kerak.
        </p>
      </div>

      {error && (
        <Card className="border-destructive/40">
          <CardContent className="p-3 text-sm text-destructive">{error}</CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-sm text-muted-foreground">
            Qulflangan xodimlar ({lockedUsers.length})
          </CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="space-y-2">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : lockedUsers.length === 0 ? (
            <p className="text-sm text-muted-foreground py-6 text-center">
              Qulflangan xodimlar yo'q
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Xodim</TableHead>
                  <TableHead>Email</TableHead>
                  <TableHead>Qulflandi</TableHead>
                  <TableHead>Sabab</TableHead>
                  <TableHead className="text-right">Amal</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {lockedUsers.map((u) => (
                  <TableRow key={u.id}>
                    <TableCell className="font-medium">{u.full_name}</TableCell>
                    <TableCell className="text-muted-foreground text-xs">
                      {u.email}
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      {u.locked_at
                        ? new Date(u.locked_at).toLocaleString("uz-UZ", {
                            dateStyle: "short",
                            timeStyle: "short",
                          })
                        : "—"}
                    </TableCell>
                    <TableCell className="text-xs max-w-xs">
                      {u.locked_reason ?? "—"}
                    </TableCell>
                    <TableCell className="text-right">
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={unlockMut.isPending}
                        onClick={() => unlockMut.mutate(u.id)}
                        className="gap-1"
                      >
                        <ShieldOff className="h-4 w-4" />
                        Qulfni yechish
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
