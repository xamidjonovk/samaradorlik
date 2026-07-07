/**
 * Virtual Office API adapter.
 *
 * All calls go through the core apiFetch which handles auth-cookie injection
 * and 401 / token-refresh automatically.
 *
 * POST session endpoints are ASYNCHRONOUS — they return the Session in an
 * in-flight status ("transcribing" / "summarizing"). The caller polls
 * `getSession` (or `pollSession`) until status is "done" or "failed".
 */

import { apiFetch } from "@/lib/apiClient";
import type {
  DeptStructure,
  Office,
  Session,
  SessionListItem,
} from "./types";

// ---------------------------------------------------------------------------
// Office structure
// ---------------------------------------------------------------------------

export async function getOffice(): Promise<Office> {
  const res = await apiFetch("/api/v1/virtual-office/me");
  return res.json() as Promise<Office>;
}

export async function getDepartment(deptId: string): Promise<DeptStructure> {
  const res = await apiFetch(`/api/v1/virtual-office/department/${deptId}`);
  return res.json() as Promise<DeptStructure>;
}

// ---------------------------------------------------------------------------
// Sessions — synchronous (upload → STT → LLM → tasks in one call)
// ---------------------------------------------------------------------------

export async function createChatSession(text: string): Promise<Session> {
  const res = await apiFetch("/api/v1/virtual-office/sessions/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  return res.json() as Promise<Session>;
}

export async function createAudioSession(
  blob: Blob,
  filename = "recording.webm"
): Promise<Session> {
  const form = new FormData();
  form.append("file", blob, filename);
  // Do NOT set Content-Type — browser sets it with the correct boundary.
  const res = await apiFetch("/api/v1/virtual-office/sessions/audio", {
    method: "POST",
    body: form,
  });
  return res.json() as Promise<Session>;
}

export async function createDocumentSession(file: File): Promise<Session> {
  const form = new FormData();
  form.append("file", file);
  // Do NOT set Content-Type.
  const res = await apiFetch("/api/v1/virtual-office/sessions/document", {
    method: "POST",
    body: form,
  });
  return res.json() as Promise<Session>;
}

// ---------------------------------------------------------------------------
// Session history
// ---------------------------------------------------------------------------

export async function listSessions(): Promise<SessionListItem[]> {
  const res = await apiFetch("/api/v1/virtual-office/sessions");
  return res.json() as Promise<SessionListItem[]>;
}

export async function getSession(id: string): Promise<Session> {
  const res = await apiFetch(`/api/v1/virtual-office/sessions/${id}`);
  return res.json() as Promise<Session>;
}

/**
 * Poll a session until it reaches a terminal status ("done" | "failed").
 * `onTick` fires on every poll with the latest session so the UI can reflect
 * the live processing stage. Times out after ~150s.
 */
export async function pollSession(
  id: string,
  onTick?: (s: Session) => void,
  { intervalMs = 1200, timeoutMs = 150_000 }: { intervalMs?: number; timeoutMs?: number } = {}
): Promise<Session> {
  const started = Date.now();
  // eslint-disable-next-line no-constant-condition
  while (true) {
    const s = await getSession(id);
    onTick?.(s);
    if (s.status === "done" || s.status === "failed") return s;
    if (Date.now() - started > timeoutMs) {
      return { ...s, status: "failed", error_message: "Kutish vaqti tugadi (timeout)" };
    }
    await new Promise((r) => setTimeout(r, intervalMs));
  }
}

// ---------------------------------------------------------------------------
// Convenience bundle (for components that import `api.*`)
// ---------------------------------------------------------------------------

export const api = {
  getOffice,
  getDepartment,
  createChatSession,
  createAudioSession,
  createDocumentSession,
  listSessions,
  getSession,
  pollSession,
};
