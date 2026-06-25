/**
 * Typed REST client for the AI candidate review surface.
 * Projects: projects-v3fx
 */

export interface SessionUtterance {
  idx: number;
  speaker_id: string;
  speaker_name: string | null;
  start_ms: number;
  end_ms: number;
  text: string;
  language: string | null;
}

export interface SessionUtterancesResponse {
  session_id: string;
  model_name: string | null;
  language_hint: string | null;
  utterances: SessionUtterance[];
}

export type CandidateStatus = "pending_review" | "approved" | "rejected";

export interface AiCandidate {
  id: string;
  session_id: string | null;
  transcript_id: string | null;
  created_by: string;
  title: string;
  description: string | null;
  assignee_role: string | null;
  deadline_raw: string | null;
  priority: string;
  status: CandidateStatus;
  reviewed_by: string | null;
  reviewed_at: string | null;
  rejection_reason: string | null;
  task_id: string | null;
  segment_start_ms: number | null;
  segment_end_ms: number | null;
  assignee_name_hint: string | null;
  suggested_assignee_id: string | null;
  created_at: string;
}

export interface CandidateListResponse {
  total: number;
  data: AiCandidate[];
}

export interface ReviewSession {
  id: string;
  user_id: string;
  status: string;
  title: string | null;
  started_at: string;
  ended_at: string | null;
  created_at: string;
  has_transcript: boolean;
}

export interface ReviewSessionListResponse {
  total: number;
  data: ReviewSession[];
}

import { apiFetch } from "./apiClient";

const BASE = "/api/v1/audio";

async function apiGet<T>(path: string): Promise<T> {
  const res = await apiFetch(path);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json() as Promise<T>;
}

async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  const res = await apiFetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

/** List sessions that have pending_review candidates. */
export async function listReviewSessions(): Promise<ReviewSessionListResponse> {
  // We reuse the sessions list endpoint and filter client-side by candidate count.
  // The API already provides has_transcript; we still need to fetch candidates per session.
  // Simpler: get all ENDED/DONE sessions and let the page filter on candidate count.
  return apiGet<ReviewSessionListResponse>(`${BASE}/sessions?page_size=100`);
}

/** List candidates for a session (pending_review by default). */
export async function listCandidates(
  sessionId: string,
  status: CandidateStatus = "pending_review"
): Promise<CandidateListResponse> {
  return apiGet<CandidateListResponse>(
    `${BASE}/candidates?session_id=${sessionId}&status=${status}`
  );
}

/** Fetch diarized utterances for a session. */
export async function getUtterances(sessionId: string): Promise<SessionUtterancesResponse> {
  return apiGet<SessionUtterancesResponse>(`${BASE}/sessions/${sessionId}/utterances`);
}

/** Approve a candidate with optional overrides. */
export async function approveCandidate(
  candidateId: string,
  body: {
    title?: string;
    description?: string;
    assignee_user_id?: string;
    deadline_raw?: string;
    priority?: string;
  }
): Promise<AiCandidate> {
  return apiPost<AiCandidate>(`${BASE}/candidates/${candidateId}/approve`, body);
}

/** Reject a candidate with a reason. */
export async function rejectCandidate(
  candidateId: string,
  reason: string
): Promise<AiCandidate> {
  return apiPost<AiCandidate>(`${BASE}/candidates/${candidateId}/reject`, { reason });
}

/** Retry finalization for an ERROR session (projects-mtar). */
export async function retryFinalize(sessionId: string): Promise<ReviewSession> {
  return apiPost<ReviewSession>(`${BASE}/sessions/${sessionId}/retry-finalize`);
}

export interface SpeakerMappingItem {
  speaker_id: string;
  user_id?: string | null;
  custom_name?: string | null;
}

export interface SpeakerMappingOut {
  session_id: string;
  updated_utterances: number;
}

/** Save speaker_id → user/name mappings for a session. */
export async function mapSpeakers(
  sessionId: string,
  mappings: SpeakerMappingItem[]
): Promise<SpeakerMappingOut> {
  const res = await apiFetch(`${BASE}/sessions/${sessionId}/speakers`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mappings }),
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status}: ${text}`);
  }
  return res.json() as Promise<SpeakerMappingOut>;
}
