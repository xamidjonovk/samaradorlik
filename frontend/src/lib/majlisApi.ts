/**
 * majlisApi — Majlislar bo'limining mijozi.
 *
 * Transport: mavjud `apiFetch` (401 refresh shu yerda hal qilinadi). Yangi auth
 * mantiqi yozilmadi. `shared/` paketiga ham tegilmadi — u mobil ilova bilan
 * baham ko'riladi, bu bo'lim esa hozircha faqat vebda.
 *
 * VAQT SHARTNOMASI: server UTC qaytaradi (`starts_at` — ISO, `Z` bilan).
 * Ko'rsatish va kiritish Asia/Tashkent da. Yaratishda serverга «mahalliy
 * devor vaqti» yuboriladi (`YYYY-MM-DDTHH:mm`, mintaqa qo'shimchasisiz) —
 * brauzer soati noto'g'ri sozlangan bo'lsa ham majlis vaqti siljimasin.
 */

import Cookies from "js-cookie";

import { apiFetch, refreshAccessToken } from "./apiClient";

const BASE = "/api/v1/majlis";

export type MajlisStatus = "scheduled" | "cancelled";

export type NoticeStatus =
  | "sent"
  | "not_linked"
  | "quiet_hours"
  | "user_muted"
  | "policy_disabled"
  | "not_configured"
  | "failed";

export interface MajlisParticipant {
  user_id: string;
  full_name: string;
  department_id: string | null;
  job_title: string | null;
  telegram_linked: boolean;
  notice_status: NoticeStatus | null;
  notice_sent_at: string | null;
  reminder_sent_at: string | null;
}

export interface MajlisFile {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
}

export interface MajlisListItem {
  id: string;
  title: string;
  location: string | null;
  starts_at: string; // ISO, UTC
  duration_minutes: number;
  status: MajlisStatus;
  creator_id: string;
  creator_name: string | null;
  participant_count: number;
  file_count: number;
  /** Tugagan yoki bekor qilingan. Serverda hisoblanadi, brauzer soatiga bog'liq emas. */
  closed: boolean;
}

export interface Majlis {
  id: string;
  title: string;
  description: string | null;
  location: string | null;
  starts_at: string; // ISO, UTC
  duration_minutes: number;
  status: MajlisStatus;
  skip_reminder: boolean;
  creator_id: string;
  creator_name: string | null;
  created_at: string;
  cancelled_at: string | null;
  participants: MajlisParticipant[];
  files: MajlisFile[];
  can_manage: boolean;
}

export interface MajlisPage {
  total: number;
  page: number;
  page_size: number;
  items: MajlisListItem[];
}

export interface DayCount {
  day: string; // YYYY-MM-DD, Asia/Tashkent
  /** Kutilayotgan majlislar — kalendarda qizil. */
  count: number;
  /** Tugagan yoki bekor qilinganlari — kalendarda yashil. */
  closed_count: number;
}

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = "";
    try {
      const body = (await res.json()) as { detail?: unknown };
      detail = typeof body?.detail === "string" ? body.detail : "";
    } catch {
      /* javob JSON emas — bo'sh matn bilan davom etamiz */
    }
    throw new Error(detail || `HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}

export async function listMonth(
  year: number,
  month: number,
): Promise<DayCount[]> {
  return json<DayCount[]>(
    await apiFetch(`${BASE}/month?year=${year}&month=${month}`),
  );
}

export async function listDay(day: string): Promise<MajlisListItem[]> {
  return json<MajlisListItem[]>(
    await apiFetch(`${BASE}/day?date=${encodeURIComponent(day)}`),
  );
}

/** O'zi yaratgan majlislar. `closed=true` — yopilganlari. */
export async function listMine(
  page = 1,
  pageSize = 20,
  closed = false,
): Promise<MajlisPage> {
  return json<MajlisPage>(
    await apiFetch(
      `${BASE}/mine?page=${page}&page_size=${pageSize}&closed=${closed}`,
    ),
  );
}

/** Yopilgan majlislar — tugagan yoki bekor qilingan, yangisidan boshlab. */
export async function listHistory(page = 1, pageSize = 20): Promise<MajlisPage> {
  return json<MajlisPage>(
    await apiFetch(`${BASE}/history?page=${page}&page_size=${pageSize}`),
  );
}

export async function getMajlis(id: string): Promise<Majlis> {
  return json<Majlis>(await apiFetch(`${BASE}/${id}`));
}

export async function getTodayCount(): Promise<number> {
  const res = await apiFetch(`${BASE}/today-count`);
  if (!res.ok) return 0;
  const body = (await res.json()) as { count?: number };
  return body?.count ?? 0;
}

export interface CreateInput {
  title: string;
  description?: string | null;
  location?: string | null;
  /** `YYYY-MM-DDTHH:mm` — Asia/Tashkent devor vaqti, mintaqa qo'shimchasisiz. */
  startsAtLocal: string;
  durationMinutes?: number;
  participantIds: string[];
  files: File[];
}

/**
 * Yaratish. Yuklash foizi `onProgress` orqali beriladi, shuning uchun
 * `fetch` emas `XMLHttpRequest` — `fetch` da yuklash progressi yo'q.
 * 401 holati bo'lsa `apiFetch` qayta urinishi uchun bir marta refresh
 * qilinadi va so'rov takrorlanadi.
 */
export function createMajlis(
  input: CreateInput,
  onProgress?: (percent: number) => void,
): Promise<Majlis> {
  const form = new FormData();
  form.append("title", input.title);
  form.append("starts_at_local", input.startsAtLocal);
  if (input.description) form.append("description", input.description);
  if (input.location) form.append("location", input.location);
  form.append("duration_minutes", String(input.durationMinutes ?? 60));
  form.append("participant_ids", JSON.stringify(input.participantIds));
  for (const f of input.files) form.append("files", f, f.name);

  return uploadWithProgress<Majlis>("POST", BASE, form, onProgress);
}

export async function updateMajlis(
  id: string,
  patch: {
    title?: string;
    description?: string | null;
    location?: string | null;
    starts_at_local?: string;
    duration_minutes?: number;
    participant_ids?: string[];
    file_ids_to_remove?: string[];
  },
): Promise<Majlis> {
  return json<Majlis>(
    await apiFetch(`${BASE}/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }),
  );
}

export async function cancelMajlis(id: string): Promise<Majlis> {
  return json<Majlis>(await apiFetch(`${BASE}/${id}/cancel`, { method: "POST" }));
}

export function fileUrl(majlisId: string, fileId: string): string {
  return `${BASE}/${majlisId}/files/${fileId}`;
}

// ---------------------------------------------------------------------------
// Yuklash foizi bilan
// ---------------------------------------------------------------------------

function uploadWithProgress<T>(
  method: string,
  url: string,
  body: FormData,
  onProgress?: (percent: number) => void,
): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const send = (token: string | undefined, allowRetry: boolean) => {
      const xhr = new XMLHttpRequest();
      xhr.open(method, url, true);
      xhr.withCredentials = true;
      if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);

      if (onProgress && xhr.upload) {
        xhr.upload.onprogress = (e) => {
          if (e.lengthComputable) {
            onProgress(Math.round((e.loaded / e.total) * 100));
          }
        };
      }

      xhr.onload = () => {
        if (xhr.status === 401 && allowRetry) {
          void refreshAccessToken()
            .then((fresh) => send(fresh, false))
            .catch(() => reject(new Error("Sessiya tugadi")));
          return;
        }
        if (xhr.status >= 200 && xhr.status < 300) {
          try {
            resolve(JSON.parse(xhr.responseText) as T);
          } catch {
            reject(new Error("Javobni o'qib bo'lmadi"));
          }
          return;
        }
        let detail = "";
        try {
          const parsed = JSON.parse(xhr.responseText) as { detail?: unknown };
          if (typeof parsed?.detail === "string") detail = parsed.detail;
        } catch {
          /* javob JSON emas */
        }
        reject(new Error(detail || `HTTP ${xhr.status}`));
      };
      xhr.onerror = () => reject(new Error("Tarmoq xatosi"));
      xhr.send(body);
    };

    send(Cookies.get("access_token"), true);
  });
}
