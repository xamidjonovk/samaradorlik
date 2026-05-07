/**
 * audioApi — thin REST client for the audio domain.
 *
 * Uses raw fetch (not the shared axios client) because the SW also needs
 * to talk to these endpoints with the same URL shape, and keeping both
 * paths in one place avoids drift.
 */

import Cookies from "js-cookie";

const BASE = "/api/v1/audio";

export interface AudioSessionDTO {
  id: string;
  user_id: string;
  status: "recording" | "processing" | "done" | "error";
  title: string | null;
  started_at: string;
  ended_at: string | null;
  created_at: string;
}

export interface AudioSessionEndDTO {
  id: string;
  status: AudioSessionDTO["status"];
  ended_at: string | null;
}

function authHeaders(): HeadersInit {
  const token = Cookies.get("access_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export async function createAudioSession(
  title?: string
): Promise<AudioSessionDTO> {
  const res = await fetch(`${BASE}/sessions`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ title: title ?? null }),
  });
  if (!res.ok) {
    throw new Error(`createAudioSession: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as AudioSessionDTO;
}

export async function endAudioSession(
  sessionId: string
): Promise<AudioSessionEndDTO> {
  const res = await fetch(`${BASE}/sessions/${sessionId}/end`, {
    method: "PATCH",
    headers: authHeaders(),
  });
  if (!res.ok) {
    throw new Error(`endAudioSession: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as AudioSessionEndDTO;
}
