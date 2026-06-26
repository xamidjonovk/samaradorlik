"use client";

import { useCallback, useRef, useState } from "react";
import { FileText, Upload, X } from "lucide-react";

interface DocumentUploadProps {
  onUpload: (file: File) => void;
  disabled?: boolean;
}

const MAX_SIZE_BYTES = 50 * 1024 * 1024; // 50MB

export function DocumentUpload({ onUpload, disabled = false }: DocumentUploadProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [selected, setSelected] = useState<File | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);

  const validate = (file: File): string | null => {
    const isPdf =
      file.type === "application/pdf" ||
      file.name.toLowerCase().endsWith(".pdf");
    if (!isPdf) return "Faqat PDF fayllarni yuklash mumkin";
    if (file.size > MAX_SIZE_BYTES) {
      return `Fayl 50 MB dan oshmasligi kerak (joriy: ${(file.size / 1024 / 1024).toFixed(1)} MB)`;
    }
    return null;
  };

  const accept = useCallback((file: File) => {
    const err = validate(file);
    if (err) {
      setValidationError(err);
      setSelected(null);
      return;
    }
    setValidationError(null);
    setSelected(file);
  }, []);

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (disabled) return;
    const file = e.dataTransfer.files?.[0];
    if (file) accept(file);
  };

  const onChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) accept(file);
    // allow re-uploading the same file later
    if (inputRef.current) inputRef.current.value = "";
  };

  const submit = () => {
    if (selected && !disabled) onUpload(selected);
  };

  const clear = () => {
    setSelected(null);
    setValidationError(null);
  };

  return (
    <div className="w-full space-y-4">
      {!selected ? (
        <label
          onDragOver={(e) => {
            e.preventDefault();
            if (!disabled) setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={onDrop}
          className={[
            "relative flex flex-col items-center justify-center gap-3 px-6 py-12 rounded-2xl border-2 border-dashed cursor-pointer transition-colors",
            isDragging
              ? "border-primary-500 bg-primary-50 dark:bg-primary-950/30"
              : "border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-900/50 hover:border-primary-400 hover:bg-primary-50/50 dark:hover:bg-primary-950/20",
            disabled && "opacity-50 cursor-not-allowed pointer-events-none",
          ].join(" ")}
        >
          <input
            ref={inputRef}
            type="file"
            accept="application/pdf,.pdf"
            className="sr-only"
            onChange={onChange}
            disabled={disabled}
          />
          <div className="rounded-full bg-primary-100 dark:bg-primary-900/40 p-4">
            <Upload className="h-8 w-8 text-primary-600 dark:text-primary-400" aria-hidden="true" />
          </div>
          <div className="text-center space-y-1">
            <p className="text-base font-medium text-foreground">
              PDF faylni shu yerga tashlang yoki tanlang
            </p>
            <p className="text-sm text-muted-foreground">
              Maksimum 50 MB &middot; Faqat matnli PDF (rasmli/skan emas)
            </p>
          </div>
        </label>
      ) : (
        <div className="flex items-center gap-4 p-4 rounded-xl border border-border bg-card">
          <div className="rounded-lg bg-primary-100 dark:bg-primary-900/40 p-3 shrink-0">
            <FileText className="h-6 w-6 text-primary-600 dark:text-primary-400" aria-hidden="true" />
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium truncate">{selected.name}</p>
            <p className="text-xs text-muted-foreground">
              {(selected.size / 1024 / 1024).toFixed(2)} MB
            </p>
          </div>
          <button
            type="button"
            onClick={clear}
            disabled={disabled}
            aria-label="Tanlovni bekor qilish"
            className="p-2 min-h-[44px] min-w-[44px] rounded-lg hover:bg-muted text-muted-foreground hover:text-foreground transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-800 disabled:opacity-50"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      )}

      {validationError && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">
          {validationError}
        </p>
      )}

      {selected && (
        <button
          type="button"
          onClick={submit}
          disabled={disabled}
          className="w-full px-6 py-3 min-h-[44px] bg-primary-600 hover:bg-primary-700 text-white rounded-xl font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-800 focus-visible:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          Hujjatni tahlil qilish
        </button>
      )}
    </div>
  );
}
