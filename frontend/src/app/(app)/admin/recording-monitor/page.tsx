"use client";

import { useEffect, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import {
  getAdminActiveSessions,
  type ActiveSessionRow,
} from "@/lib/audioApi";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { MSIcon } from "@/components/ui/ms-icon";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function formatDuration(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  if (h > 0) return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  return `${m}:${String(s).padStart(2, "0")}`;
}

function timeAgo(iso: string | null): string {
  if (!iso) return "—";
  const diff = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (diff < 60) return `${diff}s oldin`;
  if (diff < 3600) return `${Math.floor(diff / 60)}min oldin`;
  return `${Math.floor(diff / 3600)}soat oldin`;
}

// ---------------------------------------------------------------------------
// HeartbeatIndicator
// ---------------------------------------------------------------------------

function HeartbeatIndicator({ lastHeartbeat }: { lastHeartbeat: string | null }) {
  if (!lastHeartbeat) {
    return <span className="inline-block h-2 w-2 rounded-full bg-muted" title="Yurak urishi yo'q" />;
  }
  const staleSecs = Math.floor((Date.now() - new Date(lastHeartbeat).getTime()) / 1000);
  const isStale = staleSecs > 120;
  return (
    <span
      className={`inline-block h-2 w-2 rounded-full ${isStale ? "bg-amber-400" : "bg-emerald-500 animate-pulse"}`}
      title={isStale ? `${staleSecs}s oldin — aloqa yo'q` : "Faol yozish"}
    />
  );
}

// ---------------------------------------------------------------------------
// SessionCard
// ---------------------------------------------------------------------------

function SessionCard({ session, localDuration }: { session: ActiveSessionRow; localDuration: number }) {
  const router = useRouter();

  return (
    <Card className="p-4 flex flex-col gap-3 hover:shadow-md transition-shadow">
      {/* Header row */}
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <HeartbeatIndicator lastHeartbeat={session.last_heartbeat_at} />
          <span className="font-semibold text-sm truncate">
            {session.title ?? "Nomsiz yig'ilish"}
          </span>
        </div>
        <Badge variant="outline" className="text-xs shrink-0 text-emerald-600 border-emerald-300">
          Yozilmoqda
        </Badge>
      </div>

      {/* User + department */}
      <div className="flex items-center gap-2 text-xs text-muted-foreground">
        <MSIcon name="person" className="h-3.5 w-3.5 shrink-0" />
        <span className="font-medium text-foreground/80">{session.user.full_name}</span>
        {session.user.department_name && (
          <>
            <span className="text-muted-foreground/50">·</span>
            <MSIcon name="corporate_fare" className="h-3.5 w-3.5 shrink-0" />
            <span>{session.user.department_name}</span>
          </>
        )}
      </div>

      {/* Stats row */}
      <div className="flex items-center gap-4 text-xs text-muted-foreground">
        <div className="flex items-center gap-1">
          <MSIcon name="timer" className="h-3.5 w-3.5" />
          <span className="font-mono">{formatDuration(localDuration)}</span>
        </div>
        <div className="flex items-center gap-1">
          <MSIcon name="task_alt" className="h-3.5 w-3.5" />
          <span>{session.candidate_count} vazifa</span>
        </div>
        <div className="flex items-center gap-1">
          <MSIcon name="favorite" className="h-3.5 w-3.5" />
          <span>{timeAgo(session.last_heartbeat_at)}</span>
        </div>
      </div>

      {/* Latest utterance */}
      {session.latest_utterance && (
        <div className="rounded-md bg-muted/50 px-3 py-2 text-xs text-muted-foreground line-clamp-2 italic">
          "{session.latest_utterance}"
        </div>
      )}

      {/* Actions */}
      <div className="flex justify-end">
        <Button
          variant="ghost"
          size="sm"
          className="text-xs"
          onClick={() => router.push(`/meetings/${session.session_id}`)}
        >
          <MSIcon name="open_in_new" className="h-3.5 w-3.5 mr-1" />
          Ko'rish
        </Button>
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// RecordingMonitorPage
// ---------------------------------------------------------------------------

const POLL_INTERVAL_MS = 15_000; // 15 seconds

export default function RecordingMonitorPage() {
  const [sessions, setSessions] = useState<ActiveSessionRow[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);
  // Local tick to update displayed durations every second
  const [tick, setTick] = useState(0);

  const fetchSessions = useCallback(async () => {
    try {
      const data = await getAdminActiveSessions();
      setSessions(data.data);
      setTotal(data.total);
      setError(null);
      setLastRefresh(new Date());
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  // Initial load + polling
  useEffect(() => {
    void fetchSessions();
    const id = setInterval(() => void fetchSessions(), POLL_INTERVAL_MS);
    return () => clearInterval(id);
  }, [fetchSessions]);

  // Tick every second to update live durations
  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 1000);
    return () => clearInterval(id);
  }, []);

  return (
    <div className="p-4 sm:p-6 space-y-4">
      {/* Page header */}
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold flex items-center gap-2">
            <MSIcon name="radio_button_checked" className="h-5 w-5 text-red-500" />
            Jonli yozish monitori
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Tashkilot bo'ylab barcha faol yozish sessiyalari (15 soniyada yangilanadi)
          </p>
        </div>

        <div className="flex items-center gap-2">
          {lastRefresh && (
            <span className="text-xs text-muted-foreground">
              {lastRefresh.toLocaleTimeString("uz-UZ")} da yangilandi
            </span>
          )}
          <Button
            variant="outline"
            size="sm"
            onClick={() => void fetchSessions()}
            disabled={loading}
          >
            <MSIcon name="refresh" className="h-4 w-4 mr-1" />
            Yangilash
          </Button>
        </div>
      </div>

      {/* Stats bar */}
      <div className="flex items-center gap-3">
        <Badge
          variant={total > 0 ? "default" : "secondary"}
          className="text-sm px-3 py-1"
        >
          {total} faol sessiya
        </Badge>
        {sessions.length > 0 && (
          <span className="text-xs text-muted-foreground">
            Jami {sessions.reduce((acc, s) => acc + s.candidate_count, 0)} vazifa kandidati
          </span>
        )}
      </div>

      {/* Loading state */}
      {loading && sessions.length === 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {[1, 2, 3].map((i) => (
            <Card key={i} className="p-4 h-40 animate-pulse bg-muted/30" />
          ))}
        </div>
      )}

      {/* Error state */}
      {error && (
        <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          <div className="flex items-center gap-2">
            <MSIcon name="error" className="h-4 w-4 shrink-0" />
            <span>{error.includes("403") ? "Ruxsat yo'q — faqat rahbar va super admin ko'rishi mumkin" : `Xatolik: ${error}`}</span>
          </div>
        </div>
      )}

      {/* Empty state */}
      {!loading && !error && sessions.length === 0 && (
        <div className="flex flex-col items-center justify-center py-16 text-center gap-3">
          <div className="p-4 rounded-full bg-muted/50">
            <MSIcon name="mic_off" className="h-8 w-8 text-muted-foreground" />
          </div>
          <p className="font-medium">Hozirda faol yozish sessiyalari yo'q</p>
          <p className="text-xs text-muted-foreground max-w-sm">
            Xodimlar yozishni boshlaganda bu yerda jonli ma'lumotlar ko'rinadi.
          </p>
        </div>
      )}

      {/* Session cards grid */}
      {sessions.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {sessions.map((session) => {
            // Compute local duration: server duration + elapsed since last refresh
            const serverDur = session.duration_seconds;
            const elapsedSinceRefresh = lastRefresh
              ? Math.floor((Date.now() - lastRefresh.getTime()) / 1000)
              : 0;
            // tick is used to re-render every second
            void tick;
            const localDuration = serverDur + elapsedSinceRefresh;

            return (
              <SessionCard
                key={session.session_id}
                session={session}
                localDuration={localDuration}
              />
            );
          })}
        </div>
      )}
    </div>
  );
}
