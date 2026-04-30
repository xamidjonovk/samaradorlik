"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, UserMinus, X } from "lucide-react";
import { removalRequestsApi, tasksApi, usersApi } from "@hokimiyat/shared/api";
import type {
  ExecutorRemovalRequest,
  ExecutorRemovalRequestStatus,
  Task,
  User,
} from "@hokimiyat/shared/types";
import { useAuthStore } from "@/store/authStore";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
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

// TASK_FLOW.md §8 — task creator approves/rejects executor removal requests.
// Super_admin sees all; rahbar/bo'lim_boshlighi see ones they created.
const STATUS_OPTIONS: {
  value: ExecutorRemovalRequestStatus | "all";
  label: string;
}[] = [
  { value: "pending", label: "Kutilayotgan" },
  { value: "approved", label: "Tasdiqlangan" },
  { value: "rejected", label: "Rad etilgan" },
  { value: "cancelled", label: "Bekor qilingan" },
  { value: "all", label: "Barchasi" },
];

const STATUS_CLASS: Record<ExecutorRemovalRequestStatus, string> = {
  pending: "bg-amber-100 text-amber-800",
  approved: "bg-emerald-100 text-emerald-700",
  rejected: "bg-destructive/15 text-destructive",
  cancelled: "bg-slate-100 text-slate-600",
};

export default function RemovalRequestsAdminPage() {
  const me = useAuthStore((s) => s.user);
  const qc = useQueryClient();
  const [statusFilter, setStatusFilter] =
    useState<ExecutorRemovalRequestStatus | "all">("pending");
  const [decision, setDecision] = useState<{
    id: string;
    kind: "approve" | "reject";
  } | null>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  const canView =
    me?.role === "super_admin" ||
    me?.role === "rahbar" ||
    me?.role === "bolim_boshlighi";

  const { data: requests, isLoading } = useQuery({
    queryKey: ["admin", "removal-requests", statusFilter],
    queryFn: () =>
      removalRequestsApi
        .list(statusFilter === "all" ? undefined : { status: statusFilter })
        .then((r) => r.data as ExecutorRemovalRequest[]),
    enabled: canView,
  });

  const taskIds = Array.from(new Set((requests ?? []).map((r) => r.task_id)));
  const userIds = Array.from(
    new Set(
      (requests ?? []).flatMap((r) => [r.executor_id, r.decided_by ?? ""]),
    ),
  ).filter(Boolean);

  // Decoration queries — fetched once per visible page so the list shows
  // human-readable task titles and user names instead of raw UUIDs.
  const { data: tasks } = useQuery({
    queryKey: ["admin", "removal-requests", "tasks", taskIds],
    queryFn: async () => {
      const res = await Promise.all(
        taskIds.map((id) => tasksApi.get(id).then((r) => r.data as Task)),
      );
      return res;
    },
    enabled: canView && taskIds.length > 0,
  });
  const taskById = new Map((tasks ?? []).map((t) => [t.id, t] as const));

  const { data: users } = useQuery({
    queryKey: ["users"],
    queryFn: () => usersApi.list({ is_active: true }).then((r) => r.data as User[]),
    enabled: canView,
  });
  const userById = new Map((users ?? []).map((u) => [u.id, u] as const));

  const approveMut = useMutation({
    mutationFn: (args: { id: string; decision_reason?: string }) =>
      removalRequestsApi.approve(args.id, args.decision_reason),
    onSuccess: () => onDecisionSuccess(),
    onError: (err: unknown) => onErr(err),
  });
  const rejectMut = useMutation({
    mutationFn: (args: { id: string; decision_reason?: string }) =>
      removalRequestsApi.reject(args.id, args.decision_reason),
    onSuccess: () => onDecisionSuccess(),
    onError: (err: unknown) => onErr(err),
  });

  function onDecisionSuccess() {
    qc.invalidateQueries({ queryKey: ["admin", "removal-requests"] });
    qc.invalidateQueries({ queryKey: ["tasks"] });
    setDecision(null);
    setReason("");
    setError(null);
  }
  function onErr(err: unknown) {
    setError(
      (err as { response?: { data?: { detail?: string } } })?.response?.data
        ?.detail ?? "Xatolik",
    );
  }

  if (!canView) {
    return (
      <div className="p-6">
        <Card>
          <CardContent className="p-6 text-sm text-muted-foreground">
            Bu sahifa sizga ko'rinmaydi.
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6 space-y-4">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold flex items-center gap-2">
          <UserMinus className="h-5 w-5" />
          Olib tashlash so'rovlari
        </h1>
        <p className="text-xs text-muted-foreground mt-1">
          TASK_FLOW §8 — ijrochilar topshiriqdan olib tashlashni so'raydi;
          yaratuvchi yoki rahbar tasdiqlaydi.
        </p>
      </div>

      <Card>
        <CardContent className="p-3 flex items-center gap-2">
          <Label className="text-xs">Holat</Label>
          <Select
            value={statusFilter}
            onValueChange={(v) =>
              setStatusFilter(v as ExecutorRemovalRequestStatus | "all")
            }
          >
            <SelectTrigger className="w-[180px] h-9">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {STATUS_OPTIONS.map((o) => (
                <SelectItem key={o.value} value={o.value}>
                  {o.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </CardContent>
      </Card>

      {error && (
        <Card className="border-destructive/40">
          <CardContent className="p-3 text-sm text-destructive">{error}</CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-sm text-muted-foreground">
            So'rovlar ({requests?.length ?? 0})
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {isLoading ? (
            <>
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-20 w-full" />
            </>
          ) : (requests ?? []).length === 0 ? (
            <p className="text-sm text-muted-foreground py-6 text-center">
              So'rov yo'q
            </p>
          ) : (
            (requests ?? []).map((r) => {
              const task = taskById.get(r.task_id);
              const executor = userById.get(r.executor_id);
              const isPending = r.status === "pending";
              return (
                <div
                  key={r.id}
                  className="border rounded-md p-3 space-y-2"
                >
                  <div className="flex items-center gap-2 flex-wrap">
                    <Badge variant="secondary" className={STATUS_CLASS[r.status]}>
                      {
                        STATUS_OPTIONS.find((s) => s.value === r.status)?.label ??
                        r.status
                      }
                    </Badge>
                    <span className="text-sm font-medium">
                      {task?.title ?? r.task_id}
                    </span>
                    <span className="text-xs text-muted-foreground ml-auto">
                      {new Date(r.created_at).toLocaleString("uz-UZ", {
                        dateStyle: "short",
                        timeStyle: "short",
                      })}
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Ijrochi: <span className="font-medium">{executor?.full_name ?? r.executor_id}</span>
                  </p>
                  <p className="text-sm bg-muted/40 rounded px-2 py-1.5">
                    {r.reason}
                  </p>
                  {r.decision_reason && (
                    <p className="text-xs text-muted-foreground">
                      Qaror sababi: {r.decision_reason}
                    </p>
                  )}
                  {isPending && (
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        variant="default"
                        className="bg-emerald-600 hover:bg-emerald-700 gap-1"
                        onClick={() => {
                          setDecision({ id: r.id, kind: "approve" });
                          setReason("");
                        }}
                      >
                        <Check className="h-4 w-4" />
                        Tasdiqlash
                      </Button>
                      <Button
                        size="sm"
                        variant="destructive"
                        className="gap-1"
                        onClick={() => {
                          setDecision({ id: r.id, kind: "reject" });
                          setReason("");
                        }}
                      >
                        <X className="h-4 w-4" />
                        Rad etish
                      </Button>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </CardContent>
      </Card>

      <Dialog
        open={decision !== null}
        onOpenChange={(o) => !o && setDecision(null)}
      >
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>
              {decision?.kind === "approve"
                ? "So'rovni tasdiqlash"
                : "So'rovni rad etish"}
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="decision-reason" className="text-xs">
              {decision?.kind === "reject"
                ? "Rad etish sababi (majburiy)"
                : "Izoh (ixtiyoriy)"}
            </Label>
            <Textarea
              id="decision-reason"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              rows={3}
            />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDecision(null)}>
              Bekor
            </Button>
            <Button
              variant={decision?.kind === "approve" ? "default" : "destructive"}
              disabled={
                approveMut.isPending ||
                rejectMut.isPending ||
                (decision?.kind === "reject" && reason.trim().length < 3)
              }
              onClick={() => {
                if (!decision) return;
                const args = {
                  id: decision.id,
                  decision_reason: reason.trim() || undefined,
                };
                if (decision.kind === "approve") approveMut.mutate(args);
                else rejectMut.mutate(args);
              }}
            >
              Tasdiqlash
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
