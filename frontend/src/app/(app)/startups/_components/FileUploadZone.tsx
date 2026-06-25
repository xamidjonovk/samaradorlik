"use client";

import { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { ConfirmDeleteButton } from "./ConfirmDeleteButton";
import { startupsApi } from "@hokimiyat/shared/api";
import type { StartupFile } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";

const ALLOWED_MIME = new Set([
  "application/pdf",
  "application/msword",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.ms-powerpoint",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
]);
const MAX_BYTES = 25 * 1024 * 1024;

function isAllowed(file: File) {
  return ALLOWED_MIME.has(file.type) || file.type.startsWith("image/");
}

function formatBytes(b: number) {
  if (b < 1024) return `${b} B`;
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`;
  return `${(b / (1024 * 1024)).toFixed(1)} MB`;
}

interface FileUploadZoneProps {
  startupId: string;
  existingFiles: StartupFile[];
  canEdit: boolean;
}

export function FileUploadZone({
  startupId,
  existingFiles,
  canEdit,
}: FileUploadZoneProps) {
  const qc = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  const upload = async (file: File) => {
    if (!isAllowed(file)) {
      setError(`'${file.type}' fayl turi qo'llab quvvatlanmaydi. PDF, DOC, PPT, yoki rasm faylini yuklang.`);
      return;
    }
    if (file.size > MAX_BYTES) {
      setError(`Fayl hajmi 25 MB dan oshmasligi kerak.`);
      return;
    }
    setError(null);
    setUploading(true);
    setProgress(0);
    try {
      const fd = new FormData();
      fd.append("file", file);
      await startupsApi.uploadFile(startupId, fd, (pct) => setProgress(pct));
      qc.invalidateQueries({ queryKey: ["startup", startupId] });
    } catch {
      setError("Fayl yuklashda xatolik yuz berdi.");
    } finally {
      setUploading(false);
      setProgress(0);
    }
  };

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) upload(file);
    e.target.value = "";
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files[0];
    if (file) upload(file);
  };

  const handleDeleteFile = async (fileId: string) => {
    try {
      await startupsApi.removeFile(startupId, fileId);
      qc.invalidateQueries({ queryKey: ["startup", startupId] });
    } catch {
      setError("Faylni o'chirishda xatolik yuz berdi.");
    }
  };

  const handleDownload = async (fileId: string, filename: string) => {
    try {
      const res = await startupsApi.downloadFile(startupId, fileId);
      const blob = res.data as Blob;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch {
      setError("Faylni yuklab olishda xatolik yuz berdi.");
    }
  };

  return (
    <div className="space-y-4">
      {/* Existing files */}
      {existingFiles.length > 0 && (
        <ul className="space-y-2">
          {existingFiles.map((f) => (
            <li
              key={f.id}
              className="flex items-center gap-3 p-2 rounded-lg border bg-muted/30"
            >
              <span className="flex-1 text-sm truncate">{f.filename}</span>
              <span className="text-xs text-muted-foreground shrink-0">
                {formatBytes(f.size_bytes)}
              </span>
              <Button
                variant="ghost"
                size="sm"
                className="h-7 px-2"
                onClick={() => handleDownload(f.id, f.filename)}
              >
                ↓
              </Button>
              {canEdit && (
                <ConfirmDeleteButton
                  size="xs"
                  label={`${f.filename}ni o'chirish?`}
                  onConfirm={() => handleDeleteFile(f.id)}
                />
              )}
            </li>
          ))}
        </ul>
      )}

      {/* Upload zone */}
      {canEdit && (
        <>
          <div
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
            onClick={() => !uploading && inputRef.current?.click()}
            className={`border-2 border-dashed rounded-lg p-6 text-center cursor-pointer transition-colors ${
              dragging
                ? "border-primary bg-primary/5"
                : "border-border hover:border-primary/50 hover:bg-muted/30"
            } ${uploading ? "pointer-events-none opacity-60" : ""}`}
          >
            <MSIcon name="upload" className="h-6 w-6 mx-auto mb-2 text-muted-foreground" />
            {uploading ? (
              <div className="space-y-1">
                <p className="text-sm">Yuklanmoqda... {progress}%</p>
                <div className="w-full bg-muted rounded-full h-1.5 mt-2">
                  <div
                    className="bg-primary h-1.5 rounded-full transition-all"
                    style={{ width: `${progress}%` }}
                  />
                </div>
              </div>
            ) : (
              <>
                <p className="text-sm font-medium">Faylni shu yerga sudrab tashlang</p>
                <p className="text-xs text-muted-foreground mt-1">
                  PDF, DOC, DOCX, PPT, PPTX, rasm • Max 25 MB
                </p>
              </>
            )}
          </div>
          <input
            ref={inputRef}
            type="file"
            className="hidden"
            accept=".pdf,.doc,.docx,.ppt,.pptx,image/*"
            onChange={handleInputChange}
          />
        </>
      )}

      {error && (
        <p className="flex items-center gap-1 text-sm text-destructive">
          <MSIcon name="error" className="h-4 w-4" />
          {error}
        </p>
      )}
    </div>
  );
}
