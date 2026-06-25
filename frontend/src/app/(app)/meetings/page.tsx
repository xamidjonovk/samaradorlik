"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import Cookies from "js-cookie";
import { AudioRecorder } from "@/components/AudioRecorder";
import { AiTaskReviewPanel } from "@/components/AiTaskReviewPanel";
import {
  registerAudioUploadSW,
  unregisterAudioUploadSW,
} from "@/lib/audioUploadSW";
import {
  listAudioSessions,
  listMeetingTemplates,
  type AudioSessionListItemDTO,
  type MeetingTemplateDTO,
} from "@/lib/audioApi";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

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

const STATUS_VARIANT: Record<
  AudioSessionListItemDTO["status"],
  "default" | "secondary" | "destructive" | "outline"
> = {
  recording: "default",
  ended: "secondary",
  processing: "secondary",
  done: "outline",
  error: "destructive",
};

interface SessionListProps {
  sessions: AudioSessionListItemDTO[];
  loading: boolean;
  onRefresh: () => void;
}

function SessionList({ sessions, loading, onRefresh }: SessionListProps) {
  const router = useRouter();

  return (
    <div className="rounded-xl border bg-card shadow-sm">
      <div className="flex items-center justify-between px-4 py-3 border-b">
        <span className="font-medium text-sm">O'tgan sessiyalar</span>
        <Button variant="ghost" size="sm" onClick={onRefresh} disabled={loading}>
          {loading ? "Yuklanmoqda…" : "Yangilash"}
        </Button>
      </div>

      {sessions.length === 0 && !loading && (
        <p className="text-sm text-muted-foreground p-4 text-center">
          Hali yozuvlar yo'q. Birinchi sessiyani boshlang.
        </p>
      )}

      {loading && (
        <p className="text-sm text-muted-foreground p-4 text-center">
          Yuklanmoqda…
        </p>
      )}

      <ul className="divide-y">
        {sessions.map((s) => (
          <li
            key={s.id}
            className={cn(
              "flex items-center gap-3 px-4 py-3 hover:bg-muted/50 transition-colors",
              (s.status === "done" || s.has_transcript) &&
                "cursor-pointer"
            )}
            onClick={() => {
              if (s.status === "done" || s.has_transcript) {
                router.push(`/meetings/${s.id}`);
              }
            }}
          >
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium truncate">
                {s.title ?? formatDate(s.started_at)}
              </p>
              <p className="text-xs text-muted-foreground">
                {formatDate(s.started_at)} &middot;{" "}
                {formatDuration(s.started_at, s.ended_at)}
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {s.has_transcript && (
                <Badge variant="outline" className="text-xs">
                  Transkripsiya
                </Badge>
              )}
              <Badge variant={STATUS_VARIANT[s.status]}>
                {STATUS_LABELS[s.status]}
              </Badge>
            </div>
            {(s.status === "done" || s.has_transcript) && (
              <svg
                className="w-4 h-4 text-muted-foreground"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
                aria-hidden
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M9 5l7 7-7 7"
                />
              </svg>
            )}
          </li>
        ))}
      </ul>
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
    <div className="mx-auto w-full max-w-3xl p-4 md:p-6 flex flex-col gap-6">
      <header className="mb-2">
        <div className="flex items-center justify-between gap-2">
          <h1 className="text-xl font-semibold">Yig&apos;ilishlar</h1>
          <Link href="/meetings/analytics">
            <Button variant="outline" size="sm" className="text-xs">
              Analitika
            </Button>
          </Link>
        </div>
        <p className="text-sm text-muted-foreground">
          Mikrofon orqali yig&apos;ilishni yozib oling. AI tahlil tugagach vazifa
          takliflari ko&apos;rib chiqish uchun quyida paydo bo&apos;ladi.
        </p>
      </header>

      {templates.length > 0 && (
        <div className="flex items-center gap-2 text-sm">
          <label className="text-muted-foreground shrink-0">Shablon:</label>
          <select
            className="flex-1 rounded-md border bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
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
          <Link href="/meetings/templates">
            <Button variant="ghost" size="sm" className="text-xs shrink-0">
              Boshqarish
            </Button>
          </Link>
        </div>
      )}

      {templates.length === 0 && (
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span>Takrorlanuvchi yig&apos;ilish shablonlari yo&apos;q.</span>
          <Link href="/meetings/templates">
            <Button variant="ghost" size="sm" className="text-xs">
              Shablon yaratish
            </Button>
          </Link>
        </div>
      )}

      <AudioRecorder onSessionEnd={handleSessionEnd} templateId={selectedTemplateId} />

      {endedSessionId && (
        <section>
          <AiTaskReviewPanel sessionId={endedSessionId} />
        </section>
      )}

      <SessionList
        sessions={sessions}
        loading={sessionsLoading}
        onRefresh={loadSessions}
      />
    </div>
  );
}
