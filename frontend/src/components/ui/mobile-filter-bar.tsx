"use client";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { MSIcon } from "@/components/ui/ms-icon";
import { cn } from "@/lib/utils";

export function MobileFilterBar({
  activeCount = 0,
  children,
  className,
}: {
  activeCount?: number;
  children: ReactNode;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className="space-y-2">
      <Button
        type="button"
        variant="outline"
        size="sm"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="md:hidden h-10 w-full justify-between"
      >
        <span className="flex items-center gap-2">
          <MSIcon name="filter_list" className="h-4 w-4" />
          Filtr
          {activeCount > 0 && (
            <Badge
              variant="secondary"
              className="h-5 px-1.5 text-[10px] font-semibold"
            >
              {activeCount}
            </Badge>
          )}
        </span>
        <MSIcon
          name={open ? "expand_less" : "expand_more"}
          className="h-4 w-4"
        />
      </Button>
      <div className={open ? "" : "hidden md:block"}>
        <div className={cn(className ?? "flex items-center gap-2 flex-wrap")}>
          {children}
        </div>
      </div>
    </div>
  );
}
