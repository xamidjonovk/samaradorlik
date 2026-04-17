"use client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, useEffect } from "react";
import Cookies from "js-cookie";
import { wsClient } from "@/lib/ws";
import { useTaskStore } from "@/store/taskStore";
import type { WsEvent } from "@/types";

function WsProvider({ children }: { children: React.ReactNode }) {
  const updateTaskStatus = useTaskStore((s) => s.updateTaskStatus);

  useEffect(() => {
    const userId = Cookies.get("user_id");
    if (!userId) return;

    wsClient.connect(userId);

    const unsubStatus = wsClient.on("task.status_changed", (e: WsEvent) => {
      const { task_id, new_status } = e.data as { task_id: string; new_status: string };
      updateTaskStatus(task_id, new_status as import("@/types").TaskStatus);
    });

    return () => {
      unsubStatus();
      wsClient.disconnect();
    };
  }, [updateTaskStatus]);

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
