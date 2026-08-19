/**
 * assistantApi — AI topshiriq assistenti mijozi.
 *
 * Transport: mavjud `apiFetch` (401 refresh shu yerda hal qilinadi). Yangi
 * auth mantiqi yozilmagan.
 */

import { apiFetch } from "./apiClient";

const BASE = "/api/v1/assistant";

export type DraftState = "new" | "analyzing" | "editing" | "routed" | "failed";
export type SubmissionModality = "voice" | "text" | "file" | "mixed";

export interface SubmissionFile {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  created_at: string;
  url: string | null;
}

export interface Submission {
  id: string;
  creator_id: string;
  creator_name: string | null;
  modality: SubmissionModality;
  text_input: string | null;
  transcript: string | null;
  audio_mime: string | null;
  audio_bytes: number | null;
  audio_url: string | null;
  status: string;
  error_message: string | null;
  created_at: string;
  files: SubmissionFile[];
  draft_id: string | null;
}

export interface DraftAssignee {
  id: string;
  full_name: string;
}

export interface Draft {
  id: string;
  submission_id: string;
  title: string | null;
  description: string | null;
  suggested_assignee_ids: string[];
  suggested_assignees: DraftAssignee[];
  deadline: string | null;
  priority: string;
  state: DraftState;
  error_message: string | null;
  ai_fields: Record<string, unknown> | null;
  version: number;
  reviewed_by: string | null;
  routed_task_id: string | null;
  created_at: string;
  updated_at: string;
  submission: Submission | null;
}

export interface DraftEvent {
  id: string;
  actor_id: string | null;
  actor_name: string | null;
  from_state: string | null;
  to_state: string;
  note: string | null;
  created_at: string;
}

/**
 * Server javobidagi xato matnini foydalanuvchi tiliga o'giradi.
 *
 * Ruxsat va tarmoq xatolari uchun backendning ichki (inglizcha) matni hech
 * qachon ekranga chiqmaydi — interfeys butunlay o'zbekcha bo'lishi shart.
 */
async function detail(res: Response, fallback: string): Promise<string> {
  if (res.status === 401) return "Sessiya tugagan. Qaytadan kiring.";
  if (res.status === 403) return "Bu bo'lim uchun ruxsatingiz yo'q.";
  if (res.status === 413) return "Yuborish hajmi juda katta.";
  try {
    const body = (await res.json()) as { detail?: string };
    // Backend o'zbekcha matn qaytarsa — o'shani ko'rsatamiz; lotin bo'lmagan
    // yoki inglizcha texnik matn bo'lsa, umumiy tushuntirish beriladi.
    if (body?.detail && !/^[A-Za-z .:_]+$/.test(body.detail)) return body.detail;
  } catch {
    // JSON emas — umumiy matn qaytadi
  }
  return fallback;
}

export interface SubmitInput {
  text?: string;
  transcript?: string;
  audio?: Blob | null;
  files?: File[];
  sourceId?: string | null;
}

export interface QuickVoiceTaskResult {
  id: string;
  status: "created";
  analysis_status: "queued" | "queue_failed" | "not_required";
}

/** Tanlangan mazmun va ijrochilar bilan AI natijasini kutmay topshiriq yaratadi. */
export async function submitQuickVoiceTask(
  input: SubmitInput,
  assigneeIds: string[],
): Promise<QuickVoiceTaskResult> {
  const form = new FormData();
  if (input.audio) form.append("file", input.audio, "ovozli-topshiriq.webm");
  if (input.text) form.append("text", input.text);
  for (const file of input.files ?? []) form.append("files", file, file.name);
  if (input.sourceId) form.append("source_id", input.sourceId);
  for (const id of assigneeIds) form.append("assignee_ids", id);
  const res = await apiFetch("/api/v1/tasks/quick-voice", {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    throw new Error(await detail(res, "Tezkor topshiriqni yuborib bo'lmadi"));
  }
  return (await res.json()) as QuickVoiceTaskResult;
}

export async function submitAssistant(input: SubmitInput): Promise<Draft> {
  const form = new FormData();
  if (input.text) form.append("text", input.text);
  if (input.transcript) form.append("transcript", input.transcript);
  if (input.audio) form.append("audio", input.audio, "ovoz.webm");
  for (const f of input.files ?? []) form.append("files", f, f.name);
  if (input.sourceId) form.append("source_id", input.sourceId);

  // Content-Type qo'yilmaydi — brauzer boundary bilan o'zi qo'yadi.
  const res = await apiFetch(`${BASE}/submissions`, { method: "POST", body: form });
  if (!res.ok) {
    throw new Error(await detail(res, "Yuborib bo'lmadi"));
  }
  return (await res.json()) as Draft;
}

/**
 * `submitAssistant` bilan bir xil, lekin yuklash foizini ham beradi.
 *
 * Nega `XMLHttpRequest`: `fetch` da yuklash jarayonini o'lchash imkoni yo'q
 * (`ReadableStream` bilan yuborish brauzerlarda hali cheklangan). XHR da esa
 * `upload.onprogress` bor.
 *
 * HALOL CHEKLOV: foiz BUTUN yuborish uchun, har bir fayl uchun alohida emas.
 * Ovoz, matn va fayllar bitta `multipart/form-data` so'rovida ketadi — server
 * shunday qurilgan va uni fayl-fayl qilib bo'lish endpoint kontraktini
 * o'zgartirishni talab qiladi. Bitta umumiy indikator halolroq: u chindan ham
 * nima yuborilayotganini ko'rsatadi.
 *
 * `submitAssistant` o'chirilmadi — boshqa chaqiruvchilar buzilmasin.
 */
export function submitAssistantWithProgress(
  input: SubmitInput,
  onProgress: (percent: number) => void,
): Promise<Draft> {
  const form = new FormData();
  if (input.text) form.append("text", input.text);
  if (input.transcript) form.append("transcript", input.transcript);
  if (input.audio) form.append("audio", input.audio, "ovoz.webm");
  for (const f of input.files ?? []) form.append("files", f, f.name);
  if (input.sourceId) form.append("source_id", input.sourceId);

  return new Promise<Draft>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${BASE}/submissions`);
    xhr.withCredentials = true;
    // `apiFetch` tokenni cookie orqali yuboradi; XHR da ham bir xil manba.
    const token = readAccessToken();
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);

    xhr.upload.onprogress = (e) => {
      if (!e.lengthComputable) return;
      onProgress(Math.min(99, Math.round((e.loaded / e.total) * 100)));
    };
    xhr.onload = () => {
      onProgress(100);
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as Draft);
        } catch {
          reject(new Error("Server javobini o'qib bo'lmadi"));
        }
        return;
      }
      if (xhr.status === 401) return reject(new Error("Sessiya tugagan. Qaytadan kiring."));
      if (xhr.status === 403) return reject(new Error("Bu bo'lim uchun ruxsatingiz yo'q."));
      if (xhr.status === 413) return reject(new Error("Yuborish hajmi juda katta."));
      try {
        const body = JSON.parse(xhr.responseText) as { detail?: string };
        if (body?.detail && !/^[A-Za-z .:_]+$/.test(body.detail)) {
          return reject(new Error(body.detail));
        }
      } catch {
        /* JSON emas */
      }
      reject(new Error("Yuborib bo'lmadi"));
    };
    xhr.onerror = () => reject(new Error("Tarmoq xatosi. Qaytadan urinib ko'ring."));
    xhr.send(form);
  });
}

function readAccessToken(): string | null {
  if (typeof document === "undefined") return null;
  const m = document.cookie.match(/(?:^|;\s*)access_token=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : null;
}

export async function listDrafts(state?: DraftState): Promise<{ total: number; items: Draft[] }> {
  const qs = state ? `?state=${state}` : "";
  const res = await apiFetch(`${BASE}/drafts${qs}`);
  if (!res.ok) throw new Error(await detail(res, "Qoralamalarni yuklab bo'lmadi"));
  return res.json();
}

export async function getDraft(id: string): Promise<Draft> {
  const res = await apiFetch(`${BASE}/drafts/${id}`);
  if (!res.ok) throw new Error(await detail(res, "Qoralamani yuklab bo'lmadi"));
  return res.json();
}

export async function updateDraft(
  id: string,
  body: Record<string, unknown>,
): Promise<Draft> {
  const res = await apiFetch(`${BASE}/drafts/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await detail(res, "Saqlab bo'lmadi"));
  return res.json();
}

export async function routeDraft(
  id: string,
  body: Record<string, unknown>,
): Promise<Draft> {
  const res = await apiFetch(`${BASE}/drafts/${id}/route`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await detail(res, "Yo'naltirib bo'lmadi"));
  return res.json();
}

export async function failDraft(
  id: string,
  body: { version: number; note: string },
): Promise<Draft> {
  const res = await apiFetch(`${BASE}/drafts/${id}/fail`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await detail(res, "Bajarib bo'lmadi"));
  return res.json();
}

export async function retryDraft(id: string): Promise<Draft> {
  const res = await apiFetch(`${BASE}/drafts/${id}/retry`, { method: "POST" });
  if (!res.ok) throw new Error(await detail(res, "Qayta tahlil qilib bo'lmadi"));
  return res.json();
}

export async function listSubmissions(): Promise<{ total: number; items: Submission[] }> {
  const res = await apiFetch(`${BASE}/submissions`);
  if (!res.ok) throw new Error(await detail(res, "Tarixni yuklab bo'lmadi"));
  return res.json();
}

export async function getSubmission(id: string): Promise<Submission> {
  const res = await apiFetch(`${BASE}/submissions/${id}`);
  if (!res.ok) throw new Error(await detail(res, "Yozuvni yuklab bo'lmadi"));
  return res.json();
}

export async function listDraftEvents(id: string): Promise<DraftEvent[]> {
  const res = await apiFetch(`${BASE}/drafts/${id}/events`);
  if (!res.ok) throw new Error(await detail(res, "Harakatlar tarixini yuklab bo'lmadi"));
  return res.json();
}

// ─── Bitta murojaat, bir nechta topshiriq ───────────────────────────────────
//
// Yuqoridagi funksiyalar tegilmadi — eski `Draft` shakli o'z holicha ishlaydi.
// Quyidagilar yangi guruh ko'rinishi uchun.

export type DraftTaskState = "editing" | "routed" | "deleted";

export interface DraftTask {
  id: string;
  draft_id: string;
  position: number;
  title: string | null;
  description: string | null;
  assignee_ids: string[];
  assignees: DraftAssignee[];
  deadline: string | null;
  priority: string;
  state: DraftTaskState;
  ai_fields: Record<string, unknown> | null;
  version: number;
  routed_task_id: string | null;
  created_at: string;
  updated_at: string;
  synthetic: boolean;
  /** Ijrochini AI taklif qildimi (`true`) yoki xodim tanladimi (`false`). */
  suggested_by_ai: boolean;
  /** Rahbar ijrochini qanday atagan — aniqlanmaganda xodimga ko'rsatiladi. */
  ai_mention: string | null;
  ai_confidence: string | null;
  routed_at: string | null;
  routed_by: string | null;
  routed_by_name: string | null;
}

export interface DraftGroup {
  draft_id: string;
  submission_id: string;
  state: DraftState;
  error_message: string | null;
  version: number;
  created_at: string;
  updated_at: string;
  submission: Submission | null;
  tasks: DraftTask[];
  /** Tahlil tugadi, lekin birorta topshiriq ajratilmadi. */
  no_tasks: boolean;
  /** Tahlil topshiriq topgan, lekin xodim hammasini o'chirgan. */
  all_deleted: boolean;
  /** So'ralgan bucketdan qat'i nazar — guruhdagi jami holat. */
  pending_count: number;
  routed_count: number;
}

/** Qaysi qatorlar kerak: hammasi, hali navbatdagilar, yoki yo'naltirilganlar. */
export type DraftBucket = "all" | "pending" | "routed";

export interface DraftGroupList {
  total: number;
  items: DraftGroup[];
  /** Kun sahifa chegarasidan oshdi — jimgina kesilmadi, aytiladi. */
  truncated: boolean;
}

export interface DayCount {
  day: string; // YYYY-MM-DD
  total: number;
  pending: number;
}

/**
 * Bir kunlik murojaatlar.
 *
 * Kun chegarasi brauzerda hisoblanadi va aniq ISO instant sifatida
 * yuboriladi: serverda vaqt zonasi siyosati yo'q, shuning uchun ekranda
 * ko'rinadigan kun bilan server filtri hech qachon bir-biriga zid kelmaydi.
 */
export async function listDraftGroups(
  from?: Date,
  to?: Date,
  bucket: DraftBucket = "all",
): Promise<DraftGroupList> {
  const qs = from && to
    ? `?from=${encodeURIComponent(from.toISOString())}&to=${encodeURIComponent(to.toISOString())}&bucket=${bucket}`
    : `?bucket=${bucket}`;
  const res = await apiFetch(`${BASE}/draft-groups${qs}`);
  if (!res.ok) throw new Error(await detail(res, "Kunlik ro'yxatni yuklab bo'lmadi"));
  return res.json();
}

export async function listDayCounts(from: Date, to: Date): Promise<DayCount[]> {
  // `getTimezoneOffset` g'arbdan sharqqa manfiy — serverga qo'shiladigan
  // siljish sifatida beriladi, shuning uchun belgisi teskari.
  const offsetMinutes = -new Date().getTimezoneOffset();
  const qs =
    `?from=${encodeURIComponent(from.toISOString())}` +
    `&to=${encodeURIComponent(to.toISOString())}` +
    `&offset_minutes=${offsetMinutes}`;
  const res = await apiFetch(`${BASE}/draft-day-counts${qs}`);
  if (!res.ok) throw new Error(await detail(res, "Kunlik sanoqni yuklab bo'lmadi"));
  return res.json();
}

export async function getPendingCount(): Promise<number> {
  const res = await apiFetch(`${BASE}/draft-pending-count`);
  if (!res.ok) throw new Error(await detail(res, "Sanoqni yuklab bo'lmadi"));
  const body = (await res.json()) as { count?: number };
  return body?.count ?? 0;
}

export async function updateDraftTask(
  draftId: string,
  taskId: string,
  body: Record<string, unknown>,
): Promise<DraftTask> {
  const res = await apiFetch(`${BASE}/drafts/${draftId}/tasks/${taskId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await detail(res, "Saqlab bo'lmadi"));
  return res.json();
}

export async function deleteDraftTask(
  draftId: string,
  taskId: string,
): Promise<DraftGroup> {
  const res = await apiFetch(`${BASE}/drafts/${draftId}/tasks/${taskId}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new Error(await detail(res, "O'chirib bo'lmadi"));
  return res.json();
}

export async function createDraftTask(
  draftId: string,
  body: Record<string, unknown>,
): Promise<DraftTask> {
  const res = await apiFetch(`${BASE}/drafts/${draftId}/tasks`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await detail(res, "Qo'shib bo'lmadi"));
  return res.json();
}

export async function routeDraftTask(
  draftId: string,
  taskId: string,
  body: Record<string, unknown>,
): Promise<DraftGroup> {
  const res = await apiFetch(`${BASE}/drafts/${draftId}/tasks/${taskId}/route`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await detail(res, "Yo'naltirib bo'lmadi"));
  return res.json();
}

export interface RouteAllResult {
  task_id: string;
  ok: boolean;
  error: string | null;
}

export async function routeAllDraftTasks(
  draftId: string,
  items: {
    task_id: string;
    version: number;
    assignee_ids: string[];
    // Ko'rib chiquvchining saqlanmagan tahrirlari — server ularni avval
    // qatorga yozadi, keyin topshiriq yaratadi (saqlab-keyin-yuborish).
    title?: string | null;
    description?: string | null;
    priority?: string;
    deadline?: string | null;
  }[],
): Promise<RouteAllResult[]> {
  const res = await apiFetch(`${BASE}/drafts/${draftId}/route-all`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ items }),
  });
  if (!res.ok) throw new Error(await detail(res, "Yo'naltirib bo'lmadi"));
  return res.json();
}
