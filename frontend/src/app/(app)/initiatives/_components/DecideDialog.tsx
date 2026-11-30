"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { initiativesApi } from "@hokimiyat/shared/api";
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

interface DecideDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initiativeId: string;
  onSuccess?: () => void;
}

type Decision = "approved" | "rejected";

export function DecideDialog({
  open,
  onOpenChange,
  initiativeId,
  onSuccess,
}: DecideDialogProps) {
  const qc = useQueryClient();
  const [decision, setDecision] = useState<Decision | null>(null);
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async () => {
    if (!decision) return;
    // reason is required when rejecting
    if (decision === "rejected" && !reason.trim()) {
      setError("Rad etish sababi majburiy");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await initiativesApi.decide(initiativeId, {
        decision,
        reason: reason.trim() || null,
      });
      qc.invalidateQueries({ queryKey: ["initiative", initiativeId] });
      qc.invalidateQueries({ queryKey: ["initiatives"] });
      setDecision(null);
      setReason("");
      onSuccess?.();
      onOpenChange(false);
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setError(
        axiosErr?.response?.data?.detail ?? "Qaror qabul qilishda xatolik yuz berdi.",
      );
    } finally {
      setSaving(false);
    }
  };

  const handleClose = () => {
    setDecision(null);
    setReason("");
    setError(null);
    onOpenChange(false);
  };

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Tashabbus bo&apos;yicha qaror</DialogTitle>
        </DialogHeader>
        <div className="space-y-4 py-2">
          {/* Decision toggle */}
          <div className="space-y-1">
            <Label>Qaror</Label>
            <div className="flex gap-3 pt-1">
              <button
                type="button"
                onClick={() => setDecision("approved")}
                className={`flex-1 rounded-lg border py-2.5 text-sm font-medium transition-colors ${
                  decision === "approved"
                    ? "border-emerald-600 bg-emerald-50 text-emerald-700"
                    : "border-border hover:bg-muted"
                }`}
              >
                Tasdiqlash
              </button>
              <button
                type="button"
                onClick={() => setDecision("rejected")}
                className={`flex-1 rounded-lg border py-2.5 text-sm font-medium transition-colors ${
                  decision === "rejected"
                    ? "border-red-500 bg-red-50 text-red-700"
                    : "border-border hover:bg-muted"
                }`}
              >
                Rad etish
              </button>
            </div>
          </div>

          {/* Reason — required on reject, optional on approve */}
          <div className="space-y-1">
            <Label htmlFor="decide-reason">
              Sabab
              {decision === "rejected" ? " *" : " (ixtiyoriy)"}
            </Label>
            <Textarea
              id="decide-reason"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder={
                decision === "rejected"
                  ? "Rad etish sababini kiriting..."
                  : "Qo'shimcha izoh (ixtiyoriy)..."
              }
              rows={3}
            />
          </div>

          {error && <p className="text-sm text-destructive">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={handleClose} disabled={saving}>
            Bekor qilish
          </Button>
          <Button
            onClick={handleSubmit}
            disabled={saving || !decision}
            className={
              decision === "rejected"
                ? "bg-red-600 hover:bg-red-700 text-white"
                : decision === "approved"
                  ? "bg-emerald-600 hover:bg-emerald-700 text-white"
                  : ""
            }
          >
            {saving ? "Saqlanmoqda..." : "Tasdiqlash"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
