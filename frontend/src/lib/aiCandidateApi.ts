/**
 * aiCandidateApi — REST client for the AI task candidate review endpoints.
 *
 * Endpoints:
 *   GET  /api/v1/audio/candidates?session_id=&status=
 *   POST /api/v1/audio/candidates/:id/approve
 *   POST /api/v1/audio/candidates/:id/reject
 */

import { apiFetch } from "./apiClient";

const BASE = "/api/v1/audio/candidates";

export type CandidateStatus = "pending_review" | "approved" | "rejected";

export interface AiTaskCandidateDTO {
  id: string;
  session_id: string | null;
  transcript_id: string | null;
  created_by: string;
  title: string;
  description: string | null;
  assignee_role: string | null;
  assignee_name_hint?: string | null;
  suggested_assignee_id?: string | null;
  deadline_raw: string | null;
  priority: "low" | "medium" | "high";
  status: CandidateStatus;
  reviewed_by: string | null;
  reviewed_at: string | null;
  rejection_reason: string | null;
  task_id: string | null;
  created_at: string;
}

export interface AiTaskCandidateListDTO {
  total: number;
  data: AiTaskCandidateDTO[];
}

export interface ApprovePayload {
  title?: string;
  description?: string;
  assignee_role?: string;
  assignee_user_id?: string;
  deadline_raw?: string;
  priority?: "low" | "medium" | "high";
}

export interface RejectPayload {
  reason: string;
}

export async function listCandidates(
  sessionId?: string,
  status: CandidateStatus = "pending_review"
): Promise<AiTaskCandidateListDTO> {
  const params = new URLSearchParams({ status });
  if (sessionId) params.set("session_id", sessionId);

  const res = await apiFetch(`${BASE}?${params}`);
  if (!res.ok) {
    throw new Error(`listCandidates: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as AiTaskCandidateListDTO;
}

export async function approveCandidate(
  candidateId: string,
  payload: ApprovePayload = {}
): Promise<AiTaskCandidateDTO> {
  const res = await apiFetch(`${BASE}/${candidateId}/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(`approveCandidate: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as AiTaskCandidateDTO;
}

export async function rejectCandidate(
  candidateId: string,
  reason: string
): Promise<AiTaskCandidateDTO> {
  const res = await apiFetch(`${BASE}/${candidateId}/reject`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reason } satisfies RejectPayload),
  });
  if (!res.ok) {
    throw new Error(`rejectCandidate: ${res.status} ${await res.text()}`);
  }
  return (await res.json()) as AiTaskCandidateDTO;
}
