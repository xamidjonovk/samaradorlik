/**
 * audioApi — thin REST client for the audio domain.
 *
 * Uses apiFetch (single-flight refresh interceptor) rather than raw fetch.
 * The SW still has its own upload path in audioUploadSW.ts; this file covers
 * the REST management surface only.
 */

import { apiFetch } from "./apiClient";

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

export async function createAudioSession(
  title?: string
): Promise<AudioSessionDTO> {
  const res = await apiFetch(`${BASE}/sessions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: title ?? null }),
  });
  if (!res.ok) {
    throw new Error(`createAudioSession: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as AudioSessionDTO;
}

export async function uploadMeetingDocument(file: File): Promise<AudioSessionDTO> {
  const form = new FormData();
  form.append("file", file);
  const res = await apiFetch(`${BASE}/sessions/document`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    let detail = await res.text();
    try {
      detail = JSON.parse(detail)?.detail ?? detail;
    } catch {
      // Keep the raw server response.
    }
    throw new Error(detail || `uploadMeetingDocument: ${res.status}`);
  }
  return (await res.json()) as AudioSessionDTO;
}

export async function endAudioSession(
  sessionId: string
): Promise<AudioSessionEndDTO> {
  const res = await apiFetch(`${BASE}/sessions/${sessionId}/end`, {
    method: "PATCH",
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
  const res = await apiFetch(
    `${BASE}/sessions?page=${page}&page_size=${pageSize}`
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

/**
 * Download merged session audio as a file. Permission: owner OR reviewer
 * /rahbar/super_admin (enforced server-side). Filename comes from the
 * server's Content-Disposition header when present.
 */
export async function downloadSessionAudio(sessionId: string): Promise<void> {
  const res = await apiFetch(`${BASE}/sessions/${sessionId}/audio/download`);
  if (!res.ok) {
    throw new Error(`downloadSessionAudio: ${res.status} ${await res.text()}`);
  }
  let filename = `session-${sessionId}.mp3`;
  const cd = res.headers.get("Content-Disposition");
  if (cd) {
    const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd);
    if (m && m[1]) filename = decodeURIComponent(m[1]);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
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

/** Error carrying the HTTP status so the UI can pick a friendly message. */
export class TranscriptError extends Error {
  status: number;
  detail: string;
  constructor(status: number, detail: string) {
    super(`getSessionUtterances: ${status} ${detail}`);
    this.name = "TranscriptError";
    this.status = status;
    this.detail = detail;
  }
}

export async function getSessionUtterances(
  sessionId: string
): Promise<SessionUtterancesDTO> {
  const res = await apiFetch(`${BASE}/sessions/${sessionId}/utterances`);
  if (!res.ok) {
    let detail = "";
    try {
      const body = await res.json();
      detail = body?.detail ?? JSON.stringify(body);
    } catch {
      detail = await res.text().catch(() => "");
    }
    throw new TranscriptError(res.status, detail);
  }
  return (await res.json()) as SessionUtterancesDTO;
}

/**
 * Retry finalization for a session stuck in ERROR (e.g. gemini_empty_response,
 * no chunks in MinIO). Resets status to PROCESSING server-side and re-publishes
 * the finalize signal — see backend/app/domains/audio/api.py::retry_finalize.
 * Only valid when the session is currently ERROR (409 otherwise).
 */
export async function retryFinalize(sessionId: string): Promise<AudioSessionDTO> {
  const res = await apiFetch(`${BASE}/sessions/${sessionId}/retry-finalize`, {
    method: "POST",
  });
  if (!res.ok) {
    let detail = "";
    try {
      const body = await res.json();
      detail = body?.detail ?? JSON.stringify(body);
    } catch {
      detail = await res.text().catch(() => "");
    }
    throw new TranscriptError(res.status, detail);
  }
  return (await res.json()) as AudioSessionDTO;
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
  const res = await apiFetch(`${BASE}/analytics`);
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
  const res = await apiFetch(`${BASE}/templates`);
  if (!res.ok) {
    throw new Error(`listMeetingTemplates: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as MeetingTemplateListDTO;
}

export async function createMeetingTemplate(
  body: Omit<MeetingTemplateDTO, "id" | "user_id" | "created_at">
): Promise<MeetingTemplateDTO> {
  const res = await apiFetch(`${BASE}/templates`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(`createMeetingTemplate: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as MeetingTemplateDTO;
}

export async function deleteMeetingTemplate(templateId: string): Promise<void> {
  const res = await apiFetch(`${BASE}/templates/${templateId}`, {
    method: "DELETE",
  });
  if (!res.ok && res.status !== 204) {
    throw new Error(`deleteMeetingTemplate: ${res.status} ${await res.text()}`);
  }
}

export async function tagSessionTemplate(
  sessionId: string,
  templateId: string | null
): Promise<AudioSessionDTO> {
  const res = await apiFetch(`${BASE}/sessions/${sessionId}/template`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ template_id: templateId }),
  });
  if (!res.ok) {
    throw new Error(`tagSessionTemplate: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as AudioSessionDTO;
}

// ---------------------------------------------------------------------------
// Admin org-wide active recording monitor (projects-qw31)
// ---------------------------------------------------------------------------

export interface ActiveSessionUserInfo {
  id: string;
  full_name: string;
  username: string;
  department_id: string | null;
  department_name: string | null;
}

export interface ActiveSessionRow {
  session_id: string;
  title: string | null;
  started_at: string;
  duration_seconds: number;
  last_heartbeat_at: string | null;
  user: ActiveSessionUserInfo;
  candidate_count: number;
  latest_utterance: string | null;
}

export interface ActiveSessionListDTO {
  total: number;
  data: ActiveSessionRow[];
}

export async function getAdminActiveSessions(): Promise<ActiveSessionListDTO> {
  const res = await apiFetch(`${BASE}/sessions/admin/active`);
  if (!res.ok) {
    throw new Error(`getAdminActiveSessions: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as ActiveSessionListDTO;
}
