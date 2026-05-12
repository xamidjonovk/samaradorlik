"use client";

import { useEffect, useRef, useState } from "react";
import { MSIcon } from "@/components/ui/ms-icon";
import { Button } from "@/components/ui/button";

interface ConfirmDeleteButtonProps {
  onConfirm: () => void | Promise<void>;
  label?: string;
  size?: "sm" | "xs";
  disabled?: boolean;
}

export function ConfirmDeleteButton({
  onConfirm,
  label = "O'chirilsinmi?",
  size = "sm",
  disabled,
}: ConfirmDeleteButtonProps) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [open]);

  const handleConfirm = (e: React.MouseEvent) => {
    e.stopPropagation();
    setOpen(false);
    void onConfirm();
  };

  const handleCancel = (e: React.MouseEvent) => {
    e.stopPropagation();
    setOpen(false);
  };

  const iconSize = size === "xs" ? "h-3 w-3" : "h-3.5 w-3.5";
  const btnSize = size === "xs" ? "h-7 w-7 p-0" : "h-8 w-8 p-0";

  if (!open) {
    return (
      <Button
        variant="ghost"
        size="sm"
        className={`${btnSize} text-destructive hover:text-destructive hover:bg-destructive/10`}
        disabled={disabled}
        onClick={(e) => {
          e.stopPropagation();
          setOpen(true);
        }}
        aria-label="O'chirish"
      >
        <MSIcon name="delete" className={iconSize} />
      </Button>
    );
  }

  return (
    <div
      ref={ref}
      className="flex items-center gap-1.5 rounded-md border bg-popover px-2 py-1 shadow-md"
      onClick={(e) => e.stopPropagation()}
    >
      <span className="text-xs text-muted-foreground mr-1">{label}</span>
      <Button
        variant="destructive"
        size="sm"
        className="h-6 px-2 text-xs"
        onClick={handleConfirm}
      >
        O&apos;chirish
      </Button>
      <Button
        variant="ghost"
        size="sm"
        className="h-6 px-2 text-xs"
        onClick={handleCancel}
      >
        Bekor
      </Button>
    </div>
  );
}
