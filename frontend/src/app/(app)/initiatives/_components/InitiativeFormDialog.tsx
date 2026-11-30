"use client";

import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { initiativesApi } from "@hokimiyat/shared/api";
import type { Initiative } from "@hokimiyat/shared/types";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

interface InitiativeFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initiative?: Initiative | null; // null = create mode
  onSuccess?: (initiative: Initiative) => void;
}

export function InitiativeFormDialog({
  open,
  onOpenChange,
  initiative,
  onSuccess,
}: InitiativeFormDialogProps) {
  const qc = useQueryClient();
  const isEdit = !!initiative;

  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Pre-fill on edit / reset on create open
  useEffect(() => {
    if (initiative) {
      setTitle(initiative.title);
      setBody(initiative.body);
    } else {
      setTitle("");
      setBody("");
    }
    setError(null);
  }, [initiative, open]);

  const handleSubmit = async () => {
    if (!title.trim()) {
      setError("Sarlavha majburiy");
      return;
    }
    if (!body.trim()) {
      setError("Mazmun majburiy");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      let result: Initiative;
      if (isEdit) {
        const r = await initiativesApi.update(initiative!.id, {
          title: title.trim(),
          body: body.trim(),
        });
        result = r.data as Initiative;
        qc.invalidateQueries({ queryKey: ["initiative", initiative!.id] });
      } else {
        const r = await initiativesApi.create({
          title: title.trim(),
          body: body.trim(),
        });
        result = r.data as Initiative;
      }
      qc.invalidateQueries({ queryKey: ["initiatives"] });
      onSuccess?.(result);
      onOpenChange(false);
    } catch (e: unknown) {
      const err = e as {
        response?: { status?: number; data?: { detail?: string } };
        message?: string;
      };
      const status = err?.response?.status;
      const detail = err?.response?.data?.detail;
      if (status === 403) {
        setError("Sizda tashabbus yaratish/tahrirlash huquqi yo'q.");
      } else if (detail) {
        setError(typeof detail === "string" ? detail : JSON.stringify(detail));
      } else if (err?.message) {
        setError(err.message);
      } else {
        setError("Xatolik yuz berdi. Qayta urinib ko'ring.");
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>
            {isEdit ? "Tashabbusni tahrirlash" : "Yangi tashabbus"}
          </DialogTitle>
        </DialogHeader>
        <div className="space-y-4 py-2">
          <div className="space-y-1">
            <Label htmlFor="init-title">Sarlavha *</Label>
            <Input
              id="init-title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Tashabbus sarlavhasi"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="init-body">Mazmun *</Label>
            <Textarea
              id="init-body"
              value={body}
              onChange={(e) => setBody(e.target.value)}
              placeholder="Tashabbusni batafsil tasvirlang..."
              rows={6}
            />
          </div>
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
          <Button
            onClick={handleSubmit}
            disabled={saving || !title.trim() || !body.trim()}
          >
            {saving
              ? "Saqlanmoqda..."
              : isEdit
                ? "Saqlash"
                : "Qoralama yaratish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
