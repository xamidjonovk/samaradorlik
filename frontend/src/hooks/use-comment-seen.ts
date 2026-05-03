"use client";
import { useCallback, useEffect, useState } from "react";

// projects-raq5: persist per-task last-seen comment timestamp in localStorage so
// the task list can flag a "new comment" indicator. The backend has no
// TaskCommentRead table, so unread is purely client-local — clears on logout
// or when the user opens a different browser/device.
const STORAGE_KEY = "hokimiyat:taskCommentSeen:v1";

type SeenMap = Record<string, string>;

function read(): SeenMap {
  if (typeof window === "undefined") return {};
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return typeof parsed === "object" && parsed ? (parsed as SeenMap) : {};
  } catch {
    return {};
  }
}

function write(map: SeenMap) {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(map));
  } catch {
    // quota / private mode — silently no-op
  }
}

export function useCommentSeen() {
  const [seen, setSeen] = useState<SeenMap>({});

  useEffect(() => {
    setSeen(read());
    const onStorage = (e: StorageEvent) => {
      if (e.key === STORAGE_KEY) setSeen(read());
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const markSeen = useCallback((taskId: string, ts?: string | null) => {
    if (!taskId) return;
    const next = { ...read(), [taskId]: ts ?? new Date().toISOString() };
    write(next);
    setSeen(next);
  }, []);

  const hasUnread = useCallback(
    (taskId: string, lastCommentAt?: string | null) => {
      if (!lastCommentAt) return false;
      const seenAt = seen[taskId];
      if (!seenAt) return true;
      return new Date(lastCommentAt).getTime() > new Date(seenAt).getTime();
    },
    [seen],
  );

  return { hasUnread, markSeen };
}
