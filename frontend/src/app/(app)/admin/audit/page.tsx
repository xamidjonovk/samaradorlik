"use client";
import { useMemo, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { MSIcon } from "@/components/ui/ms-icon";
import { auditApi } from "@hokimiyat/shared/api";
import type { AuditLogList, AuditLogItem } from "@hokimiyat/shared/types";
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

const ENTITY_TYPES = [
  "task",
  "blocker",
  "user",
  "department",
  "deadline_request",
  "recurrence",
  "assignment_lock",
  "removal_request",
] as const;

const ACTIONS = [
  "created",
  "updated",
  "deleted",
  "status_changed",
  "assigned",
  "unassigned",
  "deadline_updated",
  "assignee_status_changed",
  "password_reset",
  "password_changed",
  "approved",
  "rejected",
] as const;

const ACTION_TONE: Record<string, string> = {
  password_reset: "bg-rose-100 text-rose-700",
  password_changed: "bg-amber-100 text-amber-700",
  deleted: "bg-rose-100 text-rose-700",
  rejected: "bg-rose-100 text-rose-700",
  approved: "bg-emerald-100 text-emerald-700",
  created: "bg-emerald-100 text-emerald-700",
  status_changed: "bg-blue-100 text-blue-700",
  assigned: "bg-violet-100 text-violet-700",
};

function formatDateTime(iso?: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("uz-UZ", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function actionIcon(action: string) {
  if (action === "password_reset" || action === "password_changed") {
    return <MSIcon name="key" className="h-4 w-4 text-rose-600" />;
  }
  if (action === "deleted" || action === "rejected") {
    return <MSIcon name="policy" className="h-4 w-4 text-rose-600" />;
  }
  return <MSIcon name="receipt_long" className="h-4 w-4 text-muted-foreground" />;
}

export default function AdminAuditPage() {
  const [page, setPage] = useState(1);
  const [entityType, setEntityType] = useState<string>("");
  const [action, setAction] = useState<string>("");
  const [entityId, setEntityId] = useState<string>("");
  const [userId, setUserId] = useState<string>("");
  const [from, setFrom] = useState<string>("");
  const [to, setTo] = useState<string>("");

  const params = useMemo(() => {
    const p: Record<string, unknown> = { page, page_size: 30 };
    if (entityType) p.entity_type = entityType;
    if (action) p.action = action;
    if (entityId.trim()) p.entity_id = entityId.trim();
    if (userId.trim()) p.user_id = userId.trim();
    if (from) p.from = new Date(from).toISOString();
    if (to) p.to = new Date(to).toISOString();
    return p;
  }, [page, entityType, action, entityId, userId, from, to]);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["admin-audit", params],
    queryFn: () => auditApi.list(params).then((r) => r.data as AuditLogList),
    placeholderData: keepPreviousData,
  });

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <div className="p-4 sm:p-6 space-y-4">
      <div className="flex items-center gap-2">
        <Link href="/admin">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <MSIcon name="arrow_back" className="h-4 w-4" />
          </Button>
        </Link>
        <div className="flex-1">
          <h1 className="text-xl sm:text-2xl font-bold">Audit jurnali</h1>
          <p className="text-xs text-muted-foreground">
            Tizimdagi barcha muhim hodisalar — parol almashtirish, status o&apos;zgarishi, deadline yangilanishi va boshqalar
          </p>
        </div>
      </div>

      <Card className="p-3 grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <div className="space-y-1.5">
          <Label className="text-xs">Obyekt turi</Label>
          <Select
            value={entityType || "__all__"}
            onValueChange={(v) => {
              setEntityType(v === "__all__" ? "" : v);
              setPage(1);
            }}
          >
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="__all__">Barchasi</SelectItem>
              {ENTITY_TYPES.map((e) => (
                <SelectItem key={e} value={e}>
                  {e}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs">Amal</Label>
          <Select
            value={action || "__all__"}
            onValueChange={(v) => {
              setAction(v === "__all__" ? "" : v);
              setPage(1);
            }}
          >
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="__all__">Barchasi</SelectItem>
              {ACTIONS.map((a) => (
                <SelectItem key={a} value={a}>
                  {a}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs">Entity ID</Label>
          <Input
            value={entityId}
            placeholder="UUID yoki ID"
            onChange={(e) => {
              setEntityId(e.target.value);
              setPage(1);
            }}
          />
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs">User ID (UUID)</Label>
          <Input
            value={userId}
            placeholder="—"
            onChange={(e) => {
              setUserId(e.target.value);
              setPage(1);
            }}
          />
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs">Boshlanish</Label>
          <Input
            type="datetime-local"
            value={from}
            onChange={(e) => {
              setFrom(e.target.value);
              setPage(1);
            }}
          />
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs">Tugash</Label>
          <Input
            type="datetime-local"
            value={to}
            onChange={(e) => {
              setTo(e.target.value);
              setPage(1);
            }}
          />
        </div>
      </Card>

      <div className="flex flex-wrap gap-1.5">
        <Button
          size="sm"
          variant={action === "password_reset" ? "default" : "outline"}
          onClick={() => {
            setAction(action === "password_reset" ? "" : "password_reset");
            setEntityType(action === "password_reset" ? entityType : "user");
            setPage(1);
          }}
        >
          Parol qayta tiklash
        </Button>
        <Button
          size="sm"
          variant={action === "password_changed" ? "default" : "outline"}
          onClick={() => {
            setAction(action === "password_changed" ? "" : "password_changed");
            setEntityType(action === "password_changed" ? entityType : "user");
            setPage(1);
          }}
        >
          Parol o&apos;zgartirildi
        </Button>
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <Card key={i} className="p-3">
              <Skeleton className="h-4 w-60 mb-2" />
              <Skeleton className="h-3 w-full" />
            </Card>
          ))}
        </div>
      ) : data?.items.length === 0 ? (
        <Card className="p-6 text-center text-sm text-muted-foreground">
          <MSIcon name="receipt_long" className="mx-auto h-6 w-6 mb-2 opacity-50" />
          Filtr bo&apos;yicha hech narsa topilmadi
        </Card>
      ) : (
        <div className="space-y-2">
          {data?.items.map((row: AuditLogItem) => (
            <Card key={row.id} className="p-3">
              <div className="flex items-start gap-3">
                <div className="pt-0.5">{actionIcon(row.action)}</div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <Badge
                      className={`text-[10px] ${
                        ACTION_TONE[row.action] ?? "bg-muted text-foreground"
                      }`}
                    >
                      {row.action}
                    </Badge>
                    <Badge variant="secondary" className="text-[10px] font-mono">
                      {row.entity_type}
                    </Badge>
                    <span className="text-[11px] font-mono text-muted-foreground truncate">
                      {row.entity_id}
                    </span>
                  </div>
                  <div className="text-xs mt-1">
                    <span className="font-medium">
                      {row.user_full_name ?? row.user_email ?? "—"}
                    </span>
                    {row.user_email && row.user_full_name && (
                      <span className="text-muted-foreground"> ({row.user_email})</span>
                    )}
                    {row.ip_address && (
                      <span className="text-muted-foreground font-mono"> · {row.ip_address}</span>
                    )}
                  </div>
                  <p className="text-[11px] text-muted-foreground mt-1">
                    {formatDateTime(row.created_at)}
                  </p>
                  {(row.old_data || row.new_data) && (
                    <details className="mt-2">
                      <summary className="text-[11px] text-muted-foreground cursor-pointer hover:text-foreground">
                        Tafsilotlar
                      </summary>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 mt-1.5">
                        {row.old_data && (
                          <pre className="text-[10px] bg-muted/50 rounded p-2 overflow-x-auto">
                            <span className="text-rose-700 font-semibold">old:</span>{"\n"}
                            {JSON.stringify(row.old_data, null, 2)}
                          </pre>
                        )}
                        {row.new_data && (
                          <pre className="text-[10px] bg-muted/50 rounded p-2 overflow-x-auto">
                            <span className="text-emerald-700 font-semibold">new:</span>{"\n"}
                            {JSON.stringify(row.new_data, null, 2)}
                          </pre>
                        )}
                      </div>
                    </details>
                  )}
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {data && data.total > data.page_size && (
        <div className="flex items-center justify-between pt-2">
          <span className="text-xs text-muted-foreground">
            Sahifa {data.page} / {totalPages} · jami {data.total}
            {isFetching && " · yuklanmoqda..."}
          </span>
          <div className="flex gap-1.5">
            <Button
              size="sm"
              variant="outline"
              disabled={page <= 1 || isFetching}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Oldingi
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={page >= totalPages || isFetching}
              onClick={() => setPage((p) => p + 1)}
            >
              Keyingi
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
