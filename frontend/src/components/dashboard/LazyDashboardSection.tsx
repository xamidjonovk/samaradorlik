"use client";

import { useEffect, useRef, useState } from "react";
import { Skeleton } from "@/components/ui/skeleton";

/** Pastdagi og'ir dashboard widgetini viewport yaqinlashmaguncha mount qilmaydi. */
export function LazyDashboardSection({
  children,
  height = 280,
}: {
  children: React.ReactNode;
  height?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (visible || !ref.current) return;
    if (!("IntersectionObserver" in window)) {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        setVisible(true);
        observer.disconnect();
      },
      { rootMargin: "400px 0px" },
    );
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, [visible]);

  return (
    <div ref={ref} style={!visible ? { minHeight: height } : undefined}>
      {visible ? children : <Skeleton className="h-full min-h-[220px] rounded-[20px]" />}
    </div>
  );
}
