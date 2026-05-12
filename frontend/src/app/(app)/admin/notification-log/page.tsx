"use client";
import { useMemo, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { MSIcon } from "@/components/ui/ms-icon";
import { notificationsApi } from "@hokimiyat/shared/api";
import type { AdminNotificationLog } from "@hokimiyat/shared/types";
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

type ReadFilter = "all" | "read" | "unread";
type Category = "all" | "auto" | "manual";

const MANUAL_BROADCAST = "manual.broadcast";

const EVENT_TYPES = [
  "task_assigned",
  "task_status_changed",
  "task_completed",
  "deadline_48h",
  "deadline_24h",
  "deadline_missed",
  "blocker_created",
  "blocker_resolved",
  "new_comment",
  "weekly_digest",
  "score_changed",
  "deadline_request_created",
  "deadline_request_approved",
  "deadline_request_rejected",
  "report_ready",
  MANUAL_BROADCAST,
] as const;

const EVENT_LABELS: Record<string, string> = {
  task_assigned: "Topshiriq berildi",
  task_status_changed: "Status o'zgardi",
  task_completed: "Topshiriq bajarildi",
  deadline_48h: "Deadline 48 soat",
  deadline_24h: "Deadline 24 soat",
  deadline_missed: "Deadline o'tdi",
  blocker_created: "Blocker ochildi",
  blocker_resolved: "Blocker yopildi",
  new_comment: "Yangi izoh",
  weekly_digest: "Haftalik xulosa",
  score_changed: "Ball o'zgardi",
  deadline_request_created: "Deadline so'rovi",
  deadline_request_approved: "So'rov tasdiqlandi",
  deadline_request_rejected: "So'rov rad etildi",
  report_ready: "Hisobot tayyor",
  [MANUAL_BROADCAST]: "Qo'lda yuborilgan",
};

function formatDateTime(iso?: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("uz-UZ", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function readLatency(createdAt: string, readAt: string | null): string {
  if (!readAt) return "—";
  const ms = new Date(readAt).getTime() - new Date(createdAt).getTime();
  if (ms < 60_000) return `${Math.round(ms / 1000)}s`;
  if (ms < 3_600_000) return `${Math.round(ms / 60_000)}m`;
  if (ms < 86_400_000) return `${Math.round(ms / 3_600_000)}h`;
  return `${Math.round(ms / 86_400_000)}d`;
}

export default function AdminNotificationLogPage() {
  const [page, setPage] = useState(1);
  const [readFilter, setReadFilter] = useState<ReadFilter>("all");
  const [category, setCategory] = useState<Category>("all");
  const [eventType, setEventType] = useState<string>("");
  const [userId, setUserId] = useState<string>("");

  const params = useMemo(() => {
    const p: Record<string, unknown> = { page, page_size: 30 };
    if (readFilter === "read") p.is_read = true;
    if (readFilter === "unread") p.is_read = false;
    if (eventType) p.event_type = eventType;
    else if (category !== "all") p.category = category;
    if (userId.trim()) p.user_id = userId.trim();
    return p;
  }, [page, readFilter, category, eventType, userId]);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["admin-notification-log", params],
    queryFn: () =>
      notificationsApi.adminLog(params).then((r) => r.data as AdminNotificationLog),
    placeholderData: keepPreviousData,
  });

  const readRate = useMemo(() => {
    if (!data || data.total === 0) return 0;
    return Math.round((data.read / (data.read + data.unread || 1)) * 100);
  }, [data]);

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
          <h1 className="text-xl sm:text-2xl font-bold">
            Bildirishnomalar jurnali
          </h1>
          <p className="text-xs text-muted-foreground">
            Tizim bo&apos;yicha yuborilgan barcha in-app bildirishnomalar va o&apos;qilish holati
          </p>
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <Card className="p-3">
          <p className="text-xs text-muted-foreground">Jami</p>
          <p className="text-xl font-bold">{data?.total ?? "—"}</p>
        </Card>
        <Card className="p-3">
          <p className="text-xs text-muted-foreground">O&apos;qilgan</p>
          <p className="text-xl font-bold text-emerald-600">{data?.read ?? "—"}</p>
        </Card>
        <Card className="p-3">
          <p className="text-xs text-muted-foreground">O&apos;qilmagan</p>
          <p className="text-xl font-bold text-rose-600">{data?.unread ?? "—"}</p>
        </Card>
        <Card className="p-3">
          <p className="text-xs text-muted-foreground">O&apos;qilish foizi</p>
          <p className="text-xl font-bold">{data ? `${readRate}%` : "—"}</p>
        </Card>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {(
          [
            { k: "all", label: "Barchasi" },
            { k: "auto", label: "Tizim" },
            { k: "manual", label: "Qo'lda" },
          ] as { k: Category; label: string }[]
        ).map(({ k, label }) => (
          <Button
            key={k}
            size="sm"
            variant={category === k ? "default" : "outline"}
            onClick={() => {
              setCategory(k);
              setEventType("");
              setPage(1);
            }}
          >
            {label}
          </Button>
        ))}
      </div>

      <Card className="p-3 grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div className="space-y-1.5">
          <Label className="text-xs">Holati</Label>
          <Select
            value={readFilter}
            onValueChange={(v) => {
              setReadFilter(v as ReadFilter);
              setPage(1);
            }}
          >
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Barchasi</SelectItem>
              <SelectItem value="read">O&apos;qilgan</SelectItem>
              <SelectItem value="unread">O&apos;qilmagan</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs">Hodisa turi</Label>
          <Select
            value={eventType || "__all__"}
            onValueChange={(v) => {
              setEventType(v === "__all__" ? "" : v);
              setPage(1);
            }}
          >
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="__all__">Barchasi</SelectItem>
              {EVENT_TYPES.map((e) => (
                <SelectItem key={e} value={e}>
                  {EVENT_LABELS[e] ?? e}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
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
      </Card>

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
          <MSIcon name="mail" className="mx-auto h-6 w-6 mb-2 opacity-50" />
          Filtr bo&apos;yicha bildirishnoma topilmadi
        </Card>
      ) : (
        <div className="space-y-2">
          {data?.items.map((n) => (
            <Card
              key={n.id}
              className={`p-3 border-l-4 ${
                n.is_read ? "border-l-emerald-500" : "border-l-rose-500"
              }`}
            >
              <div className="flex items-start gap-3">
                <div className="pt-0.5">
                  {n.is_read ? (
                    <MSIcon name="check_circle" className="h-4 w-4 text-emerald-600" />
                  ) : (
                    <MSIcon name="circle" className="h-4 w-4 text-rose-500" />
                  )}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <p className="font-semibold text-sm truncate">{n.title}</p>
                    <Badge
                      variant="secondary"
                      className={`text-[10px] ${
                        n.type === MANUAL_BROADCAST
                          ? "bg-violet-100 text-violet-700 hover:bg-violet-100"
                          : "font-mono"
                      }`}
                    >
                      {EVENT_LABELS[n.type] ?? n.type}
                    </Badge>
                    {n.is_read ? (
                      <Badge className="bg-emerald-100 text-emerald-700 hover:bg-emerald-100">
                        O&apos;qilgan
                      </Badge>
                    ) : (
                      <Badge className="bg-rose-100 text-rose-700 hover:bg-rose-100">
                        O&apos;qilmagan
                      </Badge>
                    )}
                  </div>
                  <p className="text-xs text-muted-foreground mt-1 line-clamp-2">
                    {n.body}
                  </p>
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-muted-foreground mt-2">
                    <span>
                      <b>Qabul qiluvchi:</b> {n.user_full_name} ({n.user_email})
                    </span>
                    <span>
                      <b>Yuborilgan:</b> {formatDateTime(n.created_at)}
                    </span>
                    <span>
                      <b>O&apos;qilgan:</b> {formatDateTime(n.read_at)}
                    </span>
                    {n.is_read && (
                      <span>
                        <b>Kechikish:</b> {readLatency(n.created_at, n.read_at)}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {data && data.total > data.page_size && (
        <div className="flex items-center justify-between pt-2">
          <span className="text-xs text-muted-foreground">
            Sahifa {data.page} / {totalPages}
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
