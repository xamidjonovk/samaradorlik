import { useQueryClient } from "@tanstack/react-query";
import { PersistQueryClientProvider } from "@tanstack/react-query-persist-client";
import { useEffect } from "react";
import type { WsEvent } from "@hokimiyat/shared/types";
import { persistOptions, queryClient } from "../lib/queryClient";
import { primeTokenCache, getUserIdSync } from "../lib/storage";
import { wsClient } from "../lib/ws";
import {
  attachPushListeners,
  ensurePushRegistered,
  loadAndApplyPolicies,
} from "../lib/push";
import { useAuthStore } from "../store/authStore";

function WsBridge({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();

  useEffect(() => {
    let cancelled = false;

    (async () => {
      await primeTokenCache();
      if (cancelled) return;

      const userId = getUserIdSync();
      if (!userId) return;

      wsClient.connect(userId);
    })();

    const unsubCreated = wsClient.on("task.created", () => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    });

    const unsubUpdated = wsClient.on("task.updated", (e: WsEvent) => {
      const { task_id } = (e.data as { task_id?: string }) ?? {};
      qc.invalidateQueries({ queryKey: ["tasks"] });
      if (task_id) qc.invalidateQueries({ queryKey: ["task", task_id] });
    });

    const unsubStatus = wsClient.on("task.status_changed", (e: WsEvent) => {
      const { task_id } = (e.data as { task_id?: string }) ?? {};
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      if (task_id) qc.invalidateQueries({ queryKey: ["task", task_id] });
    });

    const unsubNotif = wsClient.on("notification.created", () => {
      qc.invalidateQueries({ queryKey: ["notifications"] });
    });

    const unsubBlockerCreated = wsClient.on("blocker.created", (e: WsEvent) => {
      const { task_id } = (e.data as { task_id?: string }) ?? {};
      if (task_id) qc.invalidateQueries({ queryKey: ["task", task_id] });
      qc.invalidateQueries({ queryKey: ["tasks"] });
    });

    const unsubBlockerResolved = wsClient.on(
      "blocker.resolved",
      (e: WsEvent) => {
        const { task_id } = (e.data as { task_id?: string }) ?? {};
        if (task_id) qc.invalidateQueries({ queryKey: ["task", task_id] });
        qc.invalidateQueries({ queryKey: ["tasks"] });
      },
    );

    return () => {
      cancelled = true;
      unsubCreated();
      unsubUpdated();
      unsubStatus();
      unsubNotif();
      unsubBlockerCreated();
      unsubBlockerResolved();
      wsClient.disconnect();
    };
  }, [qc]);

  return <>{children}</>;
}

function PushBridge({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);

  useEffect(() => {
    const detach = attachPushListeners(qc);
    return () => detach();
  }, [qc]);

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    (async () => {
      await loadAndApplyPolicies(qc);
      if (cancelled) return;
      await ensurePushRegistered();
    })();
    return () => {
      cancelled = true;
    };
  }, [qc, user]);

  return <>{children}</>;
}

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <PersistQueryClientProvider
      client={queryClient}
      persistOptions={persistOptions}
    >
      <WsBridge>
        <PushBridge>{children}</PushBridge>
      </WsBridge>
    </PersistQueryClientProvider>
  );
}
