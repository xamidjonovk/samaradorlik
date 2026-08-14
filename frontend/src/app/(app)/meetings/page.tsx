"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import Cookies from "js-cookie";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { AudioRecorder } from "@/components/AudioRecorder";
import { AiTaskReviewPanel } from "@/components/AiTaskReviewPanel";
import {
  registerAudioUploadSW,
  unregisterAudioUploadSW,
} from "@/lib/audioUploadSW";
import {
  listAudioSessions,
  listMeetingTemplates,
  getMeetingAnalytics,
  getSessionUtterances,
  retryFinalize,
  TranscriptError,
  type AudioSessionListItemDTO,
  type MeetingTemplateDTO,
  type SessionUtterancesDTO,
} from "@/lib/audioApi";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import {
  shouldPollTranscript,
  shouldRetryTranscriptTransport,
  transcriptMessage,
} from "@/lib/meetingTranscriptErrors";

// ── W5 design tokens (BankDash direction) ───────────────────────────────
// Shared with the dashboard redesign: round cards, soft drop shadow, deep
// indigo text. Semantic tokens where possible so dark-mode carries through.
const W5_CARD =
  "bg-card rounded-[20px] shadow-[0_12px_32px_-20px_rgba(20,24,60,.28)] border border-border/40";

// ---------------------------------------------------------------------------
// MeetingAnalyticsDashboard — W5 analytics block (sits above the session list)
// ---------------------------------------------------------------------------

function StatTile({
  icon,
  iconBg,
  iconColor,
  value,
  label,
}: {
  icon: string;
  iconBg: string;
  iconColor: string;
  value: string | number;
  label: string;
}) {
  return (
    <div className={cn(W5_CARD, "p-4 sm:p-5")}>
      <div
        className="w-11 h-11 rounded-[14px] flex items-center justify-center"
        style={{ background: iconBg }}
      >
        <span
          className="font-[Material_Symbols_Rounded] text-[24px] leading-none"
          style={{ color: iconColor, fontFamily: "'Material Symbols Rounded'" }}
        >
          {icon}
        </span>
      </div>
      <div className="text-[28px] font-extrabold tracking-tight text-[#343C6A] dark:text-foreground mt-3">
        {value}
      </div>
      <div className="text-[13px] text-muted-foreground mt-0.5">{label}</div>
    </div>
  );
}

function MeetingAnalyticsDashboard() {
  const { data, isLoading } = useQuery({
    queryKey: ["meetings", "analytics"],
    queryFn: getMeetingAnalytics,
    staleTime: 60_000,
  });

  if (isLoading) {
    return (
      <div className="flex flex-col gap-4">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-28 rounded-[20px]" />
          ))}
        </div>
        <Skeleton className="h-64 rounded-[20px]" />
      </div>
    );
  }

  // Nothing analysed yet → hide the whole block so the page stays clean.
  if (!data || data.aggregate.total_sessions === 0) return null;

  const { aggregate, sessions } = data;

  // Tasks per session — last 10, oldest→newest for a left-to-right timeline.
  const chartData = sessions
    .slice()
    .reverse()
    .slice(-10)
    .map((s) => ({
      name: s.title
        ? s.title.slice(0, 14)
        : s.started_at?.slice(0, 10) ?? "?",
      Takliflar: s.candidates_extracted,
      Tasdiqlangan: s.tasks_approved,
    }));

  return (
    <section className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-bold text-[#343C6A] dark:text-foreground">
          Analitika
        </h2>
        <Link href="/meetings/analytics">
          <span className="text-xs font-semibold text-[#1814F3] hover:underline">
            Batafsil →
          </span>
        </Link>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatTile
          icon="event_available"
          iconBg="#EAF0FF"
          iconColor="#396AFF"
          value={aggregate.total_sessions}
          label="Jami sessiyalar"
        />
        <StatTile
          icon="auto_awesome"
          iconBg="#F3ECFF"
          iconColor="#8B5CF6"
          value={aggregate.total_candidates}
          label="AI takliflari"
        />
        <StatTile
          icon="task_alt"
          iconBg="#D1FAE5"
          iconColor="#059669"
          value={aggregate.total_approved}
          label="Tasdiqlangan"
        />
        <StatTile
          icon="percent"
          iconBg="#FEF3C7"
          iconColor="#D97706"
          value={`${aggregate.avg_approval_rate}%`}
          label="O'rtacha tasdiqlash"
        />
      </div>

      {chartData.length > 0 && (
        <div className={cn(W5_CARD, "p-5 sm:p-6")}>
          <div className="text-base font-bold text-[#343C6A] dark:text-foreground mb-4">
            Sessiya bo&apos;yicha vazifalar
          </div>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={chartData} barGap={4}>
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
              <XAxis
                dataKey="name"
                tick={{ fontSize: 11, fill: "#9AA6C7" }}
                angle={-25}
                textAnchor="end"
                height={54}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                tick={{ fontSize: 11, fill: "#9AA6C7" }}
                axisLine={false}
                tickLine={false}
                allowDecimals={false}
              />
              <Tooltip
                cursor={{ fill: "hsl(var(--muted) / 0.4)" }}
                contentStyle={{
                  borderRadius: 12,
                  border: "1px solid hsl(var(--border))",
                  fontSize: 12,
                }}
              />
              <Bar dataKey="Takliflar" fill="#C7B6F9" radius={[6, 6, 0, 0]} />
              <Bar dataKey="Tasdiqlangan" fill="#1814F3" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// SessionList — past sessions table
// ---------------------------------------------------------------------------

function formatDate(iso: string): string {
  try {
    return new Intl.DateTimeFormat("uz-UZ", {
      dateStyle: "short",
      timeStyle: "short",
    }).format(new Date(iso));
  } catch {
    return iso;
  }
}

function formatDuration(start: string, end: string | null): string {
  if (!end) return "—";
  const diffMs = new Date(end).getTime() - new Date(start).getTime();
  const s = Math.floor(diffMs / 1000);
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${m}:${String(rem).padStart(2, "0")}`;
}

const STATUS_LABELS: Record<AudioSessionListItemDTO["status"], string> = {
  recording: "Yozilmoqda",
  ended: "Tugadi",
  processing: "Qayta ishlanmoqda",
  done: "Tayyor",
  error: "Xato",
};

interface SessionListProps {
  sessions: AudioSessionListItemDTO[];
  loading: boolean;
  onRefresh: () => void;
}

// W5 status pill colours (light chips on the sessions table).
const STATUS_CHIP: Record<AudioSessionListItemDTO["status"], string> = {
  recording: "text-[#396AFF] bg-[#EAF0FF]",
  ended: "text-[#5A6180] bg-[#F0F2F8]",
  processing: "text-[#5A6180] bg-[#F0F2F8]",
  done: "text-[#059669] bg-[#D1FAE5]",
  error: "text-[#BE123C] bg-[#FFE4E6]",
};

// Short date for the table (dd.MM.yyyy, matching W5).
function formatDateShort(iso: string): string {
  try {
    return new Intl.DateTimeFormat("uz-UZ", { dateStyle: "short" }).format(
      new Date(iso)
    );
  } catch {
    return iso;
  }
}

function SessionList({ sessions, loading, onRefresh }: SessionListProps) {
  const router = useRouter();

  const openable = (s: AudioSessionListItemDTO) =>
    s.status === "done" || s.has_transcript;

  return (
    <div className={cn(W5_CARD, "p-5 sm:p-6")}>
      <div className="flex items-center justify-between mb-4">
        <span className="text-base font-bold text-[#343C6A] dark:text-foreground">
          So&apos;nggi sessiyalar
        </span>
        <Button variant="ghost" size="sm" onClick={onRefresh} loading={loading}>
          {loading ? "Yuklanmoqda…" : "Yangilash"}
        </Button>
      </div>

      {/* Scrolls horizontally on narrow screens; never breaks page layout. */}
      <div className="overflow-x-auto">
        <div className="min-w-[560px]">
          {/* header row */}
          <div className="flex px-1 pb-3 text-[12px] font-bold text-[#9AA6C7]">
            <div className="flex-[3]">SARLAVHA</div>
            <div className="flex-[1.4]">SANA</div>
            <div className="flex-1">DAVOMIYLIK</div>
            <div className="flex-[1.4]">TRANSKRIPSIYA</div>
            <div className="flex-1">HOLAT</div>
          </div>

          {sessions.length === 0 && !loading && (
            <p className="text-sm text-muted-foreground py-6 text-center">
              Hali yozuvlar yo&apos;q. Birinchi sessiyani boshlang.
            </p>
          )}
          {loading && sessions.length === 0 && (
            <p className="text-sm text-muted-foreground py-6 text-center">
              Yuklanmoqda…
            </p>
          )}

          {sessions.map((s) => (
            <div
              key={s.id}
              onClick={() => openable(s) && router.push(`/meetings/${s.id}`)}
              className={cn(
                "flex items-center px-1 py-[13px] border-t border-[#F3F5FA] dark:border-border/60 transition-colors",
                openable(s) && "cursor-pointer hover:bg-muted/40"
              )}
            >
              <div className="flex-[3] pr-2 text-sm font-semibold text-[#343C6A] dark:text-foreground truncate">
                {s.title ?? formatDate(s.started_at)}
              </div>
              <div className="flex-[1.4] text-[13px] text-[#5A6180] dark:text-muted-foreground">
                {formatDateShort(s.started_at)}
              </div>
              <div className="flex-1 font-mono text-xs text-[#5A6180] dark:text-muted-foreground">
                {formatDuration(s.started_at, s.ended_at)}
              </div>
              <div className="flex-[1.4]">
                {s.has_transcript ? (
                  <span className="text-[11px] font-bold text-[#059669] bg-[#D1FAE5] px-2.5 py-[3px] rounded-full">
                    Tayyor
                  </span>
                ) : (
                  <span
                    className={cn(
                      "text-[11px] font-bold px-2.5 py-[3px] rounded-full",
                      STATUS_CHIP[s.status]
                    )}
                  >
                    {STATUS_LABELS[s.status]}
                  </span>
                )}
              </div>
              <div className="flex-1">
                {s.status === "error" ? (
                  <span className="text-xs font-semibold text-[#1814F3]">
                    Qayta →
                  </span>
                ) : openable(s) ? (
                  <span
                    className={cn(
                      "text-[11px] font-bold px-2.5 py-[3px] rounded-full border",
                      "text-[#059669] border-[#A7E9C4]"
                    )}
                  >
                    {STATUS_LABELS[s.status]}
                  </span>
                ) : (
                  <span className="text-[11px] font-bold text-[#9AA6C7]">—</span>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function MeetingTranscriptPanel({ sessionId }: { sessionId: string }) {
  const [transcript, setTranscript] = useState<SessionUtterancesDTO | null>(null);
  const [failure, setFailure] = useState<{ status: number | null; detail: string } | null>(null);
  const [retrying, setRetrying] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;
    let processingAttempts = 0;
    let transportAttempts = 0;

    setTranscript(null);
    setFailure(null);

    const schedule = (callback: () => void, delay: number) => {
      timer = window.setTimeout(callback, delay);
    };

    const load = async () => {
      try {
        const result = await getSessionUtterances(sessionId);
        if (!cancelled) {
          setTranscript(result);
          setFailure(null);
        }
      } catch (err) {
        const status = err instanceof TranscriptError ? err.status : null;
        const detail = err instanceof TranscriptError ? err.detail : String(err);

        if (!cancelled && shouldPollTranscript(status)) {
          processingAttempts += 1;
          // Long meetings can legitimately take well over two minutes. Keep
          // polling while the backend explicitly reports PROCESSING, with a
          // capped backoff to avoid hammering the API.
          schedule(load, Math.min(4000 + processingAttempts * 1000, 15_000));
          return;
        }

        transportAttempts += 1;
        if (!cancelled && shouldRetryTranscriptTransport(status, transportAttempts)) {
          schedule(load, 2000 * transportAttempts);
          return;
        }

        if (!cancelled) setFailure({ status, detail });
      }
    };

    void load();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [reloadKey, sessionId]);

  const handleRetry = async () => {
    if (retrying) return;
    setRetrying(true);
    try {
      if (failure && transcriptMessage(failure.status, failure.detail).canRetry) {
        await retryFinalize(sessionId);
      }
      setFailure(null);
      setReloadKey((value) => value + 1);
    } catch (err) {
      setFailure({
        status: err instanceof TranscriptError ? err.status : null,
        detail: err instanceof TranscriptError ? err.detail : String(err),
      });
    } finally {
      setRetrying(false);
    }
  };

  const failureMessage = failure
    ? transcriptMessage(failure.status, failure.detail)
    : null;

  return (
    <div className={cn(W5_CARD, "p-5 sm:p-6")}>
      <div className="flex items-center justify-between gap-3 mb-3">
        <div>
          <div className="text-base font-bold text-[#343C6A] dark:text-foreground">
            Transkripsiya
          </div>
          <p className="text-xs text-muted-foreground mt-0.5">
            AI aniqlagan yig&apos;ilish matni
          </p>
        </div>
        {transcript?.model_name && (
          <span className="rounded-full bg-[#EAF0FF] px-2.5 py-1 text-[11px] font-semibold text-[#396AFF]">
            {transcript.model_name === "document-text" ? "Hujjat" : transcript.model_name}
          </span>
        )}
      </div>

      {!transcript && !failure && (
        <p className="rounded-xl bg-muted/50 px-4 py-6 text-center text-sm text-muted-foreground">
          Audio matnga aylantirilmoqda. Jarayon tugaguncha avtomatik kutamiz…
        </p>
      )}
      {failureMessage && (
        <div
          className={cn(
            "rounded-xl px-4 py-4 text-sm",
            failureMessage.tone === "info"
              ? "bg-[#EAF0FF] text-[#396AFF]"
              : "bg-destructive/10 text-destructive"
          )}
        >
          <p className="font-semibold">{failureMessage.title}</p>
          {failureMessage.hint && (
            <p className="mt-1 text-xs opacity-80">{failureMessage.hint}</p>
          )}
          <Button
            size="sm"
            variant="outline"
            className="mt-3"
            loading={retrying}
            onClick={() => void handleRetry()}
          >
            {retrying
              ? "Qayta ishlanmoqda…"
              : failureMessage.canRetry
                ? "Qayta ishlash"
                : "Yangilash"}
          </Button>
        </div>
      )}
      {transcript && (
        <div className="max-h-72 overflow-y-auto space-y-2 pr-1">
          {transcript.utterances.map((utterance) => (
            <div key={utterance.idx} className="rounded-xl border border-[#E6EAF3] dark:border-border p-3">
              <div className="text-[11px] font-bold text-[#396AFF] mb-1">
                {utterance.speaker_name ?? utterance.speaker_id}
              </div>
              <p className="whitespace-pre-wrap text-sm leading-6 text-[#343C6A] dark:text-foreground">
                {utterance.text}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// MeetingsPage
// ---------------------------------------------------------------------------

export default function MeetingsPage() {
  // Session id of the most recently ended session — triggers the review panel.
  const [endedSessionId, setEndedSessionId] = useState<string | null>(null);

  const [sessions, setSessions] = useState<AudioSessionListItemDTO[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(false);

  // Recurring meeting templates (projects-asi3)
  const [templates, setTemplates] = useState<MeetingTemplateDTO[]>([]);
  const [selectedTemplateId, setSelectedTemplateId] = useState<string | null>(null);

  const loadSessions = useCallback(() => {
    setSessionsLoading(true);
    listAudioSessions(1, 30)
      .then((res) => setSessions(res.data))
      .catch(console.error)
      .finally(() => setSessionsLoading(false));
  }, []);

  useEffect(() => {
    const token = Cookies.get("access_token");
    if (token) {
      void registerAudioUploadSW(token);
    }
    loadSessions();
    listMeetingTemplates()
      .then((res) => setTemplates(res.data))
      .catch(() => {/* non-fatal */});
    return () => {
      void unregisterAudioUploadSW();
    };
  }, [loadSessions]);

  const handleSessionEnd = useCallback(
    (sessionId: string) => {
      setEndedSessionId(sessionId);
      // Refresh the list after a short delay so the server has updated status
      setTimeout(loadSessions, 2000);
    },
    [loadSessions]
  );

  return (
    <div className="mx-auto w-full max-w-6xl p-4 md:p-6 flex flex-col gap-5">
      <header className="flex items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#20233F] dark:text-foreground">
            Yig&apos;ilishlar
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Yig&apos;ilishni yozib oling — AI nutqni matnga aylantiradi va
            vazifa takliflarini tayyorlaydi.
          </p>
        </div>
        <Link href="/meetings/analytics">
          <Button variant="outline" size="sm" className="text-xs shrink-0">
            Analitika
          </Button>
        </Link>
      </header>

      {/* ── W5 top row: recorder (left) + AI review (right) ─────────────── */}
      <div className="flex flex-col lg:flex-row gap-5 items-stretch">
        {/* Left column: template selector + recorder */}
        <div className="w-full lg:w-[400px] lg:flex-none flex flex-col gap-4">
          <div className={cn(W5_CARD, "p-4 sm:p-5")}>
            <div className="text-[12px] font-bold text-[#9AA6C7] mb-2.5">
              SHABLON
            </div>
            {templates.length > 0 ? (
              <select
                className="w-full rounded-[10px] border border-[#E6EAF3] dark:border-border bg-background px-3.5 py-2.5 text-[13.5px] font-semibold text-[#343C6A] dark:text-foreground focus:outline-none focus:ring-1 focus:ring-ring"
                value={selectedTemplateId ?? ""}
                onChange={(e) => setSelectedTemplateId(e.target.value || null)}
              >
                <option value="">— Shablonsiz —</option>
                {templates.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            ) : (
              <p className="text-xs text-muted-foreground">
                Takrorlanuvchi shablon yo&apos;q.
              </p>
            )}
            <div className="mt-2 text-right">
              <Link href="/meetings/templates">
                <Button variant="ghost" size="sm" className="text-xs">
                  {templates.length > 0 ? "Boshqarish" : "Shablon yaratish"}
                </Button>
              </Link>
            </div>
          </div>

          <AudioRecorder
            onSessionEnd={handleSessionEnd}
            templateId={selectedTemplateId}
          />
        </div>

        {/* Right column: AI review panel (fills remaining width) */}
        <div className="flex-1 min-w-0">
          {endedSessionId ? (
            <div className="flex flex-col gap-4">
              <MeetingTranscriptPanel sessionId={endedSessionId} />
              <AiTaskReviewPanel sessionId={endedSessionId} />
            </div>
          ) : (
            <div
              className={cn(
                W5_CARD,
                "p-6 h-full flex flex-col items-center justify-center text-center gap-3 min-h-[220px]"
              )}
            >
              <span className="h-12 w-12 rounded-[14px] bg-[linear-gradient(135deg,#8B5CF6,#396AFF)] flex items-center justify-center">
                <span
                  className="font-[Material_Symbols_Rounded] text-[26px] leading-none text-white"
                  style={{ fontFamily: "'Material Symbols Rounded'" }}
                >
                  auto_awesome
                </span>
              </span>
              <div>
                <div className="text-base font-bold text-[#343C6A] dark:text-foreground">
                  AI takliflari
                </div>
                <p className="text-sm text-muted-foreground mt-1 max-w-xs">
                  Yig&apos;ilishni yozib oling. AI tahlil tugagach vazifa
                  takliflari shu yerda paydo bo&apos;ladi.
                </p>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Analitika dashboard — sits directly above the session list */}
      <MeetingAnalyticsDashboard />

      {/* W5 sessions table (full width) */}
      <SessionList
        sessions={sessions}
        loading={sessionsLoading}
        onRefresh={loadSessions}
      />
    </div>
  );
}
