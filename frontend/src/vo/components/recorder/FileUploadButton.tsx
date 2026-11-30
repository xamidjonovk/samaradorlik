"use client";

import { useRef } from "react";
import { Upload } from "lucide-react";
import { cn } from "@vo/lib/cn";

interface FileUploadButtonProps {
  onFile: (file: File) => void;
  disabled?: boolean;
}

const ACCEPTED_AUDIO = [
  "audio/webm",
  "audio/ogg",
  "audio/mp4",
  "audio/mpeg",
  "audio/wav",
  "audio/x-m4a",
  ".webm",
  ".ogg",
  ".mp4",
  ".mp3",
  ".wav",
  ".m4a",
].join(",");

export function FileUploadButton({ onFile, disabled = false }: FileUploadButtonProps) {
  const inputRef = useRef<HTMLInputElement>(null);

  function handleChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) {
      onFile(file);
      // Reset so same file can be re-selected
      e.target.value = "";
    }
  }

  return (
    <>
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED_AUDIO}
        onChange={handleChange}
        className="sr-only"
        aria-label="Audio fayl yuklash"
        tabIndex={-1}
        disabled={disabled}
      />
      <button
        onClick={() => inputRef.current?.click()}
        disabled={disabled}
        aria-label="Audio faylni kompyuterdan yuklash"
        className={cn(
          "flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium",
          "border border-dashed border-primary-300 text-primary-700",
          "hover:bg-primary-50 hover:border-primary-400 transition-all duration-150",
          "dark:border-primary-700 dark:text-primary-400 dark:hover:bg-primary-950",
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-800",
          "disabled:opacity-50 disabled:cursor-not-allowed"
        )}
      >
        <Upload className="h-4 w-4" aria-hidden="true" />
        Fayl yuklash
      </button>
    </>
  );
}
