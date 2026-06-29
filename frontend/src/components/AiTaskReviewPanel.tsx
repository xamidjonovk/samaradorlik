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
 * The panel polls for pending candidates once after mount (auto-refresh
 * after session end).  Manual refresh via the Reload button.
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
import { cn } from "@/lib/utils";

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

function priorityColor(p: string) {
  if (p === "high") return "text-red-600 dark:text-red-400";
  if (p === "low") return "text-green-600 dark:text-green-400";
  return "text-yellow-600 dark:text-yellow-400";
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
      if (edit.deadline_raw !== (candidate.deadline_raw ?? ""))
        payload.deadline_raw = edit.deadline_raw || undefined;
      if (edit.priority !== candidate.priority) payload.priority = edit.priority;
      await onApprove(candidate.id, payload);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }, [candidate, edit, onApprove]);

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
    <div className="rounded-lg border bg-card p-4 shadow-sm flex flex-col gap-3">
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
            <p className="font-medium text-sm truncate">{candidate.title}</p>
          )}
        </div>
        <span
          className={cn("text-xs font-semibold shrink-0", priorityColor(edit.priority))}
        >
          {priorityLabel(edit.priority)}
        </span>
      </div>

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

      {/* Non-editing summary */}
      {!editing && (
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
          {candidate.assignee_role && (
            <span>Rol: <span className="text-foreground">{candidate.assignee_role}</span></span>
          )}
          {candidate.deadline_raw && (
            <span>Muddat: <span className="text-foreground">{candidate.deadline_raw}</span></span>
          )}
          {candidate.description && (
            <span className="w-full line-clamp-2">{candidate.description}</span>
          )}
        </div>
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
          {busy ? "Saqlanmoqda…" : "Tasdiqlash"}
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
  );
}

export function AiTaskReviewPanel({ sessionId, className }: AiTaskReviewPanelProps) {
  const [candidates, setCandidates] = useState<AiTaskCandidateDTO[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetch = useCallback(async () => {
    if (!sessionId) return;
    setLoading(true);
    setError(null);
    try {
      const result = await listCandidates(sessionId, "pending_review");
      setCandidates(result.data);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, [sessionId]);

  // Auto-load when sessionId appears (after session end).
  useEffect(() => {
    if (sessionId) {
      void fetch();
    }
  }, [sessionId, fetch]);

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

  if (!sessionId) return null;

  return (
    <div className={cn("flex flex-col gap-3", className)}>
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">
          AI taklif qilgan vazifalar
          {candidates.length > 0 && (
            <span className="ml-2 rounded-full bg-primary/10 px-2 py-0.5 text-xs text-primary">
              {candidates.length}
            </span>
          )}
        </h2>
        <Button size="sm" variant="ghost" onClick={fetch} loading={loading}>
          {loading ? "Yuklanmoqda…" : "Yangilash"}
        </Button>
      </div>

      {error && (
        <p className="rounded bg-destructive/10 px-3 py-2 text-xs text-destructive">{error}</p>
      )}

      {!loading && !error && candidates.length === 0 && (
        <p className="text-xs text-muted-foreground">
          Kutilayotgan vazifa taklifi yo'q. Yig'ilish tugagandan keyin AI tahlil natijalarini
          tekshiring.
        </p>
      )}

      {candidates.map((c) => (
        <CandidateCard
          key={c.id}
          candidate={c}
          onApprove={handleApprove}
          onReject={handleReject}
        />
      ))}
    </div>
  );
}
