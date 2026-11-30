"use client";

import { Tooltip } from "@vo/components/ui/Tooltip";
import { cn } from "@vo/lib/cn";
import { Info } from "lucide-react";

interface ModeToggleProps {
  mode: "batch" | "streaming";
  onChange: (mode: "batch" | "streaming") => void;
  disabled?: boolean;
}

export function ModeToggle({ mode, onChange, disabled = false }: ModeToggleProps) {
  return (
    <div className="flex items-center gap-3">
      <span className="text-sm text-muted-foreground font-medium">Rejim:</span>

      <div
        role="group"
        aria-label="Ishlov berish rejimini tanlang"
        className="flex rounded-xl border border-border overflow-hidden bg-muted/50"
      >
        <button
          onClick={() => onChange("batch")}
          disabled={disabled}
          aria-pressed={mode === "batch"}
          aria-label="Batch rejimi"
          className={cn(
            "px-4 py-2 text-sm font-medium transition-all duration-150",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary-800",
            "disabled:opacity-50 disabled:cursor-not-allowed",
            mode === "batch"
              ? "bg-primary-800 text-white shadow-sm"
              : "text-muted-foreground hover:text-foreground hover:bg-muted"
          )}
        >
          Batch
        </button>
        <button
          onClick={() => onChange("streaming")}
          disabled={disabled}
          aria-pressed={mode === "streaming"}
          aria-label="Streaming rejimi"
          className={cn(
            "px-4 py-2 text-sm font-medium transition-all duration-150",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary-800",
            "disabled:opacity-50 disabled:cursor-not-allowed",
            mode === "streaming"
              ? "bg-emerald-600 text-white shadow-sm"
              : "text-muted-foreground hover:text-foreground hover:bg-muted"
          )}
        >
          Streaming
        </button>
      </div>

      <Tooltip
        content={
          <div className="text-xs space-y-1 max-w-60">
            <p className="font-semibold">Rejim farqi:</p>
            <p>
              <span className="text-blue-300">Batch</span> — audio to'liq yuklanadi, keyin
              ishlov beriladi. Arzonroq.
            </p>
            <p>
              <span className="text-emerald-300">Streaming</span> — real vaqtda matn
              olinadi. Tezroq, lekin narxi yuqoriroq.
            </p>
          </div>
        }
        side="right"
      >
        <button
          aria-label="Rejimlar haqida ma'lumot"
          className="p-1 rounded-md text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-800"
        >
          <Info className="h-4 w-4" aria-hidden="true" />
        </button>
      </Tooltip>
    </div>
  );
}
