"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { tasksApi } from "@hokimiyat/shared/api";
import type {
  EffortRange,
  TaskPriority,
  TaskReviewResult,
} from "@hokimiyat/shared/types";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { formatUzDate } from "@/lib/businessCalendar";

// samaradorlik-hpj: the six buckets the backend accepts. `value` is the wire
// string (the backend enum stores these labels verbatim) and `label` is the
// Uzbek display text — never post the label.
const ESTIMATE_OPTIONS: { value: EffortRange; label: string }[] = [
  { value: "<1h", label: "1 soatdan kam" },
  { value: "1-4h", label: "1-4 soat" },
  { value: "1 day", label: "1 kun" },
  { value: "2-3 days", label: "2-3 kun" },
  { value: "4-7 days", label: "4-7 kun" },
  { value: ">1 week", label: "1 haftadan ko'p" },
];

const PRIORITY_LABEL: Record<TaskPriority, string> = {
  high: "Yuqori",
  medium: "O'rta",
  low: "Past",
};

type DeadlineChoice = "ack" | "request";

// <input type="datetime-local"> reads/writes LOCAL wall-clock. Convert the
// current instant to a "YYYY-MM-DDTHH:mm" local string so the min= clamp lines
// up with what the user types (Asia/Tashkent = +05:00 would drift 5h in UTC).
function toLocalDatetimeValue(d: Date): string {
  const off = d.getTimezoneOffset() * 60_000;
  return new Date(d.getTime() - off).toISOString().slice(0, 16);
}

interface TaskReviewDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  taskId: string;
  priority: TaskPriority;
  deadline?: string;
  onSuccess?: () => void;
}

export function TaskReviewDialog({
  open,
  onOpenChange,
  taskId,
  priority,
  deadline,
  onSuccess,
}: TaskReviewDialogProps) {
  const qc = useQueryClient();
  const [estimate, setEstimate] = useState<EffortRange | null>(null);
  const [priorityAck, setPriorityAck] = useState(false);
  const [deadlineChoice, setDeadlineChoice] = useState<DeadlineChoice>("ack");
  const [requestedDeadline, setRequestedDeadline] = useState("");
  const [deadlineReason, setDeadlineReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Kept after a successful submit so the impossible-plan warning stays on
  // screen instead of the dialog vanishing without explanation.
  const [warning, setWarning] = useState<string | null>(null);

  function reset() {
    setEstimate(null);
    setPriorityAck(false);
    setDeadlineChoice("ack");
    setRequestedDeadline("");
    setDeadlineReason("");
    setError(null);
    setWarning(null);
  }

  const requestingChange = deadlineChoice === "request";

  const handleSubmit = async () => {
    if (!estimate) {
      setError("Mehnat hajmini tanlang");
      return;
    }
    // Mirror the server validator so the user never sees a raw 422.
    if (requestingChange) {
      if (!requestedDeadline) {
        setError("Yangi muddatni tanlang");
        return;
      }
      if (new Date(requestedDeadline).getTime() <= Date.now()) {
        setError("Yangi muddat kelajakda bo'lishi kerak");
        return;
      }
      if (deadlineReason.trim().length < 3) {
        setError("Muddatni o'zgartirish sababi majburiy (kamida 3 ta belgi)");
        return;
      }
    }
    setSaving(true);
    setError(null);
    try {
      const res = await tasksApi.submitReview(taskId, {
        estimate,
        priority_ack: priorityAck,
        // Requesting a change is the explicit opposite of acknowledging.
        deadline_ack: requestingChange ? false : true,
        ...(requestingChange
          ? {
              requested_deadline: new Date(requestedDeadline).toISOString(),
              deadline_reason: deadlineReason.trim(),
            }
          : {}),
      });
      qc.invalidateQueries({ queryKey: ["task", taskId] });
      qc.invalidateQueries({ queryKey: ["tasks"] });
      onSuccess?.();

      const data = res.data as TaskReviewResult;
      if (data?.estimate_exceeds_deadline) {
        // Keep the dialog open to deliver the warning; the review itself is
        // already persisted at this point.
        setWarning(
          "Sizning baholashingiz qolgan vaqtga sig'maydi. Hoziroq boshlang yoki muddatni o'zgartirishni so'rang.",
        );
        return;
      }
      reset();
      onOpenChange(false);
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setError(
        axiosErr?.response?.data?.detail ??
          "Baholashni saqlashda xatolik yuz berdi.",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        if (!v) reset();
        onOpenChange(v);
      }}
    >
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Topshiriqni baholash</DialogTitle>
        </DialogHeader>

        {warning ? (
          <div className="space-y-4 py-2">
            <p className="text-sm text-amber-700">{warning}</p>
            <DialogFooter>
              <Button
                onClick={() => {
                  reset();
                  onOpenChange(false);
                }}
              >
                Tushunarli
              </Button>
            </DialogFooter>
          </div>
        ) : (
          <>
            <div className="space-y-4 py-2">
              <div className="space-y-1">
                <Label>Taxminiy mehnat hajmi *</Label>
                <div className="grid grid-cols-2 gap-2">
                  {ESTIMATE_OPTIONS.map((o) => (
                    <button
                      key={o.value}
                      type="button"
                      onClick={() => setEstimate(o.value)}
                      className={`rounded-lg border py-2.5 text-sm font-medium transition-colors ${
                        estimate === o.value
                          ? "border-primary bg-primary/10 text-primary"
                          : "border-border hover:bg-muted"
                      }`}
                    >
                      {o.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-1">
                <Label>Muhimlik: {PRIORITY_LABEL[priority]}</Label>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    className="h-4 w-4"
                    checked={priorityAck}
                    onChange={(e) => setPriorityAck(e.target.checked)}
                  />
                  Muhimlik darajasi bilan tanishdim
                </label>
              </div>

              <div className="space-y-2">
                <Label>
                  Muddat
                  {deadline ? `: ${formatUzDate(deadline)}` : " belgilanmagan"}
                </Label>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setDeadlineChoice("ack")}
                    className={`flex-1 rounded-lg border py-2.5 text-sm font-medium transition-colors ${
                      deadlineChoice === "ack"
                        ? "border-emerald-600 bg-emerald-50 text-emerald-700"
                        : "border-border hover:bg-muted"
                    }`}
                  >
                    Qabul qilaman
                  </button>
                  <button
                    type="button"
                    onClick={() => setDeadlineChoice("request")}
                    className={`flex-1 rounded-lg border py-2.5 text-sm font-medium transition-colors ${
                      deadlineChoice === "request"
                        ? "border-amber-600 bg-amber-50 text-amber-700"
                        : "border-border hover:bg-muted"
                    }`}
                  >
                    O&apos;zgartirishni so&apos;rash
                  </button>
                </div>
              </div>

              {requestingChange && (
                <>
                  <div className="space-y-1">
                    <Label htmlFor="rv-deadline">Yangi muddat *</Label>
                    <input
                      id="rv-deadline"
                      type="datetime-local"
                      className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
                      min={toLocalDatetimeValue(new Date())}
                      value={requestedDeadline}
                      onChange={(e) => setRequestedDeadline(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="rv-reason">Sabab *</Label>
                    <Textarea
                      id="rv-reason"
                      rows={3}
                      placeholder="Kamida 3 ta belgi..."
                      value={deadlineReason}
                      onChange={(e) => setDeadlineReason(e.target.value)}
                    />
                  </div>
                </>
              )}

              {error && <p className="text-sm text-destructive">{error}</p>}
            </div>

            <DialogFooter>
              <Button
                variant="outline"
                onClick={() => onOpenChange(false)}
                disabled={saving}
              >
                Bekor qilish
              </Button>
              <Button onClick={handleSubmit} loading={saving}>
                {saving ? "Saqlanmoqda..." : "Yuborish"}
              </Button>
            </DialogFooter>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
