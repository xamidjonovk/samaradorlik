/**
 * ReviewerTaskCard — shows one AI candidate with approve/reject controls,
 * inline editing, and a "Play segment" button that seeks the audio player.
 *
 * Projects: projects-v3fx
 */
"use client";

import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { AssigneeAutocomplete } from "@/components/AssigneeAutocomplete";
import type { AudioPlayerHandle } from "@/components/AudioPlayerWithSeek";
import type { AiCandidate } from "@/lib/reviewApi";
import { approveCandidate, rejectCandidate } from "@/lib/reviewApi";
import type { User } from "@hokimiyat/shared/types";

interface ReviewerTaskCardProps {
  candidate: AiCandidate;
  audioPlayerRef: React.RefObject<AudioPlayerHandle | null>;
  onReviewed: (id: string, action: "approved" | "rejected") => void;
}

export function ReviewerTaskCard({
  candidate,
  audioPlayerRef,
  onReviewed,
}: ReviewerTaskCardProps) {
  const [title, setTitle] = useState(candidate.title);
  const [description, setDescription] = useState(candidate.description ?? "");
  const [deadline, setDeadline] = useState(
    candidate.deadline_raw ? _parseDeadlineToDate(candidate.deadline_raw) : ""
  );
  const [priority, setPriority] = useState(candidate.priority ?? "medium");
  const [assignee, setAssignee] = useState<User | null>(null);

  const [loading, setLoading] = useState(false);
  const [rejectOpen, setRejectOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  const isSegmentPlayable =
    candidate.segment_start_ms !== null && candidate.segment_end_ms !== null;

  function handlePlaySegment() {
    if (!audioPlayerRef.current || candidate.segment_start_ms === null) return;
    // Set end time on player, then seek
    const handle = audioPlayerRef.current;
    // AudioPlayerWithSeek will auto-pause at segmentEndMs if we expose a way to set it.
    // For now, just seek to start (auto-pause handled by parent setting segmentEndMs prop).
    handle.seekToMs(candidate.segment_start_ms);
  }

  async function handleApprove() {
    setLoading(true);
    setError(null);
    try {
      await approveCandidate(candidate.id, {
        title: title.trim() || undefined,
        description: description.trim() || undefined,
        assignee_user_id: assignee?.id,
        deadline_raw: deadline || undefined,
        priority,
      });
      onReviewed(candidate.id, "approved");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function handleReject() {
    if (!rejectReason.trim()) return;
    setLoading(true);
    setError(null);
    try {
      await rejectCandidate(candidate.id, rejectReason.trim());
      setRejectOpen(false);
      onReviewed(candidate.id, "rejected");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="rounded-lg border bg-card p-4 space-y-3 shadow-sm">
      {/* Title */}
      <input
        className="w-full font-semibold text-sm bg-transparent border-b border-transparent hover:border-border focus:border-primary outline-none pb-0.5"
        value={title}
        onChange={(e) => setTitle(e.target.value)}
      />

      {/* Description */}
      <textarea
        className="w-full text-xs text-muted-foreground bg-transparent border rounded px-2 py-1 resize-none min-h-[56px] focus:outline-none focus:border-primary"
        value={description}
        placeholder="Tavsif..."
        onChange={(e) => setDescription(e.target.value)}
      />

      {/* Assignee */}
      <div className="space-y-1">
        <label className="text-xs font-medium">Ijrochi</label>
        {candidate.assignee_name_hint && (
          <Badge variant="outline" className="text-xs mr-1">
            {candidate.assignee_name_hint}
          </Badge>
        )}
        <AssigneeAutocomplete
          value={assignee}
          onChange={setAssignee}
          disabled={loading}
        />
      </div>

      {/* Deadline + Priority */}
      <div className="flex gap-2">
        <div className="flex-1 space-y-1">
          <label className="text-xs font-medium">Muddat</label>
          <input
            type="date"
            className="w-full text-xs border rounded px-2 py-1 bg-transparent focus:outline-none focus:border-primary"
            value={deadline}
            onChange={(e) => setDeadline(e.target.value)}
            disabled={loading}
          />
        </div>
        <div className="w-32 space-y-1">
          <label className="text-xs font-medium">Muhimlik</label>
          <select
            className="w-full text-xs border rounded px-2 py-1 bg-transparent focus:outline-none"
            value={priority}
            onChange={(e) => setPriority(e.target.value)}
            disabled={loading}
          >
            <option value="low">Past</option>
            <option value="medium">O'rta</option>
            <option value="high">Yuqori</option>
          </select>
        </div>
      </div>

      {/* Play segment */}
      {isSegmentPlayable && (
        <Button
          variant="outline"
          size="sm"
          className="text-xs"
          onClick={handlePlaySegment}
          disabled={loading}
        >
          ▶ Segmentni ijro etish ({_fmtMs(candidate.segment_start_ms!)} – {_fmtMs(candidate.segment_end_ms!)})
        </Button>
      )}

      {error && <p className="text-xs text-destructive">{error}</p>}

      {/* Approve / Reject */}
      <div className="flex gap-2 pt-1">
        <Button
          size="sm"
          onClick={handleApprove}
          loading={loading}
          className="flex-1"
        >
          {loading ? "Saqlanmoqda..." : "Tasdiqlash"}
        </Button>
        <Button
          size="sm"
          variant="destructive"
          onClick={() => setRejectOpen(true)}
          disabled={loading}
        >
          Rad etish
        </Button>
      </div>

      {/* Reject reason dialog */}
      <Dialog open={rejectOpen} onOpenChange={setRejectOpen}>
        <DialogContent>
          <h3 className="font-semibold text-sm mb-2">Rad etish sababi</h3>
          <textarea
            className="w-full border rounded p-2 text-sm min-h-[80px] focus:outline-none focus:border-primary"
            placeholder="Sabab kiriting..."
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
          />
          <div className="flex justify-end gap-2 mt-2">
            <Button variant="outline" size="sm" onClick={() => setRejectOpen(false)}>
              Bekor
            </Button>
            <Button
              variant="destructive"
              size="sm"
              onClick={handleReject}
              loading={loading}
              disabled={!rejectReason.trim()}
            >
              Rad etish
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function _parseDeadlineToDate(raw: string): string {
  // Try ISO date
  if (/^\d{4}-\d{2}-\d{2}/.test(raw)) return raw.slice(0, 10);
  // Try relative "N days"
  const m = /^(\d+)\s*days?/i.exec(raw);
  if (m) {
    const d = new Date();
    d.setDate(d.getDate() + parseInt(m[1]));
    return d.toISOString().slice(0, 10);
  }
  return "";
}

function _fmtMs(ms: number): string {
  const s = Math.floor(ms / 1000);
  const m = Math.floor(s / 60);
  const sec = s % 60;
  return `${m}:${sec.toString().padStart(2, "0")}`;
}
