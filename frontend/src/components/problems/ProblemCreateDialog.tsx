"use client";

import { useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { problemsApi } from "@hokimiyat/shared/api";
import type { ProblemConfidentiality, ProblemSeverity } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { MSIcon } from "@/components/ui/ms-icon";

const detail = (e: unknown) => (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? "Amal bajarilmadi. Qayta urinib ko‘ring.";

export function ProblemCreateDialog({
  open,
  onOpenChange,
  taskId,
  responseId,
}: {
  open: boolean;
  onOpenChange: (value: boolean) => void;
  taskId?: string;
  responseId?: string;
}) {
  const qc = useQueryClient();
  const router = useRouter();
  const fileRef = useRef<HTMLInputElement>(null);

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [impact, setImpact] = useState("");
  const [location, setLocation] = useState("");
  const [severity, setSeverity] = useState<ProblemSeverity>("medium");
  const [confidentiality, setConfidentiality] = useState<ProblemConfidentiality>("normal");
  const [files, setFiles] = useState<File[]>([]);
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const reset = () => {
    setTitle("");
    setDescription("");
    setImpact("");
    setLocation("");
    setSeverity("medium");
    setConfidentiality("normal");
    setFiles([]);
    setConsent(false);
    setError(null);
    if (fileRef.current) fileRef.current.value = "";
  };

  const create = useMutation({
    mutationFn: async () => {
      const result = await problemsApi.create({
        title: title.trim(),
        initial_description: description.trim(),
        impact_description: impact.trim() || undefined,
        source_type: taskId ? "task_response" : "standalone",
        linked_task_id: taskId,
        linked_response_id: responseId,
        severity,
        confidentiality,
      });

      const problem = result.data as { id: string; version: number };

      // Case versioni o‘zgarmasligi uchun fayllarni ketma-ket yuklaymiz.
      for (const file of files) {
        const { data: current } = await problemsApi.get(problem.id);
        await problemsApi.uploadFile(problem.id, file, current.version);
      }

      if (consent) {
        const { data: current } = await problemsApi.get(problem.id);
        await problemsApi.startAnalysis(problem.id, {
          consent: true,
          expected_version: current.version,
        });
      }

      return problem;
    },
    onSuccess: (problem) => {
      qc.invalidateQueries({ queryKey: ["problems"] });
      reset();
      onOpenChange(false);
      router.push(`/problems/${problem.id}`);
    },
    onError: (e) => setError(detail(e)),
  });

  const canSave = title.trim().length >= 3 && description.trim().length >= 10 && !create.isPending;

  return (
    <Dialog
      open={open}
      onOpenChange={(value) => {
        onOpenChange(value);
        if (!value) reset();
      }}
    >
      <DialogContent className="max-h-[92dvh] max-w-2xl overflow-y-auto border-border bg-card p-4 sm:p-6">
        <DialogHeader>
          <DialogTitle>Muammoli vaziyatni qayd etish</DialogTitle>
          <DialogDescription>
            Avval faktlar va dalillar saqlanadi. Rahbarga faqat siz tasdiqlagandan keyin chiqadi.
          </DialogDescription>
        </DialogHeader>

        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1 sm:col-span-2">
            <Label htmlFor="problem-title">Qisqa sarlavha</Label>
            <Input id="problem-title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Nima sodir bo‘ldi?" maxLength={240} />
          </div>

          <div className="space-y-1 sm:col-span-2">
            <Label htmlFor="problem-description">Vaziyat tafsiloti</Label>
            <Textarea id="problem-description" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Kuzatilgan faktlar, vaqt va ketma-ketlikni yozing…" rows={5} />
          </div>

          <div className="space-y-1">
            <Label htmlFor="problem-location">Qayerda sodir bo‘ldi</Label>
            <Input id="problem-location" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="Bo‘lim, tuman yoki obyekt" />
          </div>

          <div className="space-y-1">
            <Label htmlFor="problem-impact">Hozirgi ta’sir</Label>
            <Input id="problem-impact" value={impact} onChange={(e) => setImpact(e.target.value)} placeholder="Ijro, muddat yoki xavf" />
          </div>

          <div className="space-y-1">
            <Label>Muhimlik</Label>
            <Select value={severity} onValueChange={(value) => setSeverity(value as ProblemSeverity)}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="low">Past</SelectItem>
                <SelectItem value="medium">O‘rta</SelectItem>
                <SelectItem value="high">Yuqori</SelectItem>
                <SelectItem value="critical">Kritik — darhol signal</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1">
            <Label>Maxfiylik</Label>
            <Select value={confidentiality} onValueChange={(value) => setConfidentiality(value as ProblemConfidentiality)}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="normal">Oddiy xizmat ma’lumoti</SelectItem>
                <SelectItem value="restricted">Himoyalangan murojaat</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1 sm:col-span-2">
            <Label htmlFor="problem-files">Asos fayllari</Label>
            <Input
              id="problem-files"
              ref={fileRef}
              type="file"
              multiple
              accept=".pdf,.doc,.docx,.xls,.xlsx,image/*,audio/*"
              onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
            />
            <p className="text-xs text-muted-foreground">
              {files.length ? `${files.length} ta fayl tanlandi` : "PDF, Office fayllari, rasm yoki audio biriktirishingiz mumkin."}
            </p>
          </div>

          <label className="flex cursor-pointer gap-3 rounded-lg border border-border bg-muted/60 p-3 text-sm sm:col-span-2">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-1 h-4 w-4 accent-primary" />
            <span>
              <b>AI tahlilini boshlashga roziman.</b> AI 3–5 ta asosli savol beradi va zarur bo‘lsa aniq mas’ullardan
              individual ma’lumot so‘raydi. Oddiy holat rahbarga hozir yuborilmaydi.
            </span>
          </label>

          {error ? <p role="alert" className="text-sm text-destructive sm:col-span-2">{error}</p> : null}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Bekor qilish
          </Button>
          <Button disabled={!canSave} loading={create.isPending} onClick={() => create.mutate()}>
            <MSIcon name="add" className="mr-1 h-4 w-4" />
            {consent ? "Saqlash va tahlilni boshlash" : "Qoralamani saqlash"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
