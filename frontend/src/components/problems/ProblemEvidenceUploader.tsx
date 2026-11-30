"use client";

import { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { problemsApi } from "@hokimiyat/shared/api";
import { Button } from "@/components/ui/button";
import { MSIcon } from "@/components/ui/ms-icon";

export function ProblemEvidenceUploader({ problemId }: { problemId: string }) {
  const qc = useQueryClient();
  const ref = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  const upload = async (files: FileList | null) => {
    if (!files?.length) return;
    setUploading(true);
    setError(null);
    try {
      for (const file of Array.from(files)) {
        const problem = await problemsApi.get(problemId);
        await problemsApi.uploadFile(problemId, file, problem.data.version);
      }
      qc.invalidateQueries({ queryKey: ["problem", problemId] });
    } catch {
      setError("Fayllarni yuklab bo‘lmadi.");
    } finally {
      setUploading(false);
      if (ref.current) ref.current.value = "";
    }
  };

  return (
    <div className="rounded-xl border border-border bg-muted/70 p-3">
      <input
        ref={ref}
        className="sr-only"
        type="file"
        multiple
        accept=".pdf,.doc,.docx,.xls,.xlsx,image/*,audio/*"
        onChange={(e) => upload(e.target.files)}
      />
      <Button size="sm" variant="outline" loading={uploading} onClick={() => ref.current?.click()}>
        <MSIcon name="attach_file" className="mr-1 h-4 w-4" />
        Dalil qo‘shish
      </Button>
      {error ? <p role="alert" className="mt-1 text-xs text-destructive">{error}</p> : null}
    </div>
  );
}
