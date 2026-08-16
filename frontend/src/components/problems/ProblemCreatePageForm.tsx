"use client";

import { FormEvent, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { problemsApi } from "@hokimiyat/shared/api";
import type { ProblemConfidentiality, ProblemSeverity } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { MSIcon } from "@/components/ui/ms-icon";

function message(error: unknown) {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  return "Muammoli vaziyatni saqlab bo‘lmadi. Qayta urinib ko‘ring.";
}

export function ProblemCreatePageForm({ taskId, responseId }: { taskId?: string; responseId?: string }) {
  const router = useRouter();
  const qc = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [impact, setImpact] = useState("");
  const [location, setLocation] = useState("");
  const [severity, setSeverity] = useState<ProblemSeverity>("medium");
  const [confidentiality, setConfidentiality] = useState<ProblemConfidentiality>("normal");
  const [files, setFiles] = useState<File[]>([]);
  const [consent, setConsent] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const create = useMutation({
    mutationFn: async () => {
      const initialDescription = [description.trim(), location.trim() ? `Joy/obyekt: ${location.trim()}` : ""]
        .filter(Boolean)
        .join("\n\n");

      const result = await problemsApi.create({
        title: title.trim(),
        initial_description: initialDescription,
        impact_description: impact.trim() || undefined,
        source_type: taskId ? "task_response" : "standalone",
        linked_task_id: taskId,
        linked_response_id: responseId,
        severity,
        confidentiality,
      });

      const problem = result.data as { id: string; version: number };

      for (const file of files) {
        const current = await problemsApi.get(problem.id);
        await problemsApi.uploadFile(problem.id, file, current.data.version);
      }

      if (consent) {
        const current = await problemsApi.get(problem.id);
        await problemsApi.startAnalysis(problem.id, {
          consent: true,
          expected_version: current.data.version,
        });
      }

      return problem;
    },
    onSuccess: (problem) => {
      qc.invalidateQueries({ queryKey: ["problems"] });
      router.replace(`/problems/${problem.id}`);
    },
    onError: (reason) => setError(message(reason)),
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!create.isPending) create.mutate();
  }

  const canSubmit = title.trim().length >= 3 && description.trim().length >= 10 && !create.isPending;

  return (
    <form onSubmit={submit} className="space-y-5 rounded-2xl border border-border bg-card p-4 sm:p-6">
      <div className="rounded-xl border border-border bg-muted/70 p-4">
        <h2 className="text-sm font-semibold text-foreground">AI 5-Why tahlilini ishga tushirish</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Bu yerga yozilgan ma’lumotlar asosida AI ketma-ket savollar beradi. Yaxshi to‘ldirish — aniqroq root-cause beradi.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1 sm:col-span-2">
          <Label htmlFor="problem-title">Qisqa sarlavha</Label>
          <Input id="problem-title" required minLength={3} maxLength={300} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Nima sodir bo‘ldi?" />
        </div>

        <div className="space-y-1 sm:col-span-2">
          <Label htmlFor="problem-description">Vaziyat tafsiloti</Label>
          <Textarea
            id="problem-description"
            required
            minLength={10}
            maxLength={20000}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Kuzatilgan faktlar, vaqt va ketma-ketlikni yozing…"
            rows={6}
          />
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

        <label className="flex cursor-pointer gap-3 rounded-lg border border-border bg-muted/70 p-3 text-sm sm:col-span-2">
          <input
            type="checkbox"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
            className="mt-1 h-4 w-4 accent-primary"
          />
          <span>
            <b>AI tahlilini hozir boshlayman.</b> AI 3–5 ta asosli savol beradi.
            Xulosa tayyor bo‘lmaguncha rahbarga yuborilmaydi.
          </span>
        </label>
      </div>

      {error ? (
        <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
          {error}
        </p>
      ) : null}

      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <Button
          type="button"
          variant="outline"
          onClick={() => router.back()}
        >
          Bekor qilish
        </Button>
        <Button type="submit" loading={create.isPending} disabled={!canSubmit}>
          <MSIcon name="add" className="mr-1 h-4 w-4" />
          {consent ? "Saqlash va 5 Whys tahlilini boshlash" : "Qoralamani saqlash"}
        </Button>
      </div>
    </form>
  );
}
