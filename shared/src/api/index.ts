import axios, { AxiosError, AxiosInstance, InternalAxiosRequestConfig } from "axios";
import Cookies from "js-cookie";
import type {
  DashboardDeadlineSchedule,
  ReportDashboardData,
  ReportDashboardSpec,
} from "../types";

export interface RefreshMeta {
  /** Seconds until the new access token expires (from `expires_in`). */
  expiresIn?: number;
  /** User payload returned by the refresh endpoint, if any. */
  user?: unknown;
}

export interface TokenAdapter {
  getBaseURL(): string;
  getAccessToken(): Promise<string | null> | string | null;
  getRefreshToken(): Promise<string | null> | string | null;
  setTokens(
    access: string,
    refresh: string,
    meta?: RefreshMeta,
  ): Promise<void> | void;
  clearTokens(): Promise<void> | void;
  onUnauthorized?(): void;
}

/** LLM ishlaydigan so'rovlar uchun kutish vaqti (nginx tomonda 300s). */
const LLM_TIMEOUT_MS = 180_000;

const AUTH_ENDPOINTS = [
  "/auth/login",
  "/auth/refresh",
  "/auth/2fa/setup",
  "/auth/2fa/verify",
];

export function createApiClient(adapter: TokenAdapter): AxiosInstance {
  const api = axios.create({
    baseURL: adapter.getBaseURL(),
    timeout: 30_000,
    headers: { "Content-Type": "application/json" },
  });

  api.interceptors.request.use(async (config: InternalAxiosRequestConfig) => {
    if (config.headers.Authorization) return config;
    const token = await adapter.getAccessToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  });

  let refreshing = false;
  // Queue holds both resolve + reject so waiters retry on success AND fail
  // fast on refresh error (previously they hung forever, stranding the UI on
  // a perpetual loader after the session had actually died).
  let refreshQueue: Array<{
    resolve: (token: string) => void;
    reject: (err: unknown) => void;
  }> = [];

  api.interceptors.response.use(
    (res) => res,
    async (error: AxiosError) => {
      const original = error.config as InternalAxiosRequestConfig & {
        _retry?: boolean;
      };

      const isAuthCall =
        original?.url && AUTH_ENDPOINTS.some((p) => original.url!.includes(p));

      if (error.response?.status === 401 && !original._retry && !isAuthCall) {
        original._retry = true;

        if (refreshing) {
          return new Promise((resolve, reject) => {
            refreshQueue.push({
              resolve: (token: string) => {
                original.headers.Authorization = `Bearer ${token}`;
                resolve(api(original));
              },
              reject,
            });
          });
        }

        refreshing = true;
        const refreshToken = await adapter.getRefreshToken();

        if (!refreshToken) {
          refreshing = false;
          await adapter.clearTokens();
          adapter.onUnauthorized?.();
          return Promise.reject(error);
        }

        try {
          const { data } = await axios.post(
            `${adapter.getBaseURL()}/auth/refresh`,
            { refresh_token: refreshToken },
          );
          await adapter.setTokens(data.access_token, data.refresh_token, {
            expiresIn: data.expires_in,
            user: data.user,
          });

          refreshQueue.forEach((cb) => cb.resolve(data.access_token));
          refreshQueue = [];

          original.headers.Authorization = `Bearer ${data.access_token}`;
          return api(original);
        } catch (refreshErr) {
          // Refresh token revoked/expired/rotated — session is dead. Drain the
          // queue with a rejection so no caller hangs, then force re-login.
          refreshQueue.forEach((cb) => cb.reject(refreshErr));
          refreshQueue = [];
          await adapter.clearTokens();
          adapter.onUnauthorized?.();
          return Promise.reject(error);
        } finally {
          refreshing = false;
        }
      }

      return Promise.reject(error);
    },
  );

  return api;
}

// ─── Resource factories ─────────────────────────────────────────────────────

export const createAuthApi = (api: AxiosInstance) => ({
  login: (username: string, password: string, totp_code?: string) =>
    api.post("/auth/login", { username, password, totp_code }),
  logout: (refresh_token: string) =>
    api.post("/auth/logout", { refresh_token }),
  setup2fa: (bootstrap_token: string) =>
    api.post("/auth/2fa/setup", null, {
      headers: { Authorization: `Bearer ${bootstrap_token}` },
    }),
  verify2fa: (bootstrap_token: string, totp_code: string) =>
    api.post(
      "/auth/2fa/verify",
      { totp_code },
      { headers: { Authorization: `Bearer ${bootstrap_token}` } },
    ),
  changePassword: (password_change_token: string, new_password: string) =>
    api.post(
      "/auth/change-password",
      { new_password },
      { headers: { Authorization: `Bearer ${password_change_token}` } },
    ),
  /**
   * Tizimga kirgan xodimning o'z parolini almashtirishi.
   *
   * `changePassword` dan farqi: u admin qo'ygan vaqtinchalik parolni
   * bir martalik token bilan almashtiradi; bu esa oddiy seans bilan ishlaydi
   * (hisoblar hammaga bir xil dastlabki parol bilan yaratilgani uchun kerak).
   */
  changeOwnPassword: (current_password: string, new_password: string) =>
    api.post("/auth/me/password", { current_password, new_password }),

  /**
   * Impersonatsiyani boshlash — faqat super_admin, faqat super_admin bo'lmagan
   * foydalanuvchini. Javob oddiy TokenResponse, ustiga `impersonator` qo'shilgan.
   * Chaqiruvchi admin seansini saqlab qo'yishi shart: `stopImpersonation` uni
   * qaytarib tiklaydi.
   */
  impersonate: (user_id: string) => api.post("/auth/impersonate", { user_id }),

  /**
   * Impersonatsiyani tugatish. Impersonatsiya refresh tokeni bilan
   * autentifikatsiya qilinadi (access token muddati tugagan bo'lsa ham
   * ishlaydi), shuning uchun tokenni ochiq uzatamiz.
   */
  stopImpersonation: (refresh_token: string) =>
    api.post("/auth/impersonate/stop", { refresh_token }),
});

export const createTasksApi = (api: AxiosInstance) => ({
  list: (params?: Record<string, unknown>) => api.get("/tasks", { params }),
  // Per-source rollup behind the dashboard's «Topshiriq manbalari» table.
  // Buckets match the `bucket` param of list(), so a cell and its drill-down
  // can never disagree.
  sourceStats: () => api.get("/tasks/source-stats"),
  get: (id: string) => api.get(`/tasks/${id}`),
  create: (data: unknown) => api.post("/tasks", data),
  update: (id: string, data: unknown) => api.patch(`/tasks/${id}`, data),
  remove: (id: string) => api.delete(`/tasks/${id}`),
  // TASK_FLOW.md §7: a task carrying the DELAYED flag may only move forward
  // when the caller supplies overdue_reason + proposed_deadline in THIS body
  // (or a deadline-change request already exists). Storing the reason on the
  // task via PATCH does not satisfy the backend gate — it reads the body.
  updateStatus: (
    id: string,
    status: string,
    extra?: { overdue_reason?: string; proposed_deadline?: string },
  ) => api.post(`/tasks/${id}/status`, { status, ...(extra ?? {}) }),
  // samaradorlik voice-task: convert an audio Blob to a pre-filled task draft.
  // multipart/form-data field "file" carries the webm/opus blob.
  voiceDraft: (blob: Blob) => {
    const fd = new FormData();
    fd.append("file", blob, "voice-task.webm");
    return api.post("/tasks/voice-draft", fd, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
  // projects-q7t9.1: standalone file uploads on a task. Group them into a
  // TaskResponse via createResponse() while task.status === IN_PROGRESS.
  uploadFile: (id: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return api.post(`/tasks/${id}/files`, fd, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
  listFiles: (id: string) => api.get(`/tasks/${id}/files`),
  // projects-4q04: backend streams the file bytes through this endpoint
  // (instead of returning a presigned MinIO URL the browser couldn't reach).
  // Bearer auth is enforced; callers consume `data` as a Blob.
  downloadFile: (id: string, fileId: string) =>
    api.get(`/tasks/${id}/files/${fileId}`, { responseType: "blob" }),
  deleteFile: (id: string, fileId: string) =>
    api.delete(`/tasks/${id}/files/${fileId}`),
  // projects-q7t9.1: executor work submission. Server validates
  // status===IN_PROGRESS and that the caller is an assignee.
  // samaradorlik-3vu: field_values carries per-field answers when the task
  // has form_fields defined by the creator.
  createResponse: (
    id: string,
    body: {
      comment?: string | null;
      attachment_ids?: string[];
      field_values?: Array<{
        field_id: string;
        number_value?: number | null;
        file_id?: string | null;
      }> | null;
    },
  ) => api.post(`/tasks/${id}/responses`, body),
  // samaradorlik-3vu: upload a sample document for a FILE-type form field
  // at task-creation time (before the task exists). Returns {minio_key, filename}.
  uploadSampleFile: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return api.post("/tasks/form-fields/upload-sample", fd, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
  // samaradorlik-3vu: download a sample doc by its MinIO key so the executor
  // can read the template before filling in their answer. Streams via the API
  // like downloadFile — callers consume `data` as a Blob.
  downloadSampleFile: (minioKey: string, filename: string) =>
    api.get("/tasks/form-fields/download-sample", {
      params: { key: minioKey, filename },
      responseType: "blob",
    }),
  listResponses: (id: string) => api.get(`/tasks/${id}/responses`),
  // samaradorlik-6fo.4: reviewer manual re-run of the Gemini relevance
  // analysis. Resets the verdict to pending and re-enqueues the worker.
  reanalyzeResponse: (id: string, responseId: string) =>
    api.post(`/tasks/${id}/responses/${responseId}/reanalyze`),
  // projects-2jnn.1: append-only comment thread between executors and the
  // creator chain. Server returns asc, paginated; UI scrolls to bottom.
  listComments: (
    id: string,
    params?: { page?: number; page_size?: number },
  ) => api.get(`/tasks/${id}/comments`, { params }),
  createComment: (id: string, content: string) =>
    api.post(`/tasks/${id}/comments`, { content }),
  // projects-lpsi: author-only edit/delete within a 5-minute window. Server
  // returns 410 once the window has elapsed; FE surfaces "vaqt tugadi".
  editComment: (id: string, commentId: string, content: string) =>
    api.patch(`/tasks/${id}/comments/${commentId}`, { content }),
  deleteComment: (id: string, commentId: string) =>
    api.delete(`/tasks/${id}/comments/${commentId}`),
  // projects-xehn: aggregated TaskResponses across the descendant subtree
  // for the root creator's review surface. Backend gates to caller's
  // creator-chain — non-chain users get 403.
  listDescendantResponses: (id: string) =>
    api.get(`/tasks/${id}/descendant-responses`),
  updateAssigneeStatus: (id: string, userId: string, status: string) =>
    api.post(`/tasks/${id}/assignees/${userId}/status`, { status }),
  updateAssignees: (
    id: string,
    data: { assignee_ids: string[]; responsible_assignee_id?: string },
  ) => api.patch(`/tasks/${id}/assignees`, data),
  updateSupervisors: (id: string, supervisor_ids: string[]) =>
    api.patch(`/tasks/${id}/supervisors`, { supervisor_ids }),
  workloadCheck: (userIds: string[], excludeTaskId?: string) =>
    api.get("/tasks/workload-check", {
      params: { user_ids: userIds, exclude_task_id: excludeTaskId },
      paramsSerializer: {
        indexes: null,
      },
    }),
  requestDeadline: (
    id: string,
    data: { new_deadline: string; reason: string },
  ) => api.post(`/tasks/${id}/deadline-request`, data),
  // samaradorlik-hpj — review wizard. Assignee-only; a requested_deadline
  // routes into the deadline-request flow above rather than moving the
  // deadline directly.
  submitReview: (
    id: string,
    data: {
      estimate: string;
      priority_ack: boolean;
      deadline_ack: boolean;
      requested_deadline?: string;
      deadline_reason?: string;
    },
  ) => api.post(`/tasks/${id}/review`, data),
  // TASK_FLOW.md §4 + §12 — Rahbar / Bo'lim boshlig'i only.
  cancel: (id: string, reason: string) =>
    api.post(`/tasks/${id}/cancel`, { reason }),
  // TASK_FLOW.md §11 — non-terminal descendants that auto-cancel on parent
  // cancel. Used by the cascade-cancel confirmation modal.
  cascadePreview: (id: string) =>
    api.get(`/tasks/${id}/cascade-preview`),
  // TASK_FLOW.md §9 — multi-level approval chain.
  listApprovals: (id: string) => api.get(`/tasks/${id}/approvals`),
  approve: (id: string, reason?: string) =>
    api.post(`/tasks/${id}/approve`, { reason }),
  reject: (id: string, reason?: string) =>
    api.post(`/tasks/${id}/reject`, { reason }),
  // projects-rl1p — hierarchical creator-chain.
  children: (id: string) => api.get(`/tasks/${id}/children`),
  ancestors: (id: string) => api.get(`/tasks/${id}/ancestors`),
  // projects-r4x6 — full descendant subtree for hierarchy drill-down. Flat
  // list endpoint is scoped to direct creator/assignee involvement; ancestors
  // use this to surface sub-tasks delegated further down the chain.
  descendants: (id: string) => api.get(`/tasks/${id}/descendants`),
  // TASK_FLOW.md §8 — executor cannot reject directly; requests removal.
  createRemovalRequest: (id: string, reason: string) =>
    api.post(`/tasks/${id}/removal-requests`, { reason }),
  listRemovalRequests: (id: string) =>
    api.get(`/tasks/${id}/removal-requests`),
  history: (id: string) => api.get(`/tasks/${id}/history`),
  historyCanView: (id: string) => api.get(`/tasks/${id}/history/can-view`),
  listHistoryGrants: (id: string) => api.get(`/tasks/${id}/history/grants`),
  createHistoryGrant: (
    id: string,
    data: { grantee_type: "user" | "role"; grantee_id: string },
  ) => api.post(`/tasks/${id}/history/grants`, data),
  deleteHistoryGrant: (id: string, grantId: string) =>
    api.delete(`/tasks/${id}/history/grants/${grantId}`),
});

export const createRemovalRequestsApi = (api: AxiosInstance) => ({
  list: (params?: { status?: "pending" | "approved" | "rejected" | "cancelled" }) =>
    api.get("/removal-requests", { params }),
  get: (id: string) => api.get(`/removal-requests/${id}`),
  approve: (id: string, decision_reason?: string) =>
    api.post(`/removal-requests/${id}/approve`, { decision_reason }),
  reject: (id: string, decision_reason?: string) =>
    api.post(`/removal-requests/${id}/reject`, { decision_reason }),
  cancel: (id: string, decision_reason?: string) =>
    api.post(`/removal-requests/${id}/cancel`, { decision_reason }),
});

export const createBlockersApi = (api: AxiosInstance) => ({
  create: (data: unknown) => api.post("/blockers", data),
  resolve: (id: string) => api.post(`/blockers/${id}/resolve`),
});

/** Problem cases are a separate workflow from task blockers. Every mutation
 * accepts an optional idempotency key, which lets the UI safely retry on a
 * flaky connection without duplicating a route or a notification. */
const normalizeProblem = (raw: Record<string, any>) => ({
  ...raw,
  description: raw.description ?? raw.initial_description ?? "",
  impact: raw.impact ?? raw.impact_description ?? null,
  updated_at: raw.updated_at ?? raw.last_activity_at,
  reporter: raw.reporter ?? { id: raw.reporter_id, full_name: "Murojaatchi" },
  current_leader: raw.current_leader ?? null,
  executive_summary: raw.executive_summary ?? raw.root_cause_summary ?? null,
  root_cause: raw.root_cause ?? (raw.root_cause_summary ? { text: raw.root_cause_summary, classification: raw.root_cause_kind, confidence: raw.root_cause_status ?? "hypothesis" } : null),
  why_steps: (raw.why_steps ?? []).map((step: Record<string, any>) => ({ ...step, question: step.question ?? step.question_text, answer: step.answer ?? step.answer_summary })),
  files: raw.files ?? [],
  pending_requests: (raw.pending_requests ?? []).map((request: Record<string, any>) => ({ ...request, question: request.question ?? request.question_text, reason: request.reason ?? request.selection_basis, recipient: request.recipient ?? { id: request.recipient_id, full_name: "Mas’ul xodim" }, problem_version: raw.version })),
  routes: (raw.routes ?? []).map((route: Record<string, any>) => ({ ...route, created_at: route.created_at ?? route.sent_at, to_leader: route.to_leader ?? { id: route.to_leader_id, full_name: "Rahbar" }, from_leader: route.from_leader ?? (route.from_user_id ? { id: route.from_user_id, full_name: "Avvalgi rahbar" } : null) })),
});

const normalizeResponse = <T>(response: T & { data: unknown }) => {
  const raw = response.data;
  const data = Array.isArray(raw) ? raw.map((item) => normalizeProblem(item as Record<string, any>)) : normalizeProblem((raw ?? {}) as Record<string, any>);
  return { ...response, data };
};

export const createProblemsApi = (api: AxiosInstance) => ({
  create: (body: unknown, idempotencyKey?: string) =>
    api.post("/problems/", body, idempotencyKey ? { headers: { "Idempotency-Key": idempotencyKey } } : undefined),
  get: (id: string) => api.get(`/problems/${id}`).then(normalizeResponse),
  update: (id: string, body: { title?: string; initial_description?: string; impact_description?: string; severity?: string; confidentiality?: string; expected_version: number }) => api.patch(`/problems/${id}`, body),
  remove: (id: string) => api.delete(`/problems/${id}`),
  mine: (params?: Record<string, unknown>) => api.get("/problems/mine", { params }).then(normalizeResponse),
  requestsMine: () => api.get("/problems/requests/mine").then((response) => ({ ...response, data: (response.data as Record<string, any>[]).map((request) => ({ ...request, question: request.question ?? request.question_text, reason: request.reason ?? request.selection_basis, recipient: { id: request.recipient_id, full_name: "Mas’ul xodim" } })) })),
  leaderInbox: (params?: Record<string, unknown>) => api.get("/problems/leader/inbox", { params }).then(normalizeResponse),
  uploadFile: (id: string, file: File, expectedVersion: number) => {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("expected_version", String(expectedVersion));
    return api.post(`/problems/${id}/files`, formData, { headers: { "Content-Type": "multipart/form-data" } });
  },
  startAnalysis: (id: string, body: { consent: true; expected_version: number }) => api.post(`/problems/${id}/start-analysis`, body),
  answerWhy: (problemId: string, stepId: string, body: { text: string; expected_version: number }) =>
    api.post(`/problems/${problemId}/why-steps/${stepId}/answer`, body),
  informationRequestSuggestions: (id: string) => api.get(`/problems/${id}/information-request-suggestions`),
  createInformationRequest: (id: string, body: { recipient_id: string; question_text: string; selection_basis: string; expected_version: number; due_at?: string; why_step_id?: string }) =>
    api.post(`/problems/${id}/information-requests`, body),
  answerRequest: (id: string, body: { text: string; expected_version: number; suggested_recipient_id?: string }) =>
    api.post(`/problems/requests/${id}/answer`, body),
  declineRequest: (id: string, body: { reason: string; expected_version: number; suggested_recipient_id?: string }) => api.post(`/problems/requests/${id}/decline`, body),
  requestExtension: (id: string, body: { reason: string; requested_due_at: string; expected_version: number }) => api.post(`/problems/requests/${id}/request-extension`, body),
  reporterReview: (id: string, body: { decision: "confirm" | "correct" | "add_evidence"; note?: string; expected_version: number }) =>
    api.post(`/problems/${id}/reporter-review`, body),
  eligibleLeaders: (id: string) => api.get(`/problems/${id}/eligible-leaders`).then((response) => { const data = response.data as { default_leader?: Record<string, any> | null; eligible?: Record<string, any>[] }; const items = (data.eligible ?? []).map((leader) => ({ ...leader, is_default: leader.id === data.default_leader?.id, can_receive: true })); return { ...response, data: items }; }),
  submitToLeader: (id: string, body: { leader_id?: string; expected_version: number; idempotency_key: string }) =>
    api.post(`/problems/${id}/submit-to-leader`, body),
  messages: (id: string, cursor?: string) => api.get(`/problems/${id}/messages`, { params: cursor ? { cursor } : undefined }).then((response) => ({ ...response, data: (response.data as Record<string, any>[]).map((message) => ({ ...message, content: message.content ?? message.body, author: message.author ?? { id: message.author_id, full_name: "Ishtirokchi" } })) })),
  sendMessage: (id: string, body: { body: string; reply_to_id?: string; idempotency_key: string }) => api.post(`/problems/${id}/messages`, body),
  markRead: (id: string) => api.post(`/problems/${id}/mark-read`),
  remind: (id: string, requestId: string) => api.post(`/problems/${id}/remind`, undefined, { params: { request_id: requestId } }),
  rerouteRequest: (id: string, body: { request_id: string; recipient_id: string; selection_basis: string; expected_version: number }) => api.post(`/problems/${id}/reroute-request`, body),
  escalate: (id: string, body: { leader_id?: string; summary: string; expected_version: number; idempotency_key: string }) => api.post(`/problems/${id}/escalate`, body),
  routeToCouncil: (id: string, body: { question: string; expected_version: number }) => api.post(`/problems/${id}/route-to-council`, body),
  resolve: (id: string, body: { resolution_note: string; expected_version: number }) => api.post(`/problems/${id}/resolve`, body),
  requestReopen: (id: string, body: { reason: string; expected_version: number }) => api.post(`/problems/${id}/request-reopen`, body),
  routes: (id: string) => api.get(`/problems/${id}/routes`).then((response) => ({ ...response, data: (response.data as Record<string, any>[]).map((route) => ({ ...route, created_at: route.created_at ?? route.sent_at, to_leader: { id: route.to_leader_id, full_name: "Rahbar" }, from_leader: route.from_user_id ? { id: route.from_user_id, full_name: "Avvalgi rahbar" } : null })) })),
  timeline: (id: string) => api.get(`/problems/${id}/timeline`).then((response) => ({ ...response, data: (response.data as Record<string, any>[]).map((event) => ({ ...event, type: event.type ?? event.event_type, title: event.title ?? event.event_type, created_at: event.created_at ?? event.occurred_at, actor: event.actor ?? (event.actor_id ? { id: event.actor_id, full_name: "Ishtirokchi" } : null) })) })),
});

/** One command-center workspace: all reads and governed writes remain scoped
 * to a DecisionCase, so the UI never needs a second AI menu/context. */
export const createAiCommandCenterApi = (api: AxiosInstance) => ({
  createCase: (body: { title: string; question: string; sensitivity?: "internal" | "restricted" | "confidential"; evidence?: unknown[] }) => api.post("/ai-command-center/cases", body),
  cases: () => api.get("/ai-command-center/cases"),
  case: (id: string) => api.get(`/ai-command-center/cases/${id}`),
  updateCase: (id: string, body: { title?: string; question?: string; sensitivity?: "internal" | "restricted" | "confidential" }) => api.patch(`/ai-command-center/cases/${id}`, body),
  deleteCase: (id: string) => api.delete(`/ai-command-center/cases/${id}`),
  runCouncil: (id: string, body: { agent_keys: string[]; provider_enabled?: boolean }) => api.post(`/ai-command-center/cases/${id}/council`, body),
  createCouncilRun: (id: string, body: { question?: string; agent_keys?: string[] }) => api.post(`/ai-command-center/cases/${id}/council-runs`, body),
  councilRun: (runId: string) => api.get(`/ai-command-center/council-runs/${runId}`),
  councilRunEvents: (runId: string) => api.get(`/ai-command-center/council-runs/${runId}/events`),
  messages: (id: string) => api.get(`/ai-command-center/cases/${id}/messages`),
  sendMessage: (id: string, body: { text: string; reply_to_id?: string; reply_to_agent?: string; evidence_ids?: string[]; use_current_data?: boolean; agent_keys: string[]; provider_enabled?: boolean }) => api.post(`/ai-command-center/cases/${id}/messages`, body),
  forwardMessage: (id: string, body: { recipient_id: string; text: string; reply_to_id?: string; idempotency_key: string }) => api.post(`/ai-command-center/cases/${id}/forward`, body),
  forwardedMessage: (actionId: string) => api.get(`/ai-command-replies/${actionId}`),
  replyToForwardedMessage: (actionId: string, text: string) => api.post(`/ai-command-replies/${actionId}`, { text }),
  graph: (id: string) => api.get(`/ai-command-center/cases/${id}/graph`),
  timeline: (id: string) => api.get(`/ai-command-center/cases/${id}/timeline`),
  evidence: (id: string) => api.get(`/ai-command-center/cases/${id}/evidence`),
  addEvidence: (id: string, body: { kind: "external"; ref_type: "manual_link"; ref_id: string; label: string; excerpt?: string; source_url?: string }) => api.post(`/ai-command-center/cases/${id}/evidence`, body),
  uploadEvidenceFile: (id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api.post(`/ai-command-center/cases/${id}/evidence/file`, form, { headers: { "Content-Type": "multipart/form-data" } });
  },
  evidenceFileUrl: (id: string, evidenceId: string) => `/api/v1/ai-command-center/cases/${id}/evidence/files/${evidenceId}`,
  claims: (id: string) => api.get(`/ai-command-center/cases/${id}/claims`),
  challengeClaim: (id: string, body: { reason: string; evidence_ids?: string[] }) => api.post(`/ai-command-center/claims/${id}/challenge`, body),
  compareScenarios: (id: string, body: { baseline: number; options: Array<{ name: string; expected_delta: number; confidence: number; assumptions?: string[] }>; workload?: Record<string, number>; dependencies?: Array<Record<string, unknown>> }) => api.post(`/ai-command-center/cases/${id}/scenarios/compare`, body),
  proposeAction: (id: string, body: { action_type: string; payload: Record<string, unknown>; idempotency_key: string }) => api.post(`/ai-command-center/cases/${id}/actions`, body),
  action: (id: string) => api.get(`/ai-command-center/actions/${id}`),
  editAction: (id: string, body: { payload: Record<string, unknown>; reason: string }) => api.put(`/ai-command-center/actions/${id}`, body),
  rejectAction: (id: string, reason: string) => api.post(`/ai-command-center/actions/${id}/reject`, { reason }),
  retryAction: (id: string) => api.post(`/ai-command-center/actions/${id}/retry`),
  confirmAction: (action: { id: string; payload_hash: string; version: number }) => api.post(`/ai-command-center/actions/${action.id}/confirm`, {
    confirmation_text: "CONFIRM",
    expected_payload_hash: action.payload_hash,
    expected_version: action.version,
  }),
  createMission: (caseId: string, body: { objective: string; metric_key: string; baseline: number; target: number }) => api.post(`/ai-command-center/cases/${caseId}/missions`, body),
  mission: (id: string) => api.get(`/ai-command-center/missions/${id}`),
  missionSnapshots: (id: string) => api.get(`/ai-command-center/missions/${id}/snapshots`),
  addMissionSnapshot: (id: string, body: { value: number; note?: string }) => api.post(`/ai-command-center/missions/${id}/snapshots`, body),
  activateMission: (id: string) => api.post(`/ai-command-center/missions/${id}/activate`),
  replanMission: (id: string, reason: string) => api.post(`/ai-command-center/missions/${id}/replan`, { reason }),
  closeMission: (id: string, reason: string) => api.post(`/ai-command-center/missions/${id}/close`, { reason }),
});

export const createNotificationsApi = (api: AxiosInstance) => ({
  list: (params?: Record<string, unknown>) =>
    api.get("/notifications", { params }),
  markRead: (id: string) => api.post(`/notifications/${id}/read`),
  markAllRead: () => api.post("/notifications/read-all"),
  manualSend: (data: {
    title: string;
    body: string;
    user_ids?: string[];
    department_ids?: string[];
    data?: Record<string, unknown>;
  }) => api.post("/notifications/manual-send", data),
  adminLog: (params?: {
    page?: number;
    page_size?: number;
    user_id?: string;
    event_type?: string;
    is_read?: boolean;
    category?: "manual" | "auto";
  }) => api.get("/notifications/admin/log", { params }),
});

export const createDevicesApi = (api: AxiosInstance) => ({
  register: (data: {
    platform: "ios" | "android";
    fcm_token: string;
    app_version?: string;
  }) => api.post("/notifications/devices", data),
  heartbeat: (deviceId: string, data: { app_version?: string } = {}) =>
    api.patch(`/notifications/devices/${deviceId}/heartbeat`, data),
  unregister: (deviceId: string) =>
    api.delete(`/notifications/devices/${deviceId}`),
});

export const createUsersApi = (api: AxiosInstance) => ({
  list: (params?: {
    department_id?: string;
    role?: string;
    is_active?: boolean | null;
    include_deleted?: boolean;
    search?: string;
  }) => api.get("/users", { params }),
  me: () => api.get("/users/me"),
  performance: () => api.get("/users/me/performance"),
  // Org-wide performance leaderboard (score desc) — consumed by the
  // dashboard "Samaradorlik reytingi" block. Backend: GET /users/leaderboard.
  leaderboard: (params?: { limit?: number }) =>
    api.get("/users/leaderboard", { params }),
  create: (data: {
    username: string;
    email: string;
    full_name: string;
    password: string;
    phone?: string | null;
    role?: string;
    department_id?: string | null;
    level?: number;
    role_description: string;
    // Lavozim nomi — display-only, never reaches the LLM.
    job_title?: string | null;
  }) => api.post("/users", data),
  update: (
    userId: string,
    data: {
      email?: string;
      full_name?: string;
      phone?: string | null;
      department_id?: string | null;
      role?: string;
      level?: number;
      role_description?: string;
      role_description_self?: string | null;
      job_title?: string | null;
    },
  ) => api.patch(`/users/${userId}`, data),
  setActive: (userId: string, isActive: boolean) =>
    api.patch(`/users/${userId}/active`, { is_active: isActive }),
  remove: (userId: string) => api.delete(`/users/${userId}`),
  resetPassword: (userId: string, tempPassword?: string) =>
    api.post(`/users/${userId}/reset-password`, {
      temp_password: tempPassword ?? null,
    }),
  setManualFcmPermission: (userId: string, canSend: boolean) =>
    api.patch(`/users/${userId}/manual-fcm-permission`, {
      can_send_manual_fcm: canSend,
    }),

  // Self-service profile (current user edits own image/name/age/gender/contacts).
  updateMe: (data: {
    full_name?: string;
    phone?: string | null;
    email?: string;
    birth_date?: string | null;
    gender?: "male" | "female" | null;
    telegram?: string | null;
    address_district_id?: string | null;
    address_line?: string | null;
    role_description_self?: string | null;
    default_task_source_id?: string | null;
  }) => api.patch("/users/me/profile", data),
  uploadAvatar: (formData: FormData) =>
    api.post("/users/me/avatar", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),
  deleteAvatar: () => api.delete("/users/me/avatar"),

  // Admin-side avatar management for an arbitrary user (admin user panel).
  uploadUserAvatar: (userId: string, formData: FormData) =>
    api.post(`/users/${userId}/avatar`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),
  deleteUserAvatar: (userId: string) => api.delete(`/users/${userId}/avatar`),
});

export const createDepartmentsApi = (api: AxiosInstance) => ({
  list: () => api.get("/departments"),
  tree: () => api.get("/departments/tree"),
  get: (id: string) => api.get(`/departments/${id}`),
  create: (data: {
    name: string;
    code?: string | null;
    parent_id?: string | null;
    head_id?: string | null;
  }) => api.post("/departments", data),
  update: (
    id: string,
    data: {
      name?: string;
      code?: string | null;
      parent_id?: string | null;
      head_id?: string | null;
    },
  ) => api.patch(`/departments/${id}`, data),
  remove: (id: string) => api.delete(`/departments/${id}`),
});

// AI-analysed Excel reports on the dashboard. The shared client defaults to
// Content-Type: application/json, so every multipart call MUST override it —
// axios then substitutes the real boundary.
export const createDataReportsApi = (api: AxiosInstance) => ({
  list: () => api.get("/data-reports"),
  get: (id: string) => api.get(`/data-reports/${id}`),
  create: (formData: FormData) =>
    api.post("/data-reports", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),
  addVersion: (id: string, formData: FormData) =>
    api.post(`/data-reports/${id}/versions`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),
  version: (id: string, versionId: string) =>
    api.get(`/data-reports/${id}/versions/${versionId}`),
  update: (id: string, data: { title?: string; prompt?: string }) =>
    api.patch(`/data-reports/${id}`, data),
  remove: (id: string) => api.delete(`/data-reports/${id}`),
});

// "Dashboardga fayllar". Catalogue writes need admin:settings; `mine`,
// submissions and tickets are for the assignee / dashboard viewer.
export const createDashboardFilesApi = (api: AxiosInstance) => ({
  listCategories: () => api.get("/dashboard-files/categories"),
  createCategory: (data: { name: string }) =>
    api.post("/dashboard-files/categories", data),

  listItems: (params?: {
    category_id?: string;
    assignee_id?: string;
    is_active?: boolean;
  }) => api.get("/dashboard-files/items", { params }),
  myItems: () => api.get("/dashboard-files/items/mine"),
  createItem: (formData: FormData) =>
    api.post("/dashboard-files/items", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),
  /**
   * Xodim o'ziga o'zi topshiriq yaratadi («Rahbar dashboardiga»).
   *
   * Boshqaruv ruxsati kerak emas — mas'ul har doim chaqiruvchining o'zi.
   * `publish=true` bo'lsa yuklangan fayl shu zahoti ijro sifatida qabul
   * qilinadi va dashboardda ko'rinadi (AI ishlaydi — o'n soniyalar ketadi).
   */
  createOwnItem: (formData: FormData) =>
    api.post("/dashboard-files/items/self", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),
  updateItem: (
    id: string,
    data: {
      title?: string;
      category_id?: string | null;
      assignee_id?: string;
      period?: string;
      deadline_schedule?: DashboardDeadlineSchedule;
      prompt_text?: string;
      is_active?: boolean;
      // null — ta'rifni o'chirish (keyingi yuklamada AI qaytadan tuzadi).
      dashboard_spec?: ReportDashboardSpec | null;
    },
  ) => api.patch(`/dashboard-files/items/${id}`, data),
  removeItem: (id: string) => api.delete(`/dashboard-files/items/${id}`),

  /**
   * Topshiriq saqlashdan OLDIN dashboardni ko'rish.
   *
   * `spec` bo'lmasa AI shablon fayl + promtdan ta'rif tuzadi (o'n soniyalar
   * ketishi mumkin); `spec` berilsa faqat qayta hisoblanadi va darhol qaytadi.
   * Fayl saqlanmaydi.
   */
  dashboardPreview: (formData: FormData) =>
    api.post("/dashboard-files/dashboard-preview", formData, {
      headers: { "Content-Type": "multipart/form-data" },
      // Umumiy 30s LLM chaqiruvi uchun yetmaydi: ko'p varaqli faylda model
      // javobi yarim daqiqadan oshadi va so'rov brauzer tomonida uzilib,
      // «Dashboardni yaratib bo'lmadi» degan xato chiqardi.
      timeout: LLM_TIMEOUT_MS,
    }),
  // Blob responses — the caller turns them into a download.
  templateUrl: (id: string) => `/dashboard-files/items/${id}/template`,
  downloadTemplate: (id: string) =>
    api.get(`/dashboard-files/items/${id}/template`, { responseType: "blob" }),

  // Runs the LLM inline; expect this call to take tens of seconds.
  analyse: (itemId: string, formData: FormData) =>
    api.post(`/dashboard-files/items/${itemId}/submissions`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: LLM_TIMEOUT_MS,
    }),
  updateSummary: (submissionId: string, data: { summary_text: string }) =>
    api.patch(`/dashboard-files/submissions/${submissionId}`, data),
  /**
   * Yuklangan hisobot dashboardini tahrirlash (xodim ham, admin ham).
   *
   * Saqlangan fayl serverda qayta o'qiladi va ta'rif unga qo'llanadi, ya'ni
   * raqamlar har doim jadvaldan chiqadi. `save_to_item` — ko'rinishni
   * topshiriqqa ham yozish, keyingi yuklamalar uchun.
   */
  /**
   * Yuklangan faylning varaqlari va ustunlari.
   *
   * Tahrirlagichdagi «Element qo'shish» tugmalari shu ro'yxatsiz o'chiq
   * turadi — yangi blok qaysi ustundan qurilishi noma'lum bo'ladi.
   */
  submissionSheets: (submissionId: string) =>
    api.get(`/dashboard-files/submissions/${submissionId}/sheets`),
  updateSubmissionDashboard: (
    submissionId: string,
    spec: ReportDashboardSpec,
    save_to_item = true,
    /** To'ldirilsa AI mavjud ta'rif USTIGA blok qo'shadi — o'n soniyalar
     *  ketadi, shuning uchun so'rov LLM taymauti bilan ketadi. */
    ai_prompt?: string,
    /** `false` — natija faqat qaytariladi, hech qayerga yozilmaydi
     *  (tahrirlash rejimidagi oldindan ko'rish). */
    persist = true,
    /** `regenerate` — ta'rifni NOLDAN tuzish (mavjud bloklar namuna ham
     *  bo'lmaydi); `block` — FAQAT bitta elementni promt bo'yicha qayta
     *  yozish (qolgan bloklarga tegilmaydi). */
    opts?: {
      title?: string;
      regenerate?: boolean;
      prompt_override?: string;
      block?: { kind: string; index: number; prompt: string };
      manual_dashboard?: ReportDashboardData;
    },
  ) =>
    api.patch(
      `/dashboard-files/submissions/${submissionId}/dashboard`,
      {
        spec,
        title: opts?.title?.trim() || null,
        save_to_item,
        ai_prompt: ai_prompt || null,
        persist,
        regenerate: opts?.regenerate ?? false,
        prompt_override: opts?.prompt_override || null,
        block_kind: opts?.block?.kind ?? null,
        block_index: opts?.block?.index ?? null,
        block_prompt: opts?.block?.prompt ?? null,
        manual_dashboard: opts?.manual_dashboard ?? null,
      },
      ai_prompt || opts?.regenerate || opts?.block
        ? { timeout: LLM_TIMEOUT_MS }
        : undefined,
    ),
  approve: (submissionId: string) =>
    api.post(`/dashboard-files/submissions/${submissionId}/approve`),

  tickets: (params?: {
    category_id?: string;
    all_categories?: boolean;
    limit?: number;
  }) => api.get("/dashboard-files/tickets", { params }),
  reorderTickets: (item_ids: string[], params?: { category_id?: string }) =>
    api.post("/dashboard-files/tickets/reorder", { item_ids }, { params }),
  // Dashboard tiles: categories that hold at least one approved summary.
  ticketCategories: () => api.get("/dashboard-files/ticket-categories"),
  downloadSubmissionFile: (submissionId: string) =>
    api.get(`/dashboard-files/submissions/${submissionId}/file`, {
      responseType: "blob",
    }),
});

// Admin-maintained task origin catalogue. `list` is readable by any
// authenticated user (the create-task dropdown needs it); writes require
// admin:settings.
export const createTaskSourcesApi = (api: AxiosInstance) => ({
  // withCounts costs a GROUP BY over tasks — only the admin page needs it.
  list: (withCounts = false) =>
    api.get("/task-sources", withCounts ? { params: { with_counts: true } } : undefined),
  create: (data: { name: string }) => api.post("/task-sources", data),
  update: (id: string, data: { name?: string }) =>
    api.patch(`/task-sources/${id}`, data),
  // Whole ordered id list — index becomes sort_order. Idempotent, so a
  // dropped drag can simply be re-sent.
  reorder: (ids: string[]) => api.put("/task-sources/reorder", { ids }),
  remove: (id: string) => api.delete(`/task-sources/${id}`),
});

// projects-o9i1: admin task-flow assignment rules + the policy-filtered
// assignable-user list consumed by the task-create dropdown.
export const createTaskFlowApi = (api: AxiosInstance) => ({
  assignableUsers: () => api.get("/task-flow/assignable-users"),
  listRules: () => api.get("/task-flow/rules"),
  createRule: (data: unknown) => api.post("/task-flow/rules", data),
  updateRule: (id: string, data: unknown) =>
    api.put(`/task-flow/rules/${id}`, data),
  removeRule: (id: string) => api.delete(`/task-flow/rules/${id}`),
});

export const createSavedViewsApi = (api: AxiosInstance) => ({
  list: (scope?: string) =>
    api.get("/saved-views", { params: scope ? { scope } : undefined }),
  create: (data: { name: string; scope?: string; config: unknown }) =>
    api.post("/saved-views", data),
  update: (id: string, data: { name?: string; config?: unknown }) =>
    api.patch(`/saved-views/${id}`, data),
  remove: (id: string) => api.delete(`/saved-views/${id}`),
});

export const createRecurrencesApi = (api: AxiosInstance) => ({
  list: (params?: { active?: boolean }) =>
    api.get("/recurrences", { params }),
  get: (id: string) => api.get(`/recurrences/${id}`),
  create: (data: {
    name: string;
    description?: string;
    cron_expr: string;
    timezone?: string;
    template_task_id: string;
    deadline_offset_hours?: number;
    active?: boolean;
  }) => api.post("/recurrences", data),
  update: (
    id: string,
    data: {
      name?: string;
      description?: string;
      cron_expr?: string;
      timezone?: string;
      deadline_offset_hours?: number;
      active?: boolean;
    },
  ) => api.patch(`/recurrences/${id}`, data),
  remove: (id: string) => api.delete(`/recurrences/${id}`),
  runNow: (id: string) => api.post(`/recurrences/${id}/run-now`),
});

export const createCalendarApi = (api: AxiosInstance) => ({
  overlap: (params: {
    user_id: string;
    from: string;
    to: string;
    exclude_task_id?: string;
  }) => api.get("/calendar/overlap", { params }),
  workConfig: (deptId?: string) =>
    api.get("/calendar/work-config", {
      params: deptId ? { department_id: deptId } : undefined,
    }),
  holidays: (deptId?: string) =>
    api.get("/calendar/holidays", {
      params: deptId ? { department_id: deptId } : undefined,
    }),
});

export const createReportsApi = (api: AxiosInstance) => ({
  kpi: (params: { from: string; to: string; department_id?: string }) =>
    api.get("/reports/kpi/export", { params: { ...params, format: "json" } }),
  exportXlsx: (params: { from: string; to: string; department_id?: string }) =>
    api.get("/reports/kpi/export", {
      params: { ...params, format: "xlsx" },
      responseType: "blob",
    }),
});

export const createAuditApi = (api: AxiosInstance) => ({
  list: (params?: {
    page?: number;
    page_size?: number;
    entity_type?: string;
    entity_id?: string;
    action?: string;
    user_id?: string;
    from?: string;
    to?: string;
  }) => api.get("/audit", { params }),
  exportJob: (params: {
    format: "pdf" | "xlsx";
    entity_type?: string;
    entity_id?: string;
    action?: string;
    user_id?: string;
    task_id?: string;
    from?: string;
    to?: string;
  }) => api.get("/audit/export", { params }),
});

export const createNotificationMonitoringApi = (api: AxiosInstance) => ({
  list: (params?: {
    page?: number;
    page_size?: number;
    event_type?: string;
    source?: "manual" | "system" | "scheduled";
    outcome?: "sent" | "partial" | "failed" | "skipped" | "no_devices";
    sender_id?: string;
    recipient_user_id?: string;
    since_hours?: number;
  }) => api.get("/admin/notification-sends", { params }),
  metrics: (windowHours: number = 24) =>
    api.get("/admin/notification-sends/metrics", {
      params: { window_hours: windowHours },
    }),
});

export const createNotificationPoliciesApi = (api: AxiosInstance) => ({
  list: () => api.get("/admin/notification-policies"),
  get: (eventType: string) =>
    api.get(`/admin/notification-policies/${eventType}`),
  upsert: (
    eventType: string,
    data: {
      enabled: boolean;
      priority: "high" | "normal" | "low";
      ttl_seconds: number;
      android_channel_id?: string | null;
      ios_interruption_level:
        | "active"
        | "passive"
        | "time_sensitive"
        | "critical";
      require_biometric_unlock: boolean;
      quiet_hours_start?: number | null;
      quiet_hours_end?: number | null;
      quiet_hours_respect: boolean;
    },
  ) => api.put(`/admin/notification-policies/${eventType}`, data),
});

export const createAdminUsersApi = (api: AxiosInstance) => ({
  // TASK_FLOW.md §10: clear repeat-offender assignment lock.
  unlockAssignments: (userId: string) =>
    api.post(`/admin/users/${userId}/unlock-assignments`),
});

export const createAdminApi = (api: AxiosInstance) => ({
  // Session token TTL policy (access + refresh lifetimes).
  getTokenPolicy: () => api.get("/admin/token-policy"),
  updateTokenPolicy: (data: {
    access_token_ttl_min: number;
    refresh_token_ttl_days: number;
    mobile_refresh_ttl_days: number;
  }) => api.put("/admin/token-policy", data),

  getSystemConfig: () => api.get("/admin/system-config"),
  updateSystemConfig: (data: {
    work_start_hour: number;
    work_end_hour: number;
    work_days: number[];
    timezone: string;
  }) => api.put("/admin/system-config", data),
  listHolidays: () => api.get("/admin/holidays"),
  createHoliday: (data: {
    holiday_date: string;
    name: string;
    is_recurring?: boolean;
  }) => api.post("/admin/holidays", data),
  deleteHoliday: (id: string) => api.delete(`/admin/holidays/${id}`),

  // Per-department work-config overrides
  getDepartmentWorkConfig: (deptId: string) =>
    api.get(`/admin/departments/${deptId}/work-config`),
  upsertDepartmentWorkConfig: (
    deptId: string,
    data: {
      work_start_hour?: number | null;
      work_end_hour?: number | null;
      work_days?: number[] | null;
      timezone?: string | null;
    },
  ) => api.put(`/admin/departments/${deptId}/work-config`, data),
  clearDepartmentWorkConfig: (deptId: string) =>
    api.delete(`/admin/departments/${deptId}/work-config`),

  // Per-department holiday overrides
  listDepartmentHolidays: (deptId: string) =>
    api.get(`/admin/departments/${deptId}/holidays`),
  createDepartmentHoliday: (
    deptId: string,
    data: { holiday_date: string; kind: "add" | "skip"; name?: string | null },
  ) => api.post(`/admin/departments/${deptId}/holidays`, data),
  deleteDepartmentHoliday: (
    deptId: string,
    holidayDate: string,
    kind: "add" | "skip",
  ) =>
    api.delete(`/admin/departments/${deptId}/holidays/${holidayDate}`, {
      params: { kind },
    }),
});

// ─── Web singleton (Next.js / browser) ──────────────────────────────────────

const WEB_BASE = process.env.NEXT_PUBLIC_API_URL || "/api/v1";

const webAdapter: TokenAdapter = {
  getBaseURL: () => WEB_BASE,
  getAccessToken: () => Cookies.get("access_token") ?? null,
  getRefreshToken: () => Cookies.get("refresh_token") ?? null,
  setTokens: (access, refresh, meta) => {
    Cookies.set("access_token", access, { expires: 1 / 24 });
    Cookies.set("refresh_token", refresh, { expires: 30 });
    // Persist the refreshed user + re-arm the proactive refresh timer.
    // The reactive (axios) refresh used to update only the cookies, leaving
    // authStore.accessExpiresAt null — so the proactive timer and the
    // visibility-refresh hook never fired and the session silently died on
    // the next 401. Broadcasting here lets the frontend re-arm both.
    if (typeof window !== "undefined") {
      if (meta?.user) {
        try {
          Cookies.set("user_id", (meta.user as { id: string }).id, {
            expires: 30,
          });
          localStorage.setItem("user", JSON.stringify(meta.user));
        } catch {
          // non-fatal: user payload missing id / storage unavailable
        }
      }
      window.dispatchEvent(
        new CustomEvent("auth:refreshed", {
          detail: { expiresIn: meta?.expiresIn },
        }),
      );
    }
  },
  clearTokens: () => {
    Cookies.remove("access_token");
    Cookies.remove("refresh_token");
    Cookies.remove("user_id");
    if (typeof window !== "undefined") {
      try {
        localStorage.removeItem("user");
      } catch {
        // storage unavailable — ignore
      }
      window.dispatchEvent(new CustomEvent("auth:logout"));
    }
  },
  onUnauthorized: () => {
    if (typeof window !== "undefined") {
      window.location.href = "/login?reason=expired";
    }
  },
};

export const createDistrictsApi = (api: AxiosInstance) => ({
  list: () => api.get("/districts/"),
});

// Telegram account linking (samaradorlik-47k). `init` issues a single-use
// deeplink; `status` is polled while the user completes the handshake in
// Telegram. Phone may be sent masked — the server normalizes to +998#########.
export const createTelegramApi = (api: AxiosInstance) => ({
  init: (phone: string) => api.post("/telegram/link/init", { phone }),
  status: () => api.get("/telegram/link/status"),
});

// Region analytics — Toshkent viloyati hududiy analitik platforma.
// All endpoints gated server-side by the `region:view` permission.
export const createRegionApi = (api: AxiosInstance) => ({
  meta: () => api.get("/region/meta"),
  overview: (tid: number) => api.get(`/region/overview/${tid}`),
  series: (territoryId: number, indicatorId: number, fc = 1) =>
    api.get("/region/series", {
      params: { territory_id: territoryId, indicator_id: indicatorId, fc },
    }),
  rank: (indicatorId: number, year = 2025) =>
    api.get("/region/rank", { params: { indicator_id: indicatorId, year } }),
  matrix: (indicatorId: number) =>
    api.get("/region/matrix", { params: { indicator_id: indicatorId } }),
  section: (territoryId: number, blockNum: number) =>
    api.get("/region/section", {
      params: { territory_id: territoryId, block_num: blockNum },
    }),
  quality: () => api.get("/region/quality"),
  grp: () => api.get("/region/grp"),
  narxOverview: () => api.get("/region/narx/overview"),
  narxProduct: (productId: number, fc = 1) =>
    api.get(`/region/narx/product/${productId}`, { params: { fc } }),
  aiQuery: (text: string) => api.post("/region/ai/query", { text }),
});

// Ovozli yordamchi (Yandex SpeechKit + YandexGPT). Kalitlar faqat serverda.
// Yuqoriga: xom LPCM 16-bit mono 16 kHz, application/octet-stream tanasi.
// Pastga: OggOpus (JSON ichida base64 yoki xom audio/ogg).
export const createVoiceApi = (api: AxiosInstance) => ({
  status: () => api.get("/voice/status"),
  ask: (pcm: ArrayBuffer, sr = 16000) =>
    api.post("/voice/ask", pcm, {
      params: { sr },
      headers: { "Content-Type": "application/octet-stream" },
    }),
  askText: (text: string) => api.post("/voice/ask-text", { text }),
  tts: (text: string) =>
    api.post("/voice/tts", { text }, { responseType: "arraybuffer" }),
  summary: () => api.get("/voice/summary"),
});

export const createInitiativesApi = (api: AxiosInstance) => ({
  list: (params?: Record<string, unknown>) =>
    api.get("/initiative/", { params }),
  get: (id: string) =>
    api.get(`/initiative/${id}`),
  create: (body: unknown) =>
    api.post("/initiative/", body),
  update: (id: string, body: unknown) =>
    api.patch(`/initiative/${id}`, body),
  remove: (id: string) =>
    api.delete(`/initiative/${id}`),

  // Status transitions
  submit: (id: string) =>
    api.post(`/initiative/${id}/submit`),
  decide: (id: string, body: { decision: "approved" | "rejected"; reason?: string | null }) =>
    api.post(`/initiative/${id}/decide`, body),
  share: (id: string, body: { department_ids?: string[]; user_ids?: string[] }) =>
    api.post(`/initiative/${id}/share`, body),

  // Files — per-type size limits enforced on the backend too
  // PDF ≤ 100 MB / image ≤ 20 MB / video ≤ 500 MB
  uploadFile: (
    id: string,
    formData: FormData,
    onProgress?: (pct: number) => void,
  ) =>
    api.post(`/initiative/${id}/files`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
      onUploadProgress: onProgress
        ? (e) => {
            if (e.total) onProgress(Math.round((e.loaded * 100) / e.total));
          }
        : undefined,
    }),
  downloadFile: (id: string, fileId: string) =>
    api.get(`/initiative/${id}/files/${fileId}`, { responseType: "blob" }),
  deleteFile: (id: string, fileId: string) =>
    api.delete(`/initiative/${id}/files/${fileId}`),

  // KPI for profile widget
  kpi: (userId: string) =>
    api.get(`/initiative/kpi/${userId}`),
});

export const createStartupsApi = (api: AxiosInstance) => ({
  list: (params?: Record<string, unknown>) =>
    api.get("/startups/", { params }),
  get: (id: string) =>
    api.get(`/startups/${id}`),
  create: (body: unknown) =>
    api.post("/startups/", body),
  update: (id: string, body: unknown) =>
    api.patch(`/startups/${id}`, body),
  remove: (id: string) =>
    api.delete(`/startups/${id}`),

  // Status
  setStatus: (id: string, body: unknown) =>
    api.post(`/startups/${id}/status`, body),
  getTimeline: (id: string) =>
    api.get(`/startups/${id}/status`),

  // Links
  addLink: (id: string, body: unknown) =>
    api.post(`/startups/${id}/links`, body),
  removeLink: (id: string, linkId: string) =>
    api.delete(`/startups/${id}/links/${linkId}`),

  // Files
  uploadFile: (
    id: string,
    formData: FormData,
    onProgress?: (pct: number) => void,
  ) =>
    api.post(`/startups/${id}/files`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
      onUploadProgress: onProgress
        ? (e) => {
            if (e.total) onProgress(Math.round((e.loaded * 100) / e.total));
          }
        : undefined,
    }),
  // Streams file bytes through the API; callers consume `data` as a Blob.
  downloadFile: (id: string, fileId: string) =>
    api.get(`/startups/${id}/files/${fileId}`, { responseType: "blob" }),
  removeFile: (id: string, fileId: string) =>
    api.delete(`/startups/${id}/files/${fileId}`),

  // Members
  addMember: (id: string, body: unknown) =>
    api.post(`/startups/${id}/members`, body),
  updateMember: (id: string, memberId: string, body: unknown) =>
    api.patch(`/startups/${id}/members/${memberId}`, body),
  removeMember: (id: string, memberId: string) =>
    api.delete(`/startups/${id}/members/${memberId}`),
});

export const api = createApiClient(webAdapter);
export const authApi = createAuthApi(api);
export const tasksApi = createTasksApi(api);

// projects-g8yb: system-wide task-history grants. Admin grants a user or
// role read access to the history of EVERY task. Per-task overrides
// (TaskHistoryGrantsDialog) remain a separate, narrower path.
export const adminTaskHistoryGrantsApi = {
  list: () => api.get("/admin/task-history-grants"),
  create: (data: { grantee_type: "user" | "role"; grantee_id: string }) =>
    api.post("/admin/task-history-grants", data),
  revoke: (grantId: string) =>
    api.delete(`/admin/task-history-grants/${grantId}`),
};
export const removalRequestsApi = createRemovalRequestsApi(api);
export const blockersApi = createBlockersApi(api);
export const problemsApi = createProblemsApi(api);
export const aiCommandCenterApi = createAiCommandCenterApi(api);
export const notificationsApi = createNotificationsApi(api);
export const devicesApi = createDevicesApi(api);
export const usersApi = createUsersApi(api);
export const departmentsApi = createDepartmentsApi(api);
export const taskSourcesApi = createTaskSourcesApi(api);
export const dataReportsApi = createDataReportsApi(api);
export const dashboardFilesApi = createDashboardFilesApi(api);
export const taskFlowApi = createTaskFlowApi(api);
export const savedViewsApi = createSavedViewsApi(api);
export const recurrencesApi = createRecurrencesApi(api);
export const calendarApi = createCalendarApi(api);
export const reportsApi = createReportsApi(api);
export const notificationPoliciesApi = createNotificationPoliciesApi(api);
export const notificationMonitoringApi = createNotificationMonitoringApi(api);
export const adminApi = createAdminApi(api);
export const adminUsersApi = createAdminUsersApi(api);
export const auditApi = createAuditApi(api);
export const districtsApi = createDistrictsApi(api);
export const telegramApi = createTelegramApi(api);
export const startupsApi = createStartupsApi(api);
export const regionApi = createRegionApi(api);
export const voiceApi = createVoiceApi(api);
export const initiativesApi = createInitiativesApi(api);
