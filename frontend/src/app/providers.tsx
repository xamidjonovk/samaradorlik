"use client";
import { QueryClient, QueryClientProvider, useQueryClient } from "@tanstack/react-query";
import { useState, useEffect } from "react";
import Cookies from "js-cookie";
import { wsClient } from "@/lib/ws";
import { useTaskStore } from "@/store/taskStore";
import type { WsEvent } from "@hokimiyat/shared/types";

function WsProvider({ children }: { children: React.ReactNode }) {
  const updateTaskStatus = useTaskStore((s) => s.updateTaskStatus);
  const qc = useQueryClient();

  useEffect(() => {
    const userId = Cookies.get("user_id");
    if (!userId) return;

    wsClient.connect(userId);

    const unsubCreated = wsClient.on("task.created", () => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    });

    const unsubStatus = wsClient.on("task.status_changed", (e: WsEvent) => {
      const { task_id, new_status } = e.data as { task_id: string; new_status: string };
      updateTaskStatus(task_id, new_status as import("@hokimiyat/shared/types").TaskStatus);
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["task", task_id] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    });

    const unsubBlockerCreated = wsClient.on("blocker.created", (e: WsEvent) => {
      const { task_id } = e.data as { task_id: string };
      qc.invalidateQueries({ queryKey: ["task", task_id] });
      qc.invalidateQueries({ queryKey: ["tasks"] });
    });

    const unsubBlockerResolved = wsClient.on("blocker.resolved", (e: WsEvent) => {
      const { task_id } = e.data as { task_id: string };
      qc.invalidateQueries({ queryKey: ["task", task_id] });
      qc.invalidateQueries({ queryKey: ["tasks"] });
    });

    return () => {
      unsubCreated();
      unsubStatus();
      unsubBlockerCreated();
      unsubBlockerResolved();
      wsClient.disconnect();
    };
  }, [updateTaskStatus, qc]);

  return <>{children}</>;
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { staleTime: 30_000, retry: 1 },
        },
      })
  );

  return (
    <QueryClientProvider client={queryClient}>
      <WsProvider>{children}</WsProvider>
    </QueryClientProvider>
  );
}
