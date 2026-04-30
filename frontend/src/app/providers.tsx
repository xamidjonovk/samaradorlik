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

    // TASK_FLOW.md §4 + §12: cancellation flips status outside the normal
    // transition map; existing task.status_changed covers most paths but the
    // backend also emits a dedicated cancelled event.
    const unsubCancelled = wsClient.on("task.cancelled", (e: WsEvent) => {
      const { task_id } = e.data as { task_id: string };
      qc.invalidateQueries({ queryKey: ["task", task_id] });
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    });

    // TASK_FLOW.md §2.2 / §10: flag set/clear (delayed/blocked/escalated)
    // and escalation events change UI chips without flipping status.
    const flagEvents = ["task.flag_set", "task.flag_cleared", "task.escalated"];
    const flagUnsubs = flagEvents.map((evt) =>
      wsClient.on(evt, (e: WsEvent) => {
        const { task_id } = e.data as { task_id: string };
        qc.invalidateQueries({ queryKey: ["task", task_id] });
        qc.invalidateQueries({ queryKey: ["tasks"] });
      }),
    );

    // TASK_FLOW.md §8: removal request lifecycle invalidates pending lists.
    const removalEvents = [
      "task.executor_removal_requested",
      "task.executor_removal_decided",
    ];
    const removalUnsubs = removalEvents.map((evt) =>
      wsClient.on(evt, () => {
        qc.invalidateQueries({ queryKey: ["admin", "removal-requests"] });
        qc.invalidateQueries({ queryKey: ["tasks"] });
      }),
    );

    // TASK_FLOW.md §9: approval round events refresh chain panel + drawer.
    const approvalEvents = [
      "task.approval_pending",
      "task.approval_decided",
      "task.approval_completed",
    ];
    const approvalUnsubs = approvalEvents.map((evt) =>
      wsClient.on(evt, (e: WsEvent) => {
        const { task_id } = (e.data ?? {}) as { task_id?: string };
        if (task_id) {
          qc.invalidateQueries({ queryKey: ["task", task_id] });
          qc.invalidateQueries({ queryKey: ["task", task_id, "approvals"] });
        }
        qc.invalidateQueries({ queryKey: ["tasks"] });
      }),
    );

    return () => {
      unsubCreated();
      unsubStatus();
      unsubBlockerCreated();
      unsubBlockerResolved();
      unsubCancelled();
      flagUnsubs.forEach((u) => u());
      removalUnsubs.forEach((u) => u());
      approvalUnsubs.forEach((u) => u());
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
