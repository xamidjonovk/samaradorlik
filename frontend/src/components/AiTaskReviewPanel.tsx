/**
 * AiTaskReviewPanel — shows AI-extracted task candidates for a session.
 *
 * The user can approve (with optional edits) or reject each candidate.
 * Approved candidates create real Task rows on the backend.
 * Rejected candidates are discarded with a reason.
 *
 * Usage:
 *   <AiTaskReviewPanel sessionId={id} />
 *
 * The panel keeps polling while transcription is in progress, then gives the
 * analysis worker a bounded window to publish candidates.
 */

"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AiTaskCandidateDTO,
  approveCandidate,
  ApprovePayload,
  listCandidates,
  rejectCandidate,
} from "@/lib/aiCandidateApi";
import { Button } from "@/components/ui/button";
import { AssigneeAutocomplete } from "@/components/AssigneeAutocomplete";
import { getSessionUtterances, TranscriptError } from "@/lib/audioApi";
import { cn } from "@/lib/utils";
import type { User } from "@hokimiyat/shared/types";

interface AiTaskReviewPanelProps {
  sessionId: string | null;
  className?: string;
}

interface EditState {
  title: string;
  description: string;
  assignee_role: string;
  deadline_raw: string;
  priority: "low" | "medium" | "high";
}

interface RejectState {
  reason: string;
}

function priorityLabel(p: string) {
  if (p === "high") return "Yuqori";
  if (p === "low") return "Past";
  return "O'rtacha";
}

// W5 pill styling for the priority chip.
function priorityChip(p: string) {
  if (p === "high") return "text-[#BE123C] bg-[#FFE4E6]";
  if (p === "low") return "text-[#059669] bg-[#D1FAE5]";
  return "text-[#D97706] bg-[#FEF3C7]";
}

function CandidateCard({
  candidate,
  onApprove,
  onReject,
}: {
  candidate: AiTaskCandidateDTO;
  onApprove: (id: string, payload: ApprovePayload) => Promise<void>;
  onReject: (id: string, reason: string) => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const [assignee, setAssignee] = useState<User | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [edit, setEdit] = useState<EditState>({
    title: candidate.title,
    description: candidate.description ?? "",
    assignee_role: candidate.assignee_role ?? "",
    deadline_raw: candidate.deadline_raw ?? "",
    priority: candidate.priority as "low" | "medium" | "high",
  });

  const [reject, setReject] = useState<RejectState>({ reason: "" });

  const handleApprove = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const payload: ApprovePayload = {};
      if (edit.title !== candidate.title) payload.title = edit.title;
      if (edit.description !== (candidate.description ?? ""))
        payload.description = edit.description || undefined;
      if (edit.assignee_role !== (candidate.assignee_role ?? ""))
        payload.assignee_role = edit.assignee_role || undefined;
      if (assignee) payload.assignee_user_id = assignee.id;
      if (edit.deadline_raw !== (candidate.deadline_raw ?? ""))
        payload.deadline_raw = edit.deadline_raw || undefined;
      if (edit.priority !== candidate.priority) payload.priority = edit.priority;
      await onApprove(candidate.id, payload);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }, [assignee, candidate, edit, onApprove]);

  const handleReject = useCallback(async () => {
    if (!reject.reason.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await onReject(candidate.id, reject.reason);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }, [candidate.id, reject.reason, onReject]);

  return (
    <div className="rounded-xl border border-[#E6EAF3] dark:border-border bg-card p-3.5 sm:p-4 flex gap-3">
      {/* W5 leading check square */}
      <div className="h-[22px] w-[22px] rounded-md bg-[#1814F3] flex items-center justify-center shrink-0 mt-0.5">
        <span
          className="font-[Material_Symbols_Rounded] text-base leading-none text-white"
          style={{ fontFamily: "'Material Symbols Rounded'" }}
        >
          check
        </span>
      </div>

      <div className="flex-1 min-w-0 flex flex-col gap-2">
      {/* Header */}
      <div className="flex items-start justify-between gap-2">
        <div className="flex-1 min-w-0">
          {editing ? (
            <input
              className="w-full rounded border bg-background px-2 py-1 text-sm font-medium focus:outline-none focus:ring-2 focus:ring-primary"
              value={edit.title}
              onChange={(e) => setEdit((s) => ({ ...s, title: e.target.value }))}
              disabled={busy}
            />
          ) : (
            <p className="font-semibold text-sm text-[#343C6A] dark:text-foreground">
              {candidate.title}
            </p>
          )}
        </div>
      </div>

      {/* W5 chip row (non-editing) */}
      {!editing && (
        <div className="flex flex-wrap items-center gap-2">
          {(candidate.assignee_name_hint || candidate.assignee_role) && (
            <span className="text-[11px] font-bold text-[#396AFF] bg-[#EAF0FF] px-2.5 py-[3px] rounded-full">
              {candidate.assignee_name_hint ?? candidate.assignee_role}
            </span>
          )}
          <span
            className={cn(
              "text-[11px] font-bold px-2.5 py-[3px] rounded-full",
              priorityChip(edit.priority)
            )}
          >
            {priorityLabel(edit.priority)}
          </span>
          {candidate.deadline_raw && (
            <span className="text-[11px] font-semibold text-[#9AA6C7]">
              Muddat {candidate.deadline_raw}
            </span>
          )}
        </div>
      )}

      {/* Editable fields */}
      {editing && (
        <div className="flex flex-col gap-2 text-xs">
          <label className="flex flex-col gap-0.5">
            <span className="text-muted-foreground">Tavsif</span>
            <textarea
              className="rounded border bg-background px-2 py-1 resize-none focus:outline-none focus:ring-2 focus:ring-primary"
              rows={2}
              value={edit.description}
              onChange={(e) => setEdit((s) => ({ ...s, description: e.target.value }))}
              disabled={busy}
            />
          </label>
          <label className="flex flex-col gap-0.5">
            <span className="text-muted-foreground">Rol / Bo'lim</span>
            <input
              className="rounded border bg-background px-2 py-1 focus:outline-none focus:ring-2 focus:ring-primary"
              value={edit.assignee_role}
              onChange={(e) => setEdit((s) => ({ ...s, assignee_role: e.target.value }))}
              disabled={busy}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-muted-foreground">Ijrochi</span>
            {candidate.assignee_name_hint && !assignee && (
              <span className="text-[11px] text-[#396AFF]">
                AI taklifi: {candidate.assignee_name_hint}
              </span>
            )}
            <AssigneeAutocomplete
              value={assignee}
              onChange={setAssignee}
              disabled={busy}
            />
          </label>
          <label className="flex flex-col gap-0.5">
            <span className="text-muted-foreground">Muddat (ISO yoki "3 days")</span>
            <input
              className="rounded border bg-background px-2 py-1 focus:outline-none focus:ring-2 focus:ring-primary"
              value={edit.deadline_raw}
              onChange={(e) => setEdit((s) => ({ ...s, deadline_raw: e.target.value }))}
              disabled={busy}
            />
          </label>
          <label className="flex flex-col gap-0.5">
            <span className="text-muted-foreground">Muhimlik</span>
            <select
              className="rounded border bg-background px-2 py-1 focus:outline-none focus:ring-2 focus:ring-primary"
              value={edit.priority}
              onChange={(e) =>
                setEdit((s) => ({
                  ...s,
                  priority: e.target.value as "low" | "medium" | "high",
                }))
              }
              disabled={busy}
            >
              <option value="low">Past</option>
              <option value="medium">O'rtacha</option>
              <option value="high">Yuqori</option>
            </select>
          </label>
        </div>
      )}

      {/* Non-editing description */}
      {!editing && candidate.description && (
        <p className="text-xs text-muted-foreground line-clamp-2">
          {candidate.description}
        </p>
      )}

      {/* Reject reason input */}
      {rejecting && (
        <div className="flex flex-col gap-1 text-xs">
          <label className="text-muted-foreground">Rad etish sababi</label>
          <textarea
            className="rounded border bg-background px-2 py-1 resize-none focus:outline-none focus:ring-2 focus:ring-primary"
            rows={2}
            placeholder="Nima uchun bu vazifani rad etayapsiz?"
            value={reject.reason}
            onChange={(e) => setReject({ reason: e.target.value })}
            disabled={busy}
          />
        </div>
      )}

      {error && (
        <p className="text-xs text-destructive rounded bg-destructive/10 px-2 py-1">{error}</p>
      )}

      {/* Action buttons */}
      <div className="flex flex-wrap gap-2 pt-1">
        <Button
          size="sm"
          variant="default"
          loading={busy}
          onClick={handleApprove}
        >
          {busy ? "Saqlanmoqda…" : "Topshiriq yaratish"}
        </Button>

        {!rejecting && (
          <Button
            size="sm"
            variant="ghost"
            disabled={busy}
            onClick={() => {
              setEditing(false);
              setRejecting(true);
            }}
          >
            Rad etish
          </Button>
        )}

        {rejecting && (
          <>
            <Button
              size="sm"
              variant="destructive"
              loading={busy}
              disabled={!reject.reason.trim()}
              onClick={handleReject}
            >
              Tasdiqlash (rad)
            </Button>
            <Button
              size="sm"
              variant="ghost"
              disabled={busy}
              onClick={() => setRejecting(false)}
            >
              Bekor qilish
            </Button>
          </>
        )}

        {!rejecting && (
          <Button
            size="sm"
            variant="outline"
            disabled={busy}
            onClick={() => setEditing((v) => !v)}
          >
            {editing ? "Yopish" : "Tahrirlash"}
          </Button>
        )}
      </div>
      </div>
    </div>
  );
}

export function AiTaskReviewPanel({ sessionId, className }: AiTaskReviewPanelProps) {
  const [candidates, setCandidates] = useState<AiTaskCandidateDTO[]>([]);
  const [loading, setLoading] = useState(false);
  const [polling, setPolling] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetch = useCallback(async () => {
    if (!sessionId) return null;
    setLoading(true);
    setError(null);
    try {
      const result = await listCandidates(sessionId, "pending_review");
      setCandidates(result.data);
      if (result.data.length > 0) setPolling(false);
      return result.data.length;
    } catch (e) {
      setError((e as Error).message);
      setPolling(false);
      return null;
    } finally {
      setLoading(false);
    }
  }, [sessionId]);

  // Do not start the candidate timeout until transcription is actually ready.
  // Otherwise long meetings outlive the old fixed two-minute polling window.
  useEffect(() => {
    if (!sessionId) return;

    let cancelled = false;
    let timer: number | undefined;
    let readyAttempts = 0;
    setPolling(true);

    const poll = async () => {
      const count = await fetch();
      if (cancelled || count === null || count > 0) return;

      try {
        await getSessionUtterances(sessionId);
        readyAttempts += 1;
      } catch (err) {
        if (cancelled) return;
        if (err instanceof TranscriptError && err.status === 425) {
          timer = window.setTimeout(poll, 2500);
          return;
        }
        if (!(err instanceof TranscriptError) || err.status >= 500) {
          timer = window.setTimeout(poll, 2500);
          return;
        }
        setPolling(false);
        return;
      }

      // Keep the original two-minute analysis window after shortening the
      // polling cadence from 4s to 2s for faster perceived completion.
      if (readyAttempts >= 60) {
        setPolling(false);
        return;
      }
      timer = window.setTimeout(poll, 2000);
    };

    void poll();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [sessionId, fetch]);

  const [bulkBusy, setBulkBusy] = useState(false);

  const handleApprove = useCallback(
    async (id: string, payload: ApprovePayload) => {
      await approveCandidate(id, payload);
      setCandidates((prev) => prev.filter((c) => c.id !== id));
    },
    []
  );

  const handleReject = useCallback(async (id: string, reason: string) => {
    await rejectCandidate(id, reason);
    setCandidates((prev) => prev.filter((c) => c.id !== id));
  }, []);

  // Bulk: approve every pending candidate as-is (no edits).
  const approveAll = useCallback(async () => {
    setBulkBusy(true);
    try {
      const ids = candidates.map((c) => c.id);
      await Promise.allSettled(ids.map((id) => approveCandidate(id, {})));
      setCandidates((prev) => prev.filter((c) => !ids.includes(c.id)));
    } finally {
      setBulkBusy(false);
    }
  }, [candidates]);

  // Bulk: reject every pending candidate with a generic reason.
  const rejectAll = useCallback(async () => {
    setBulkBusy(true);
    try {
      const ids = candidates.map((c) => c.id);
      await Promise.allSettled(
        ids.map((id) => rejectCandidate(id, "Ommaviy rad etildi"))
      );
      setCandidates((prev) => prev.filter((c) => !ids.includes(c.id)));
    } finally {
      setBulkBusy(false);
    }
  }, [candidates]);

  if (!sessionId) return null;

  const count = candidates.length;

  return (
    <div
      className={cn(
        "rounded-[20px] bg-card border border-border/40 p-6 shadow-[0_12px_32px_-20px_rgba(20,24,60,.28)]",
        className
      )}
    >
      {/* W5 header — gradient icon + subtitle + bulk actions */}
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2.5">
          <span className="h-9 w-9 rounded-[10px] bg-[linear-gradient(135deg,#8B5CF6,#396AFF)] flex items-center justify-center shrink-0">
            <span
              className="font-[Material_Symbols_Rounded] text-[22px] leading-none text-white"
              style={{ fontFamily: "'Material Symbols Rounded'" }}
            >
              auto_awesome
            </span>
          </span>
          <div>
            <div className="text-base font-bold text-[#343C6A] dark:text-foreground">
              AI takliflari
            </div>
            <div className="text-xs text-muted-foreground">
              {count > 0
                ? `Audiodan ${count} ta vazifa aniqlandi`
                : polling
                  ? "AI topshiriqlarni ajratmoqda…"
                  : "Kutilayotgan taklif yo'q"}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {count > 0 && (
            <>
              <button
                type="button"
                onClick={rejectAll}
                disabled={bulkBusy}
                className="text-[12.5px] font-semibold text-[#5A6180] bg-[#F3F5FA] hover:bg-[#E9EDF6] disabled:opacity-50 px-3.5 py-2 rounded-[10px] transition-colors"
              >
                Barchasini rad
              </button>
              <button
                type="button"
                onClick={approveAll}
                disabled={bulkBusy}
                className="text-[12.5px] font-semibold text-white bg-[#1814F3] hover:bg-[#1410d0] disabled:opacity-50 px-3.5 py-2 rounded-[10px] transition-colors"
              >
                {count} ta topshiriq yaratish
              </button>
            </>
          )}
          <Button size="sm" variant="ghost" onClick={fetch} loading={loading}>
            {loading ? "…" : "Yangilash"}
          </Button>
        </div>
      </div>

      {error && (
        <p className="mt-4 rounded bg-destructive/10 px-3 py-2 text-xs text-destructive">
          {error}
        </p>
      )}

      {!loading && !polling && !error && count === 0 && (
        <p className="mt-4 text-xs text-muted-foreground">
          Kutilayotgan vazifa taklifi yo&apos;q. Yig&apos;ilish tugagandan keyin
          AI tahlil natijalarini tekshiring.
        </p>
      )}

      {count > 0 && (
        <div className="mt-[18px] flex flex-col gap-3">
          {candidates.map((c) => (
            <CandidateCard
              key={c.id}
              candidate={c}
              onApprove={handleApprove}
              onReject={handleReject}
            />
          ))}
        </div>
      )}
    </div>
  );
}
