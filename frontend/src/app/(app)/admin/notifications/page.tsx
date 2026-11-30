"use client";
import { useEffect, useMemo, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { MSIcon } from "@/components/ui/ms-icon";
import { notificationPoliciesApi } from "@hokimiyat/shared/api";
import type {
  IOSInterruptionLevel,
  NotificationPolicy,
  PushPriority,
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

interface EventMeta {
  event_type: string;
  title: string;
  description: string;
}

// TZ §6 event catalog (seeded in migration a9e4d2c7f8b1).
const EVENT_CATALOG: EventMeta[] = [
  {
    event_type: "task.assigned",
    title: "Topshiriq biriktirildi",
    description: "Yangi topshiriq xodimga biriktirilganda yuboriladi.",
  },
  {
    event_type: "task.status_changed",
    title: "Topshiriq holati o'zgardi",
    description: "Topshiriq holati (created→assigned, in_progress va h.k.) o'zgarganda.",
  },
  {
    event_type: "task.review",
    title: "Ko'rib chiqishga yuborildi",
    description: "Topshiriq rahbar tomonidan ko'rib chiqish uchun kelganida.",
  },
  {
    event_type: "task.overdue",
    title: "Muddati o'tdi",
    description: "Deadline bo'yicha topshiriq o'z vaqtida bajarilmaganda.",
  },
  {
    event_type: "task.deadline_48h",
    title: "48 soat qoldi",
    description: "Topshiriq deadlineiga 48 soat qolganda ogohlantirish.",
  },
  {
    event_type: "task.deadline_24h",
    title: "24 soat qoldi",
    description: "Topshiriq deadlineiga 24 soat qolganda ogohlantirish.",
  },
  {
    event_type: "blocker.created",
    title: "Blokirovka yaratildi",
    description: "Xodim topshiriqni blok qilganda rahbarga.",
  },
  {
    event_type: "blocker.resolved",
    title: "Blokirovka yechildi",
    description: "Blokirovka hal qilinganda bajaruvchiga.",
  },
  {
    event_type: "deadline_request.submitted",
    title: "Muddat o'zgartirish so'rovi",
    description: "Xodim deadline uzaytirishni so'raganda rahbarga.",
  },
  {
    event_type: "deadline_request.decided",
    title: "Muddat so'rovi qaror topdi",
    description: "Rahbar so'rovga javob berganda xodimga.",
  },
  {
    event_type: "kpi.weekly",
    title: "Haftalik KPI",
    description: "Har hafta oxirida KPI xulosasi (digest).",
  },
  {
    event_type: "report.ready",
    title: "Hisobot tayyor",
    description: "Eksport qilingan hisobot yuklab olishga tayyor bo'lganda.",
  },
];

const PRIORITIES: { value: PushPriority; label: string }[] = [
  { value: "high", label: "Yuqori" },
  { value: "normal", label: "O'rtacha" },
  { value: "low", label: "Past" },
];

const IOS_LEVELS: { value: IOSInterruptionLevel; label: string }[] = [
  { value: "active", label: "active" },
  { value: "passive", label: "passive" },
  { value: "time_sensitive", label: "time_sensitive" },
  { value: "critical", label: "critical" },
];

const TTL_PRESETS: { label: string; seconds: number }[] = [
  { label: "1 soat", seconds: 3600 },
  { label: "1 kun", seconds: 86400 },
  { label: "1 hafta", seconds: 604800 },
  { label: "Max (4 hafta)", seconds: 2419200 },
];

const MAX_TTL = 2419200;

function formatTtl(seconds: number): string {
  if (seconds === 0) return "0s";
  if (seconds % 604800 === 0) return `${seconds / 604800}h`;
  if (seconds % 86400 === 0) return `${seconds / 86400}d`;
  if (seconds % 3600 === 0) return `${seconds / 3600}h`;
  return `${seconds}s`;
}

function formatDate(iso?: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("uz-UZ", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

type Draft = {
  enabled: boolean;
  priority: PushPriority;
  ttl_seconds: number;
  android_channel_id: string;
  ios_interruption_level: IOSInterruptionLevel;
  require_biometric_unlock: boolean;
  quiet_hours_respect: boolean;
  quiet_hours_start: string; // "" = unset
  quiet_hours_end: string;
};

function policyToDraft(p: NotificationPolicy): Draft {
  return {
    enabled: p.enabled,
    priority: p.priority,
    ttl_seconds: p.ttl_seconds,
    android_channel_id: p.android_channel_id ?? "",
    ios_interruption_level: p.ios_interruption_level,
    require_biometric_unlock: p.require_biometric_unlock,
    quiet_hours_respect: p.quiet_hours_respect,
    quiet_hours_start:
      p.quiet_hours_start === null ? "" : String(p.quiet_hours_start),
    quiet_hours_end:
      p.quiet_hours_end === null ? "" : String(p.quiet_hours_end),
  };
}

function draftDiffersFromPolicy(d: Draft, p: NotificationPolicy): boolean {
  return (
    d.enabled !== p.enabled ||
    d.priority !== p.priority ||
    d.ttl_seconds !== p.ttl_seconds ||
    (d.android_channel_id || null) !== (p.android_channel_id ?? null) ||
    d.ios_interruption_level !== p.ios_interruption_level ||
    d.require_biometric_unlock !== p.require_biometric_unlock ||
    d.quiet_hours_respect !== p.quiet_hours_respect ||
    (d.quiet_hours_start === ""
      ? p.quiet_hours_start !== null
      : Number(d.quiet_hours_start) !== p.quiet_hours_start) ||
    (d.quiet_hours_end === ""
      ? p.quiet_hours_end !== null
      : Number(d.quiet_hours_end) !== p.quiet_hours_end)
  );
}

export default function NotificationPoliciesPage() {
  const qc = useQueryClient();
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [errors, setErrors] = useState<Record<string, string | null>>({});
  const [savedAt, setSavedAt] = useState<Record<string, number>>({});

  const { data: policies, isLoading } = useQuery({
    queryKey: ["notification-policies"],
    queryFn: () =>
      notificationPoliciesApi
        .list()
        .then((r) => r.data as NotificationPolicy[]),
  });

  // Initialize / sync drafts when server data arrives.
  useEffect(() => {
    if (!policies) return;
    setDrafts((prev) => {
      const next = { ...prev };
      for (const p of policies) {
        if (!next[p.event_type]) next[p.event_type] = policyToDraft(p);
      }
      return next;
    });
  }, [policies]);

  const policyMap = useMemo(() => {
    const m = new Map<string, NotificationPolicy>();
    (policies ?? []).forEach((p) => m.set(p.event_type, p));
    return m;
  }, [policies]);

  const upsertMut = useMutation({
    mutationFn: ({
      eventType,
      draft,
    }: {
      eventType: string;
      draft: Draft;
    }) => {
      const qhs = draft.quiet_hours_start === "" ? null : Number(draft.quiet_hours_start);
      const qhe = draft.quiet_hours_end === "" ? null : Number(draft.quiet_hours_end);
      return notificationPoliciesApi.upsert(eventType, {
        enabled: draft.enabled,
        priority: draft.priority,
        ttl_seconds: draft.ttl_seconds,
        android_channel_id: draft.android_channel_id.trim() || null,
        ios_interruption_level: draft.ios_interruption_level,
        require_biometric_unlock: draft.require_biometric_unlock,
        quiet_hours_respect: draft.quiet_hours_respect,
        quiet_hours_start: qhs,
        quiet_hours_end: qhe,
      });
    },
    onSuccess: (_res, vars) => {
      setErrors((e) => ({ ...e, [vars.eventType]: null }));
      setSavedAt((s) => ({ ...s, [vars.eventType]: Date.now() }));
      qc.invalidateQueries({ queryKey: ["notification-policies"] });
    },
    onError: (err: unknown, vars) => {
      const detail =
        (err as { response?: { data?: { detail?: string } } }).response?.data
          ?.detail ?? "Xatolik";
      setErrors((e) => ({
        ...e,
        [vars.eventType]:
          typeof detail === "string" ? detail : JSON.stringify(detail),
      }));
    },
  });

  function save(eventType: string) {
    const draft = drafts[eventType];
    if (!draft) return;
    // Client-side quiet-hours pair check matches backend validator.
    const qhsEmpty = draft.quiet_hours_start === "";
    const qheEmpty = draft.quiet_hours_end === "";
    if (qhsEmpty !== qheEmpty) {
      setErrors((e) => ({
        ...e,
        [eventType]: "quiet_hours_start va quiet_hours_end ikkalasi ham bo'lishi shart",
      }));
      return;
    }
    if (draft.ttl_seconds < 0 || draft.ttl_seconds > MAX_TTL) {
      setErrors((e) => ({
        ...e,
        [eventType]: `TTL 0 va ${MAX_TTL} oralig'ida bo'lishi kerak`,
      }));
      return;
    }
    upsertMut.mutate({ eventType, draft });
  }

  function update(eventType: string, patch: Partial<Draft>) {
    setDrafts((d) => ({
      ...d,
      [eventType]: { ...(d[eventType] as Draft), ...patch },
    }));
  }

  // Merge catalog with any server-side event types not in catalog.
  const rows = useMemo(() => {
    const extra = (policies ?? [])
      .filter((p) => !EVENT_CATALOG.some((e) => e.event_type === p.event_type))
      .map<EventMeta>((p) => ({
        event_type: p.event_type,
        title: p.event_type,
        description: "Maxsus hodisa (katalogda yo'q)",
      }));
    return [...EVENT_CATALOG, ...extra];
  }, [policies]);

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
            Push bildirishnoma siyosati
          </h1>
          <p className="text-xs text-muted-foreground">
            Har bir hodisa uchun prioritet, TTL, iOS darajasi, Android kanal va
            quiet-hours sozlamalari (TZ §6)
          </p>
        </div>
      </div>

      {isLoading && (
        <div className="space-y-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <Card key={i} className="p-4">
              <Skeleton className="h-6 w-40 mb-2" />
              <Skeleton className="h-4 w-full" />
            </Card>
          ))}
        </div>
      )}

      {!isLoading && (
        <div className="space-y-3">
          {rows.map((meta) => {
            const policy = policyMap.get(meta.event_type);
            const draft = drafts[meta.event_type];
            const dirty =
              draft && policy
                ? draftDiffersFromPolicy(draft, policy)
                : !!draft && !policy;
            const err = errors[meta.event_type];
            const recentlySaved =
              savedAt[meta.event_type] &&
              Date.now() - savedAt[meta.event_type] < 3000;

            if (!draft) {
              // Policy row not yet seeded on server — show catalog entry with
              // defaults so admin can create it via PUT.
              return (
                <Card key={meta.event_type} className="p-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="font-semibold text-sm">{meta.title}</p>
                      <p className="font-mono text-[10px] text-muted-foreground">
                        {meta.event_type}
                      </p>
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        setDrafts((d) => ({
                          ...d,
                          [meta.event_type]: {
                            enabled: true,
                            priority: "normal",
                            ttl_seconds: 86400,
                            android_channel_id: "",
                            ios_interruption_level: "active",
                            require_biometric_unlock: false,
                            quiet_hours_respect: true,
                            quiet_hours_start: "",
                            quiet_hours_end: "",
                          },
                        }))
                      }
                    >
                      Sozlash
                    </Button>
                  </div>
                </Card>
              );
            }

            return (
              <Card key={meta.event_type} className="p-4 space-y-3">
                <div className="flex items-start justify-between gap-3 flex-wrap">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <p className="font-semibold text-sm">{meta.title}</p>
                      <Badge
                        variant="secondary"
                        className="font-mono text-[10px]"
                      >
                        {meta.event_type}
                      </Badge>
                      {draft.enabled ? (
                        <Badge className="bg-emerald-100 text-emerald-700 hover:bg-emerald-100">
                          Yoqilgan
                        </Badge>
                      ) : (
                        <Badge className="bg-slate-100 text-slate-600 hover:bg-slate-100">
                          O&apos;chirilgan
                        </Badge>
                      )}
                    </div>
                    <p className="text-xs text-muted-foreground mt-1">
                      {meta.description}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      variant={draft.enabled ? "outline" : "default"}
                      onClick={() => update(meta.event_type, { enabled: !draft.enabled })}
                    >
                      {draft.enabled ? "O'chirish" : "Yoqish"}
                    </Button>
                    <Button
                      size="sm"
                      onClick={() => save(meta.event_type)}
                      loading={upsertMut.isPending}
                      disabled={!dirty}
                    >
                      {recentlySaved ? (
                        <>
                          <MSIcon name="check" className="h-4 w-4 mr-1" />
                          Saqlandi
                        </>
                      ) : (
                        <>
                          <MSIcon name="save" className="h-4 w-4 mr-1" />
                          Saqlash
                        </>
                      )}
                    </Button>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                  <div className="space-y-1.5">
                    <Label className="text-xs">Prioritet</Label>
                    <Select
                      value={draft.priority}
                      onValueChange={(v) =>
                        update(meta.event_type, { priority: v as PushPriority })
                      }
                    >
                      <SelectTrigger>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {PRIORITIES.map((p) => (
                          <SelectItem key={p.value} value={p.value}>
                            {p.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="space-y-1.5">
                    <Label className="text-xs">iOS interruption level</Label>
                    <Select
                      value={draft.ios_interruption_level}
                      onValueChange={(v) =>
                        update(meta.event_type, {
                          ios_interruption_level: v as IOSInterruptionLevel,
                        })
                      }
                    >
                      <SelectTrigger>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {IOS_LEVELS.map((l) => (
                          <SelectItem key={l.value} value={l.value}>
                            {l.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="space-y-1.5">
                    <Label className="text-xs">Android kanal</Label>
                    <Input
                      value={draft.android_channel_id}
                      maxLength={64}
                      placeholder="tasks / deadlines / ..."
                      onChange={(e) =>
                        update(meta.event_type, {
                          android_channel_id: e.target.value,
                        })
                      }
                    />
                  </div>

                  <div className="space-y-1.5 sm:col-span-2">
                    <Label className="text-xs">
                      TTL (soniya) — hozir:{" "}
                      <span className="font-mono">
                        {formatTtl(draft.ttl_seconds)}
                      </span>
                    </Label>
                    <Input
                      type="number"
                      min={0}
                      max={MAX_TTL}
                      value={draft.ttl_seconds}
                      onChange={(e) =>
                        update(meta.event_type, {
                          ttl_seconds: Math.max(
                            0,
                            Math.min(MAX_TTL, parseInt(e.target.value || "0", 10)),
                          ),
                        })
                      }
                    />
                    <div className="flex flex-wrap gap-1.5">
                      {TTL_PRESETS.map((p) => (
                        <Button
                          key={p.seconds}
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            update(meta.event_type, { ttl_seconds: p.seconds })
                          }
                        >
                          {p.label}
                        </Button>
                      ))}
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <Label className="text-xs">Quiet hours</Label>
                    <Select
                      value={draft.quiet_hours_respect ? "1" : "0"}
                      onValueChange={(v) =>
                        update(meta.event_type, {
                          quiet_hours_respect: v === "1",
                        })
                      }
                    >
                      <SelectTrigger>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="1">Hurmat qilinadi</SelectItem>
                        <SelectItem value="0">E&apos;tibor berilmaydi</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="space-y-1.5">
                    <Label className="text-xs">Jimlik boshi (0-23)</Label>
                    <Input
                      type="number"
                      min={0}
                      max={23}
                      placeholder="masalan 22"
                      value={draft.quiet_hours_start}
                      onChange={(e) =>
                        update(meta.event_type, {
                          quiet_hours_start: e.target.value,
                        })
                      }
                    />
                  </div>

                  <div className="space-y-1.5">
                    <Label className="text-xs">Jimlik oxiri (0-23)</Label>
                    <Input
                      type="number"
                      min={0}
                      max={23}
                      placeholder="masalan 7"
                      value={draft.quiet_hours_end}
                      onChange={(e) =>
                        update(meta.event_type, {
                          quiet_hours_end: e.target.value,
                        })
                      }
                    />
                  </div>

                  <div className="space-y-1.5">
                    <Label className="text-xs">Biometrik ochish shart</Label>
                    <Select
                      value={draft.require_biometric_unlock ? "1" : "0"}
                      onValueChange={(v) =>
                        update(meta.event_type, {
                          require_biometric_unlock: v === "1",
                        })
                      }
                    >
                      <SelectTrigger>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="0">Yo&apos;q</SelectItem>
                        <SelectItem value="1">Ha</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                </div>

                {err && (
                  <p className="text-xs text-destructive bg-destructive/10 rounded p-2">
                    {err}
                  </p>
                )}

                <p className="text-[10px] text-muted-foreground">
                  Oxirgi o&apos;zgarish: {formatDate(policy?.updated_at)}
                  {policy?.last_modified_by_email ? (
                    <> &middot; {policy.last_modified_by_email}</>
                  ) : null}
                </p>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
