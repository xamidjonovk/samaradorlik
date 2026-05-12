"use client";

import { useState, useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { startupsApi, departmentsApi } from "@hokimiyat/shared/api";
import type { Startup } from "@hokimiyat/shared/types";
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

interface Department {
  id: string;
  name: string;
}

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
  const [departmentId, setDepartmentId] = useState<string>("");
  const [departments, setDepartments] = useState<Department[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Load departments once
  useEffect(() => {
    departmentsApi
      .list()
      .then((r) => {
        const data = r.data as Department[];
        setDepartments(data);
      })
      .catch(() => {});
  }, []);

  // Pre-fill on edit
  useEffect(() => {
    if (startup) {
      setTitle(startup.title);
      setIdea(startup.idea);
      setDepartmentId(startup.department_id ?? "");
    } else {
      setTitle("");
      setIdea("");
      setDepartmentId("");
    }
    setError(null);
  }, [startup, open]);

  const handleSubmit = async () => {
    if (!title.trim() || !idea.trim()) {
      setError("Nomi va g'oya majburiy");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const body = {
        title: title.trim(),
        idea: idea.trim(),
        department_id: departmentId || null,
      };
      let result: Startup;
      if (isEdit) {
        const r = await startupsApi.update(startup!.id, body);
        result = r.data as Startup;
        qc.invalidateQueries({ queryKey: ["startup", startup!.id] });
      } else {
        const r = await startupsApi.create(body);
        result = r.data as Startup;
      }
      qc.invalidateQueries({ queryKey: ["startups"] });
      onSuccess?.(result);
      onOpenChange(false);
    } catch {
      setError("Xatolik yuz berdi. Qayta urinib ko'ring.");
    } finally {
      setSaving(false);
    }
  };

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
            <Label htmlFor="su-idea">G&apos;oya *</Label>
            <Textarea
              id="su-idea"
              value={idea}
              onChange={(e) => setIdea(e.target.value)}
              placeholder="Startap g'oyasini tasvirlang..."
              rows={5}
            />
          </div>
          <div className="space-y-1">
            <Label>Bo&apos;lim (ixtiyoriy)</Label>
            <Select
              value={departmentId || "__none__"}
              onValueChange={(v) => setDepartmentId(v === "__none__" ? "" : v)}
            >
              <SelectTrigger>
                <SelectValue placeholder="Bo'limni tanlang" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="__none__">— Yo'q —</SelectItem>
                {departments.map((d) => (
                  <SelectItem key={d.id} value={d.id}>
                    {d.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={saving}>
            Bekor qilish
          </Button>
          <Button onClick={handleSubmit} disabled={saving}>
            {saving ? "Saqlanmoqda..." : isEdit ? "Saqlash" : "Yaratish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
