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

// ---------------------------------------------------------------------------
// Session list (projects-asmk)
// ---------------------------------------------------------------------------

export interface AudioSessionListItemDTO {
  id: string;
  user_id: string;
  status: "recording" | "ended" | "processing" | "done" | "error";
  title: string | null;
  started_at: string;
  ended_at: string | null;
  created_at: string;
  has_transcript: boolean;
}

export interface AudioSessionListDTO {
  total: number;
  data: AudioSessionListItemDTO[];
}

export async function listAudioSessions(
  page = 1,
  pageSize = 20
): Promise<AudioSessionListDTO> {
  const res = await fetch(
    `${BASE}/sessions?page=${page}&page_size=${pageSize}`,
    { headers: authHeaders() }
  );
  if (!res.ok) {
    throw new Error(`listAudioSessions: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as AudioSessionListDTO;
}

/** Returns the URL to the merged audio stream for a session. */
export function sessionAudioUrl(sessionId: string): string {
  return `${BASE}/sessions/${sessionId}/audio`;
}

// ---------------------------------------------------------------------------
// Utterances — structured Gemini transcript (projects-cynn / projects-ma43)
// ---------------------------------------------------------------------------

export interface UtteranceDTO {
  idx: number;
  speaker_id: string;
  speaker_name: string | null;
  start_ms: number;
  end_ms: number;
  text: string;
  language: string | null;
}

export interface SessionUtterancesDTO {
  session_id: string;
  model_name: string | null;
  language_hint: string | null;
  utterances: UtteranceDTO[];
}

export async function getSessionUtterances(
  sessionId: string
): Promise<SessionUtterancesDTO> {
  const res = await fetch(`${BASE}/sessions/${sessionId}/utterances`, {
    headers: authHeaders(),
  });
  if (!res.ok) {
    throw new Error(`getSessionUtterances: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as SessionUtterancesDTO;
}

// ---------------------------------------------------------------------------
// Analytics (projects-dcea)
// ---------------------------------------------------------------------------

export interface SessionAnalyticsRow {
  id: string;
  title: string | null;
  started_at: string | null;
  duration_seconds: number | null;
  candidates_extracted: number;
  tasks_approved: number;
  approval_rate: number;
}

export interface MeetingAnalyticsDTO {
  sessions: SessionAnalyticsRow[];
  aggregate: {
    total_sessions: number;
    total_candidates: number;
    total_approved: number;
    avg_approval_rate: number;
  };
}

export async function getMeetingAnalytics(): Promise<MeetingAnalyticsDTO> {
  const res = await fetch(`${BASE}/analytics`, { headers: authHeaders() });
  if (!res.ok) {
    throw new Error(`getMeetingAnalytics: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as MeetingAnalyticsDTO;
}

// ---------------------------------------------------------------------------
// Meeting templates (projects-asi3)
// ---------------------------------------------------------------------------

export interface MeetingTemplateDTO {
  id: string;
  user_id: string;
  name: string;
  meeting_type: string;
  expected_participants: unknown[] | null;
  agenda_structure: string | null;
  typical_task_types: unknown[] | null;
  created_at: string;
}

export interface MeetingTemplateListDTO {
  total: number;
  data: MeetingTemplateDTO[];
}

export async function listMeetingTemplates(): Promise<MeetingTemplateListDTO> {
  const res = await fetch(`${BASE}/templates`, { headers: authHeaders() });
  if (!res.ok) {
    throw new Error(`listMeetingTemplates: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as MeetingTemplateListDTO;
}

export async function createMeetingTemplate(
  body: Omit<MeetingTemplateDTO, "id" | "user_id" | "created_at">
): Promise<MeetingTemplateDTO> {
  const res = await fetch(`${BASE}/templates`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(`createMeetingTemplate: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as MeetingTemplateDTO;
}

export async function deleteMeetingTemplate(templateId: string): Promise<void> {
  const res = await fetch(`${BASE}/templates/${templateId}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (!res.ok && res.status !== 204) {
    throw new Error(`deleteMeetingTemplate: ${res.status} ${await res.text()}`);
  }
}

export async function tagSessionTemplate(
  sessionId: string,
  templateId: string | null
): Promise<AudioSessionDTO> {
  const res = await fetch(`${BASE}/sessions/${sessionId}/template`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ template_id: templateId }),
  });
  if (!res.ok) {
    throw new Error(`tagSessionTemplate: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as AudioSessionDTO;
}
