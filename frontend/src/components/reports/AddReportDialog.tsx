"use client";
import { useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { dataReportsApi } from "@hokimiyat/shared/api";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { MSIcon } from "@/components/ui/ms-icon";

function errorDetail(e: unknown): string {
  return (
    (e as { response?: { data?: { detail?: string } } })?.response?.data
      ?.detail ?? "Xatolik yuz berdi"
  );
}

const PROMPT_PLACEHOLDER =
  "Masalan: oylar bo'yicha reja va faktni taqqosla, bajarilish foizini ko'rsat";

export function AddReportDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
}) {
  const qc = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [prompt, setPrompt] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const reset = () => {
    setTitle("");
    setPrompt("");
    setFile(null);
    setErr(null);
    if (fileRef.current) fileRef.current.value = "";
  };

  const create = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("file", file!);
      fd.append("title", title.trim());
      if (prompt.trim()) fd.append("prompt", prompt.trim());
      return dataReportsApi.create(fd);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["data-reports"] });
      reset();
      onOpenChange(false);
    },
    onError: (e: unknown) => setErr(errorDetail(e)),
  });

  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        onOpenChange(v);
        if (!v) reset();
      }}
    >
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Hisobot qo&apos;shish</DialogTitle>
          <DialogDescription>
            Excel jadval yuklang — AI uni tahlil qilib, muhim ko&apos;rsatkichlarni
            grafiklarga chiqaradi.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div className="space-y-1">
            <Label>Sarlavha</Label>
            <Input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="masalan: Yanvar oyi ko'rsatkichlari"
            />
          </div>

          <div className="space-y-1">
            <Label>Excel fayl (.xlsx)</Label>
            <Input
              ref={fileRef}
              type="file"
              accept=".xlsx,.xls"
              onChange={(e) => {
                setFile(e.target.files?.[0] ?? null);
                setErr(null);
              }}
            />
            {file && (
              <p className="text-[11px] text-muted-foreground flex items-center gap-1">
                <MSIcon name="description" className="h-3 w-3" />
                {file.name} · {(file.size / 1024).toFixed(0)} KB
              </p>
            )}
          </div>

          <div className="space-y-1">
            <Label>Ko&apos;rsatma (ixtiyoriy)</Label>
            <Textarea
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder={PROMPT_PLACEHOLDER}
              rows={3}
            />
            <p className="text-[11px] text-muted-foreground">
              Bo&apos;sh qoldirsangiz, AI jadvaldan eng muhim ko&apos;rsatkichlarni
              o&apos;zi tanlaydi.
            </p>
          </div>

          {err && <p className="text-xs text-red-600">{err}</p>}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Bekor qilish
          </Button>
          <Button
            loading={create.isPending}
            disabled={!title.trim() || !file}
            onClick={() => create.mutate()}
          >
            {create.isPending ? "Tahlil qilinmoqda…" : "Yuklash va tahlil qilish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
