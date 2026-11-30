"use client";
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { tasksApi, usersApi } from "@hokimiyat/shared/api";
import type { TaskHistoryGrant, User, Role, GranteeType } from "@hokimiyat/shared/types";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";

const ROLE_LABEL: Record<Role, string> = {
  super_admin: "Super admin",
  rahbar: "Rahbar",
  bolim_boshlighi: "Bo'lim boshlig'i",
  reviewer: "Reviewer",
  xodim: "Xodim",
  kuzatuvchi: "Kuzatuvchi",
};

const ALL_ROLES: Role[] = ["rahbar", "bolim_boshlighi", "xodim", "kuzatuvchi"];

export function TaskHistoryGrantsDialog({
  taskId,
  open,
  onOpenChange,
}: {
  taskId: string;
  open: boolean;
  onOpenChange: (v: boolean) => void;
}) {
  const qc = useQueryClient();
  const [granteeType, setGranteeType] = useState<GranteeType>("user");
  const [granteeId, setGranteeId] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  const { data: grants, isLoading } = useQuery({
    queryKey: ["task", taskId, "history-grants"],
    queryFn: () =>
      tasksApi.listHistoryGrants(taskId).then((r) => r.data as TaskHistoryGrant[]),
    enabled: open,
  });

  const { data: users } = useQuery({
    queryKey: ["users", "all"],
    queryFn: () => usersApi.list().then((r) => r.data as User[]),
    enabled: open && granteeType === "user",
    staleTime: 60_000,
  });
  const userList: User[] = users ?? [];

  const addMutation = useMutation({
    mutationFn: () =>
      tasksApi.createHistoryGrant(taskId, {
        grantee_type: granteeType,
        grantee_id: granteeId,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["task", taskId, "history-grants"] });
      qc.invalidateQueries({ queryKey: ["task", taskId, "history-can-view"] });
      setGranteeId("");
      setError(null);
    },
    onError: (e: unknown) => {
      const d = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(d ?? "Xatolik");
    },
  });

  const removeMutation = useMutation({
    mutationFn: (grantId: string) => tasksApi.deleteHistoryGrant(taskId, grantId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["task", taskId, "history-grants"] });
      qc.invalidateQueries({ queryKey: ["task", taskId, "history-can-view"] });
    },
  });

  function onTypeChange(v: string) {
    setGranteeType(v as GranteeType);
    setGranteeId("");
    setError(null);
  }

  function granteeLabel(g: TaskHistoryGrant): string {
    if (g.grantee_type === "role") return ROLE_LABEL[g.grantee_id as Role] ?? g.grantee_id;
    const u = userList.find((x) => x.id === g.grantee_id);
    return u ? `${u.full_name} (${u.email})` : g.grantee_id;
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Tarixga kirishni boshqarish</DialogTitle>
          <DialogDescription>
            Foydalanuvchi yoki rolga ushbu topshiriq tarixini ko'rish huquqini bering.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="rounded-md border p-3 space-y-3">
            <h4 className="text-sm font-semibold">Yangi kirish huquqi</h4>
            <div className="grid grid-cols-2 gap-2">
              <Select value={granteeType} onValueChange={onTypeChange}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="user">Foydalanuvchi</SelectItem>
                  <SelectItem value="role">Rol</SelectItem>
                </SelectContent>
              </Select>

              {granteeType === "role" ? (
                <Select value={granteeId} onValueChange={setGranteeId}>
                  <SelectTrigger>
                    <SelectValue placeholder="Rol tanlang" />
                  </SelectTrigger>
                  <SelectContent>
                    {ALL_ROLES.map((r) => (
                      <SelectItem key={r} value={r}>
                        {ROLE_LABEL[r]}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              ) : (
                <Select value={granteeId} onValueChange={setGranteeId}>
                  <SelectTrigger>
                    <SelectValue placeholder="Foydalanuvchi" />
                  </SelectTrigger>
                  <SelectContent>
                    {userList.map((u) => (
                      <SelectItem key={u.id} value={u.id}>
                        {u.full_name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
            </div>

            <Button
              size="sm"
              loading={addMutation.isPending}
              disabled={!granteeId}
              onClick={() => addMutation.mutate()}
              className="gap-1"
            >
              <MSIcon name="add" className="h-4 w-4" /> Qo'shish
            </Button>
            {error && (
              <p className="text-xs text-destructive bg-destructive/10 border border-destructive/30 rounded px-2 py-1">
                {error}
              </p>
            )}
          </div>

          <div>
            <h4 className="text-sm font-semibold mb-2">Mavjud huquqlar</h4>
            {isLoading ? (
              <Skeleton className="h-16 w-full" />
            ) : grants && grants.length > 0 ? (
              <ul className="space-y-1.5">
                {grants.map((g) => (
                  <li
                    key={g.id}
                    className="flex items-center gap-2 px-2 py-1.5 border rounded-md text-sm"
                  >
                    <Badge variant="outline" className="shrink-0">
                      {g.grantee_type === "user" ? "Foydalanuvchi" : "Rol"}
                    </Badge>
                    <span className="flex-1 truncate">{granteeLabel(g)}</span>
                    <span className="text-xs text-muted-foreground">
                      {new Date(g.granted_at).toLocaleDateString("uz-UZ")}
                    </span>
                    <Button
                      variant="ghost"
                      size="icon"
                      loading={removeMutation.isPending}
                      onClick={() => removeMutation.mutate(g.id)}
                    >
                      <MSIcon name="delete" className="h-4 w-4 text-destructive" />
                    </Button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">Huquq berilmagan.</p>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
