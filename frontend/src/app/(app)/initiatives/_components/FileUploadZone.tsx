"use client";

import { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { Button } from "@/components/ui/button";
import { initiativesApi } from "@hokimiyat/shared/api";
import type { InitiativeFile } from "@hokimiyat/shared/types";
import { ConfirmDeleteButton } from "./ConfirmDeleteButton";

// ─── Per-type size limits (spec). Do NOT reuse the shared 25 MB cap. ─────────
// PDF ≤ 100 MB / image ≤ 20 MB / video ≤ 500 MB
const PDF_MAX = 100 * 1024 * 1024;
const IMAGE_MAX = 20 * 1024 * 1024;
const VIDEO_MAX = 500 * 1024 * 1024;

function getMaxBytes(file: File): number {
  if (file.type === "application/pdf") return PDF_MAX;
  if (file.type.startsWith("image/")) return IMAGE_MAX;
  if (file.type.startsWith("video/")) return VIDEO_MAX;
  // fallback for office docs etc.
  return PDF_MAX;
}

function isAllowed(file: File): boolean {
  return (
    file.type === "application/pdf" ||
    file.type === "application/msword" ||
    file.type ===
      "application/vnd.openxmlformats-officedocument.wordprocessingml.document" ||
    file.type === "application/vnd.ms-powerpoint" ||
    file.type ===
      "application/vnd.openxmlformats-officedocument.presentationml.presentation" ||
    file.type.startsWith("image/") ||
    file.type.startsWith("video/")
  );
}

function formatBytes(b: number): string {
  if (b < 1024) return `${b} B`;
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`;
  return `${(b / (1024 * 1024)).toFixed(1)} MB`;
}

// ─── Props ───────────────────────────────────────────────────────────────────

interface FileUploadZoneProps {
  initiativeId: string;
  existingFiles: InitiativeFile[];
  /** `initiative:manage_files` — backend gate for POST /files. */
  canUpload: boolean;
  /** owner + draft — backend gate for DELETE /files/{id}. */
  canDelete: boolean;
}

// ─── Component ───────────────────────────────────────────────────────────────

export function FileUploadZone({
  initiativeId,
  existingFiles,
  canUpload,
  canDelete,
}: FileUploadZoneProps) {
  const qc = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  const upload = async (file: File) => {
    if (!isAllowed(file)) {
      setError(
        `'${file.type}' fayl turi qo'llab-quvvatlanmaydi. PDF, DOC, PPT, rasm yoki video faylini yuklang.`,
      );
      return;
    }
    const maxBytes = getMaxBytes(file);
    if (file.size > maxBytes) {
      setError(
        `Fayl hajmi ${formatBytes(maxBytes)} dan oshmasligi kerak (ushbu fayl turi uchun).`,
      );
      return;
    }
    setError(null);
    setUploading(true);
    setProgress(0);
    try {
      const fd = new FormData();
      fd.append("file", file);
      await initiativesApi.uploadFile(initiativeId, fd, (pct) =>
        setProgress(pct),
      );
      qc.invalidateQueries({ queryKey: ["initiative", initiativeId] });
    } catch {
      setError("Fayl yuklashda xatolik yuz berdi.");
    } finally {
      setUploading(false);
      setProgress(0);
    }
  };

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) void upload(file);
    e.target.value = "";
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files[0];
    if (file) void upload(file);
  };

  const handleDeleteFile = async (fileId: string) => {
    try {
      await initiativesApi.deleteFile(initiativeId, fileId);
      qc.invalidateQueries({ queryKey: ["initiative", initiativeId] });
    } catch {
      setError("Faylni o'chirishda xatolik yuz berdi.");
    }
  };

  const handleDownload = async (fileId: string, filename: string) => {
    try {
      const res = await initiativesApi.downloadFile(initiativeId, fileId);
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
              <MSIcon name="description" className="h-4 w-4 text-muted-foreground shrink-0" />
              <span className="flex-1 text-sm truncate">{f.filename}</span>
              <span className="text-xs text-muted-foreground shrink-0">
                {formatBytes(f.size_bytes)}
              </span>
              <Button
                variant="ghost"
                size="sm"
                className="h-7 px-2"
                onClick={() => void handleDownload(f.id, f.filename)}
              >
                <MSIcon name="download" className="h-3.5 w-3.5" />
              </Button>
              {canDelete && (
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
      {canUpload && (
        <>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
            onClick={() => !uploading && inputRef.current?.click()}
            className={`border-2 border-dashed rounded-lg p-6 text-center cursor-pointer transition-colors ${
              dragging
                ? "border-primary bg-primary/5"
                : "border-border hover:border-primary/50 hover:bg-muted/30"
            } ${uploading ? "pointer-events-none opacity-60" : ""}`}
          >
            <MSIcon
              name="upload"
              className="h-6 w-6 mx-auto mb-2 text-muted-foreground"
            />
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
                <p className="text-sm font-medium">
                  Faylni shu yerga sudrab tashlang
                </p>
                <p className="text-xs text-muted-foreground mt-1">
                  PDF (maks 100MB) · Rasm (maks 20MB) · Video (maks 500MB) ·
                  DOC, PPT
                </p>
              </>
            )}
          </div>
          <input
            ref={inputRef}
            type="file"
            className="hidden"
            accept=".pdf,.doc,.docx,.ppt,.pptx,image/*,video/*"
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
