"use client";

import { useState, useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { startupsApi, districtsApi } from "@hokimiyat/shared/api";
import type { Startup, District, StartupStatus } from "@hokimiyat/shared/types";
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

interface StartupFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  startup?: Startup | null;  // null = create mode
  onSuccess?: (startup: Startup) => void;
}

export function StartupFormDialog({
  open,
  onOpenChange,
  startup,
  onSuccess,
}: StartupFormDialogProps) {
  const qc = useQueryClient();
  const isEdit = !!startup;

  const [title, setTitle] = useState("");
  const [idea, setIdea] = useState("");
  const [districtId, setDistrictId] = useState<string>("");
  const [statusValue, setStatusValue] = useState<StartupStatus>("idea");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const STATUS_OPTIONS: { value: StartupStatus; label: string }[] = [
    { value: "idea", label: "G'oya" },
    { value: "mvp", label: "MVP" },
    { value: "dev", label: "Dev" },
    { value: "prod", label: "Prod" },
  ];

  // Fetch districts
  const { data: districtsData } = useQuery({
    queryKey: ["districts"],
    queryFn: () => districtsApi.list().then((r) => r.data as District[]),
    staleTime: 5 * 60 * 1000, // 5 min — rarely changes
  });
  const districts = districtsData ?? [];

  // Pre-fill on edit
  useEffect(() => {
    if (startup) {
      setTitle(startup.title);
      setIdea(startup.idea);
      setDistrictId(startup.district_id ?? "");
      setStatusValue(startup.status);
    } else {
      setTitle("");
      setIdea("");
      setDistrictId("");
      setStatusValue("idea");
    }
    setError(null);
  }, [startup, open]);

  const handleSubmit = async () => {
    if (!title.trim() || !idea.trim()) {
      setError("Nomi va g'oya majburiy");
      return;
    }
    if (!isEdit && !districtId) {
      setError("Tuman majburiy");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      let result: Startup;
      if (isEdit) {
        const body: { title: string; idea: string; district_id?: string } = {
          title: title.trim(),
          idea: idea.trim(),
        };
        if (districtId) body.district_id = districtId;
        const r = await startupsApi.update(startup!.id, body);
        result = r.data as Startup;
        qc.invalidateQueries({ queryKey: ["startup", startup!.id] });
      } else {
        const body = {
          title: title.trim(),
          idea: idea.trim(),
          district_id: districtId,
          status: statusValue,
        };
        const r = await startupsApi.create(body);
        result = r.data as Startup;
      }
      if (isEdit && statusValue !== startup!.status) {
        try {
          await startupsApi.setStatus(startup!.id, {
            to_status: statusValue,
          });
        } catch (e: unknown) {
          const err = e as { response?: { data?: { detail?: string } } };
          const d = err?.response?.data?.detail;
          throw new Error(
            typeof d === "string"
              ? d
              : "Bosqichni o'zgartirib bo'lmadi (forward-only).",
          );
        }
      }
      qc.invalidateQueries({ queryKey: ["startups"] });
      onSuccess?.(result);
      onOpenChange(false);
    } catch (e: unknown) {
      const err = e as { response?: { status?: number; data?: { detail?: string } }; message?: string };
      const status = err?.response?.status;
      const detail = err?.response?.data?.detail;
      if (status === 403) {
        setError("Sizda startup yaratish/tahrirlash huquqi yo'q.");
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

  const submitDisabled = saving || (!isEdit && !districtId);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{isEdit ? "Startapni tahrirlash" : "Yangi startup"}</DialogTitle>
        </DialogHeader>
        <div className="space-y-4 py-2">
          <div className="space-y-1">
            <Label htmlFor="su-title">Nomi *</Label>
            <Input
              id="su-title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Startup nomi"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="su-district">Tuman *</Label>
            <Select value={districtId} onValueChange={setDistrictId}>
              <SelectTrigger id="su-district">
                <SelectValue placeholder="Tumanni tanlang..." />
              </SelectTrigger>
              <SelectContent>
                {districts.map((d) => (
                  <SelectItem key={d.id} value={d.id}>
                    {d.name_uz}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1">
            <Label htmlFor="su-status">Bosqich *</Label>
            <Select value={statusValue} onValueChange={(v) => setStatusValue(v as StartupStatus)}>
              <SelectTrigger id="su-status">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {STATUS_OPTIONS.map((s) => (
                  <SelectItem key={s.value} value={s.value}>
                    {s.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1">
            <Label htmlFor="su-idea">G&apos;oya *</Label>
            <Textarea
              id="su-idea"
              value={idea}
              onChange={(e) => setIdea(e.target.value)}
              placeholder="Startap g'oyasini tasvirlang..."
              rows={5}
            />
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={saving}>
            Bekor qilish
          </Button>
          <Button onClick={handleSubmit} loading={saving} disabled={!isEdit && !districtId}>
            {saving ? "Saqlanmoqda..." : isEdit ? "Saqlash" : "Yaratish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
