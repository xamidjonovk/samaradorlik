"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { startupsApi } from "@hokimiyat/shared/api";
import type { Startup, StartupStatus } from "@hokimiyat/shared/types";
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

const NEXT_STATUS: Record<StartupStatus, StartupStatus | null> = {
  idea: "mvp",
  mvp: "dev",
  dev: "prod",
  prod: null,
};

const STATUS_LABEL: Record<StartupStatus, string> = {
  idea: "G'oya",
  mvp: "MVP",
  dev: "Dev",
  prod: "Prod",
};

interface StatusTransitionDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  startup: Startup;
  onSuccess?: () => void;
}

export function StatusTransitionDialog({
  open,
  onOpenChange,
  startup,
  onSuccess,
}: StatusTransitionDialogProps) {
  const qc = useQueryClient();
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const nextStatus = NEXT_STATUS[startup.status];

  const handleSubmit = async () => {
    if (!nextStatus) return;
    setSaving(true);
    setError(null);
    try {
      await startupsApi.setStatus(startup.id, {
        to_status: nextStatus,
        note: note.trim() || null,
      });
      qc.invalidateQueries({ queryKey: ["startup", startup.id] });
      qc.invalidateQueries({ queryKey: ["startups"] });
      setNote("");
      onSuccess?.();
      onOpenChange(false);
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setError(
        axiosErr?.response?.data?.detail ??
          "Status o'zgartirishda xatolik yuz berdi.",
      );
    } finally {
      setSaving(false);
    }
  };

  if (!nextStatus) {
    return (
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent className="sm:max-w-sm">
          <DialogHeader>
            <DialogTitle>Status o&apos;zgartirish</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">
            Bu startup allaqachon eng yuqori statusda (<strong>Prod</strong>).
          </p>
          <DialogFooter>
            <Button onClick={() => onOpenChange(false)}>Yopish</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    );
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Status o&apos;zgartirish</DialogTitle>
        </DialogHeader>
        <div className="space-y-4 py-2">
          <p className="text-sm">
            <strong>{STATUS_LABEL[startup.status]}</strong>
            {" → "}
            <strong>{STATUS_LABEL[nextStatus]}</strong>
          </p>
          <div className="space-y-1">
            <Label htmlFor="st-note">Izoh (ixtiyoriy)</Label>
            <Textarea
              id="st-note"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Bu o'zgarish haqida qo'shimcha ma'lumot..."
              rows={3}
            />
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={saving}>
            Bekor qilish
          </Button>
          <Button onClick={handleSubmit} disabled={saving}>
            {saving ? "O'zgartirilmoqda..." : "Tasdiqlash"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
