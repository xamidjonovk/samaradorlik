"use client";
import { useMemo, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { MSIcon } from "@/components/ui/ms-icon";
import { notificationMonitoringApi } from "@hokimiyat/shared/api";
import type {
  NotificationSendLogItem,
  NotificationSendLogList,
  NotificationSendMetrics,
  NotificationSendOutcome,
  NotificationSendSource,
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

const SOURCES: Array<{ k: NotificationSendSource; label: string }> = [
  { k: "manual", label: "Qo'lda" },
  { k: "system", label: "Tizim" },
  { k: "scheduled", label: "Jadval" },
];

const OUTCOMES: Array<{ k: NotificationSendOutcome; label: string }> = [
  { k: "sent", label: "Yetkazildi" },
  { k: "partial", label: "Qisman" },
  { k: "failed", label: "Xatolik" },
  { k: "skipped", label: "O'tkazib yuborildi" },
  { k: "no_devices", label: "Qurilma yo'q" },
];

const SKIP_REASON_LABELS: Record<string, string> = {
  policy_disabled: "Siyosat o'chiq",
  user_muted: "Foydalanuvchi soqov",
  quiet_hours: "Tinch soatlar",
  no_devices: "Qurilma yo'q",
  fcm_not_configured: "FCM sozlanmagan",
};

const WINDOW_OPTIONS = [
  { hours: 1, label: "1 soat" },
  { hours: 24, label: "24 soat" },
  { hours: 24 * 7, label: "7 kun" },
  { hours: 24 * 30, label: "30 kun" },
];

function formatDateTime(iso?: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("uz-UZ", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function outcomeBadge(o: NotificationSendOutcome) {
  switch (o) {
    case "sent":
      return "bg-emerald-100 text-emerald-700 hover:bg-emerald-100";
    case "partial":
      return "bg-amber-100 text-amber-800 hover:bg-amber-100";
    case "failed":
      return "bg-rose-100 text-rose-700 hover:bg-rose-100";
    case "no_devices":
      return "bg-slate-100 text-slate-600 hover:bg-slate-100";
    case "skipped":
    default:
      return "bg-blue-100 text-blue-700 hover:bg-blue-100";
  }
}

function sourceLabel(s: NotificationSendSource) {
  return SOURCES.find((x) => x.k === s)?.label ?? s;
}

function outcomeLabel(o: NotificationSendOutcome) {
  return OUTCOMES.find((x) => x.k === o)?.label ?? o;
}

function pct(n: number) {
  return `${(n * 100).toFixed(2)}%`;
}

export default function AdminNotificationMonitoringPage() {
  const [windowHours, setWindowHours] = useState(24);
  const [page, setPage] = useState(1);
  const [source, setSource] = useState<NotificationSendSource | "">("");
  const [outcome, setOutcome] = useState<NotificationSendOutcome | "">("");
  const [eventType, setEventType] = useState<string>("");
  const [recipientUserId, setRecipientUserId] = useState<string>("");

  const metricsQ = useQuery({
    queryKey: ["notif-send-metrics", windowHours],
    queryFn: () =>
      notificationMonitoringApi
        .metrics(windowHours)
        .then((r) => r.data as NotificationSendMetrics),
    refetchInterval: 30_000,
  });

  const listParams = useMemo(() => {
    const p: Record<string, unknown> = { page, page_size: 30 };
    if (source) p.source = source;
    if (outcome) p.outcome = outcome;
    if (eventType.trim()) p.event_type = eventType.trim();
    if (recipientUserId.trim()) p.recipient_user_id = recipientUserId.trim();
    p.since_hours = windowHours;
    return p;
  }, [page, source, outcome, eventType, recipientUserId, windowHours]);

  const listQ = useQuery({
    queryKey: ["notif-send-log", listParams],
    queryFn: () =>
      notificationMonitoringApi
        .list(listParams)
        .then((r) => r.data as NotificationSendLogList),
    placeholderData: keepPreviousData,
  });

  const metrics = metricsQ.data;
  const list = listQ.data;
  const totalPages = list ? Math.max(1, Math.ceil(list.total / list.page_size)) : 1;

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
            Push monitoringi
          </h1>
          <p className="text-xs text-muted-foreground">
            FCM yuborish jurnali, xatoliklar va tinch soatlar statistikasi
          </p>
        </div>
        <Select
          value={String(windowHours)}
          onValueChange={(v) => setWindowHours(Number(v))}
        >
          <SelectTrigger className="w-[140px]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {WINDOW_OPTIONS.map((w) => (
              <SelectItem key={w.hours} value={String(w.hours)}>
                {w.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <Card className="p-3">
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <MSIcon name="monitor_heart" className="h-3.5 w-3.5" /> Jami yuborish
          </div>
          <p className="text-xl font-bold">{metrics?.total_sends ?? "—"}</p>
        </Card>
        <Card className="p-3">
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <MSIcon name="check_circle" className="h-3.5 w-3.5 text-emerald-600" /> Yetkazildi
          </div>
          <p className="text-xl font-bold text-emerald-600">
            {metrics?.delivered ?? "—"}
          </p>
        </Card>
        <Card className="p-3">
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <MSIcon name="cancel" className="h-3.5 w-3.5 text-rose-600" /> Xatolik
          </div>
          <p className="text-xl font-bold text-rose-600">
            {metrics?.failed ?? "—"}
          </p>
          <p className="text-[10px] text-muted-foreground mt-0.5">
            {metrics ? pct(metrics.failure_rate) : "—"}
          </p>
        </Card>
        <Card className="p-3">
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <MSIcon name="gpp_bad" className="h-3.5 w-3.5 text-amber-600" /> Bekor qilingan token
          </div>
          <p className="text-xl font-bold text-amber-600">
            {metrics?.revoked_tokens ?? "—"}
          </p>
          <p className="text-[10px] text-muted-foreground mt-0.5">
            {metrics ? pct(metrics.revoked_token_rate) : "—"}
          </p>
        </Card>
        <Card className="p-3">
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <MSIcon name="dark_mode" className="h-3.5 w-3.5 text-blue-600" /> Tinch soatlar
          </div>
          <p className="text-xl font-bold text-blue-600">
            {metrics?.quiet_hours_skips ?? "—"}
          </p>
        </Card>
        <Card className="p-3">
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <MSIcon name="inbox" className="h-3.5 w-3.5" /> Qurilma yo'q
          </div>
          <p className="text-xl font-bold">{metrics?.no_devices ?? "—"}</p>
        </Card>
      </div>

      {metrics && metrics.top_failing_events.length > 0 && (
        <Card className="p-4 space-y-2">
          <div className="flex items-center gap-2">
            <MSIcon name="warning" className="h-4 w-4 text-rose-600" />
            <h2 className="font-semibold text-sm">Eng ko'p xato bergan hodisalar</h2>
          </div>
          <div className="space-y-1.5">
            {metrics.top_failing_events.map((b) => (
              <div
                key={b.event_type}
                className="flex items-center justify-between text-sm border-b last:border-b-0 pb-1.5 last:pb-0"
              >
                <code className="text-xs">{b.event_type}</code>
                <div className="flex gap-3 text-xs">
                  <span>
                    <b>{b.sends}</b> ta
                  </span>
                  <span className="text-emerald-600">+{b.success}</span>
                  <span className="text-rose-600">−{b.failed}</span>
                  <span className="text-amber-600">↺{b.revoked}</span>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {metrics && metrics.recent_failures.length > 0 && (
        <Card className="p-4 space-y-2">
          <div className="flex items-center gap-2">
            <MSIcon name="cancel" className="h-4 w-4 text-rose-600" />
            <h2 className="font-semibold text-sm">So'nggi xatolar</h2>
          </div>
          <div className="space-y-1.5">
            {metrics.recent_failures.map((r) => (
              <RecentFailureRow key={r.id} item={r} />
            ))}
          </div>
        </Card>
      )}

      <Card className="p-3 grid grid-cols-1 sm:grid-cols-4 gap-3">
        <div className="space-y-1.5">
          <Label className="text-xs">Manba</Label>
          <Select
            value={source || "__all__"}
            onValueChange={(v) => {
              setSource(v === "__all__" ? "" : (v as NotificationSendSource));
              setPage(1);
            }}
          >
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="__all__">Barchasi</SelectItem>
              {SOURCES.map((s) => (
                <SelectItem key={s.k} value={s.k}>
                  {s.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs">Natija</Label>
          <Select
            value={outcome || "__all__"}
            onValueChange={(v) => {
              setOutcome(v === "__all__" ? "" : (v as NotificationSendOutcome));
              setPage(1);
            }}
          >
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="__all__">Barchasi</SelectItem>
              {OUTCOMES.map((o) => (
                <SelectItem key={o.k} value={o.k}>
                  {o.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs">Hodisa turi</Label>
          <Input
            value={eventType}
            placeholder="task.assigned"
            onChange={(e) => {
              setEventType(e.target.value);
              setPage(1);
            }}
          />
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs">Qabul qiluvchi (UUID)</Label>
          <Input
            value={recipientUserId}
            placeholder="—"
            onChange={(e) => {
              setRecipientUserId(e.target.value);
              setPage(1);
            }}
          />
        </div>
      </Card>

      {listQ.isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <Card key={i} className="p-3">
              <Skeleton className="h-4 w-60 mb-2" />
              <Skeleton className="h-3 w-full" />
            </Card>
          ))}
        </div>
      ) : list && list.items.length === 0 ? (
        <Card className="p-6 text-center text-sm text-muted-foreground">
          <MSIcon name="inbox" className="mx-auto h-6 w-6 mb-2 opacity-50" />
          Filtr bo'yicha yuborish yozuvi topilmadi
        </Card>
      ) : (
        <div className="space-y-2">
          {list?.items.map((row) => (
            <SendLogRow key={row.id} item={row} />
          ))}
        </div>
      )}

      {list && list.total > list.page_size && (
        <div className="flex items-center justify-between pt-2">
          <span className="text-xs text-muted-foreground">
            Sahifa {list.page} / {totalPages}
            {listQ.isFetching && " · yuklanmoqda..."}
          </span>
          <div className="flex gap-1.5">
            <Button
              size="sm"
              variant="outline"
              disabled={page <= 1 || listQ.isFetching}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Oldingi
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={page >= totalPages || listQ.isFetching}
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

function SendLogRow({ item }: { item: NotificationSendLogItem }) {
  const skipText = item.skip_reason
    ? SKIP_REASON_LABELS[item.skip_reason] ?? item.skip_reason
    : null;
  return (
    <Card
      className={`p-3 border-l-4 ${
        item.outcome === "failed"
          ? "border-l-rose-500"
          : item.outcome === "partial"
          ? "border-l-amber-500"
          : item.outcome === "sent"
          ? "border-l-emerald-500"
          : "border-l-slate-300"
      }`}
    >
      <div className="flex items-start gap-3">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <code className="text-xs font-mono">{item.event_type}</code>
            <Badge className={`text-[10px] ${outcomeBadge(item.outcome)}`}>
              {outcomeLabel(item.outcome)}
            </Badge>
            <Badge variant="secondary" className="text-[10px]">
              {sourceLabel(item.source)}
            </Badge>
            {skipText && (
              <Badge
                variant="secondary"
                className="text-[10px] bg-slate-100 text-slate-700 hover:bg-slate-100"
              >
                {skipText}
              </Badge>
            )}
          </div>
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-muted-foreground mt-2">
            <span>
              <b>Qabul qiluvchi:</b>{" "}
              {item.recipient_full_name
                ? `${item.recipient_full_name} (${item.recipient_email ?? "—"})`
                : item.recipient_user_id ?? "—"}
            </span>
            {item.sender_email && (
              <span>
                <b>Yuboruvchi:</b> {item.sender_full_name ?? item.sender_email}
              </span>
            )}
            <span>
              <b>Tokenlar:</b> {item.recipient_count}
            </span>
            <span className="text-emerald-700">
              <b>+{item.success_count}</b>
            </span>
            <span className="text-rose-700">
              <b>−{item.failed_count}</b>
            </span>
            {item.revoked_count > 0 && (
              <span className="text-amber-700">
                <b>↺{item.revoked_count}</b>
              </span>
            )}
            {item.delayed_seconds != null && (
              <span>
                <b>Kechikish:</b> {Math.round(item.delayed_seconds / 60)}m
              </span>
            )}
            <span>
              <b>Vaqt:</b> {formatDateTime(item.triggered_at)}
            </span>
          </div>
          {item.error_summary && (
            <p className="mt-2 text-[11px] text-rose-700 bg-rose-50 rounded p-1.5 font-mono break-all">
              {item.error_summary}
            </p>
          )}
        </div>
      </div>
    </Card>
  );
}

function RecentFailureRow({ item }: { item: NotificationSendLogItem }) {
  return (
    <div className="flex items-start justify-between gap-3 text-xs border-b last:border-b-0 pb-1.5 last:pb-0">
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2 flex-wrap">
          <code className="font-mono">{item.event_type}</code>
          <Badge className={`text-[10px] ${outcomeBadge(item.outcome)}`}>
            {outcomeLabel(item.outcome)}
          </Badge>
          <span className="text-muted-foreground">
            {item.recipient_full_name ?? item.recipient_user_id ?? "—"}
          </span>
        </div>
        {item.error_summary && (
          <p className="mt-0.5 text-rose-700 truncate font-mono">
            {item.error_summary}
          </p>
        )}
      </div>
      <span className="text-muted-foreground whitespace-nowrap">
        {formatDateTime(item.triggered_at)}
      </span>
    </div>
  );
}
