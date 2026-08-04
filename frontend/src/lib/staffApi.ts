import { apiFetch } from "@/lib/apiClient";

const BASE = "/api/v1/staff";

export type StaffMember = {
  id: string;
  full_name: string;
  job_title: string | null;
  role: string;
  avatar_key: string | null;
  /** Stream-proxy path (/api/v1/users/{id}/avatar), null when no photo uploaded. */
  avatar_url: string | null;
  is_dept_head: boolean;
  reports: StaffMember[];
};

export type StaffDeptNode = {
  id: string;
  name: string;
  code: string | null;
  parent_id: string | null;
  member_count: number;
  heads: StaffMember[];
  children: StaffDeptNode[];
};

export type StaffTreeResponse = {
  scope: "all" | "department";
  roots: StaffDeptNode[];
};

export type ActivityDay = {
  day: string;
  score: number;
  count: number;
  breakdown: Record<string, number>;
};

export type ActivitySeries = {
  user_id: string | null;
  dept_id: string | null;
  date_from: string;
  date_to: string;
  days: ActivityDay[];
  total_score: number;
};

export type StaffRange = 30 | 90 | 365;

export type StaffRankedUser = {
  id: string;
  full_name: string;
  job_title: string | null;
  department_id: string | null;
  department_name: string | null;
  avatar_key: string | null;
  /** Stream-proxy path (/api/v1/users/{id}/avatar), null when no photo uploaded. */
  avatar_url: string | null;
  score: number;
  count: number;
  active_days: number;
  trend: number[];
};

export type StaffRankedDept = {
  id: string;
  name: string;
  code: string | null;
  member_count: number;
  score: number;
  avg_score: number;
  active_days: number;
  trend: number[];
};

export type StaffSummaryTotals = {
  total_staff: number;
  active_staff: number;
  inactive_staff: number;
  total_departments: number;
  total_score: number;
  total_actions: number;
  avg_score_per_staff: number;
};

export type StaffSummaryResponse = {
  scope: "all" | "department";
  date_from: string;
  date_to: string;
  totals: StaffSummaryTotals;
  top_users: StaffRankedUser[];
  low_users: StaffRankedUser[];
  top_departments: StaffRankedDept[];
  low_departments: StaffRankedDept[];
};

/** Tizimga kirmayotgan bitta xodim. `days_since === null` — umuman kirmagan. */
export type StaffInactiveLogin = {
  id: string;
  full_name: string;
  job_title: string | null;
  role: string;
  phone: string | null;
  department_id: string | null;
  department_name: string | null;
  avatar_key: string | null;
  /** Stream-proxy path (/api/v1/users/{id}/avatar), null when no photo uploaded. */
  avatar_url: string | null;
  last_login_at: string | null;
  days_since: number | null;
};

export type StaffInactiveLoginsResponse = {
  scope: "all" | "department";
  min_days: number;
  total: number;
  items: StaffInactiveLogin[];
};

async function jsonOrThrow<T>(res: Response, label: string): Promise<T> {
  if (!res.ok) {
    throw new Error(`${label}: ${res.status}`);
  }
  return (await res.json()) as T;
}

export async function fetchStaffTree(): Promise<StaffTreeResponse> {
  const res = await apiFetch(`${BASE}/tree`);
  return jsonOrThrow<StaffTreeResponse>(res, "fetchStaffTree");
}

export async function fetchActivity(userIds: string[], range: StaffRange): Promise<ActivitySeries[]> {
  if (userIds.length === 0) return [];
  const qs = userIds.map((id) => `user_ids=${encodeURIComponent(id)}`).join("&");
  const res = await apiFetch(`${BASE}/activity?${qs}&range=${range}`);
  return jsonOrThrow<ActivitySeries[]>(res, "fetchActivity");
}

export async function fetchRollup(deptId: string, range: StaffRange): Promise<ActivitySeries> {
  const res = await apiFetch(`${BASE}/activity/rollup?dept_id=${encodeURIComponent(deptId)}&range=${range}`);
  return jsonOrThrow<ActivitySeries>(res, "fetchRollup");
}

export async function fetchStaffSummary(
  range: StaffRange,
  limit = 5,
): Promise<StaffSummaryResponse> {
  const res = await apiFetch(`${BASE}/summary?range=${range}&limit=${limit}`);
  return jsonOrThrow<StaffSummaryResponse>(res, "fetchStaffSummary");
}

/**
 * Tizimga kirmayotgan xodimlar — eng uzoq jim turgani birinchi.
 *
 * `minDays = 0` chegara qo'ymaydi: ro'yxat baribir eng uzoq kirmagandan
 * boshlanadi, shuning uchun bo'lim bo'sh ko'rinib qolmaydi.
 */
export async function fetchInactiveLogins(
  limit = 50,
  minDays = 0,
): Promise<StaffInactiveLoginsResponse> {
  const res = await apiFetch(`${BASE}/inactive-logins?limit=${limit}&min_days=${minDays}`);
  return jsonOrThrow<StaffInactiveLoginsResponse>(res, "fetchInactiveLogins");
}

export async function assignManager(userId: string, managerId: string | null): Promise<void> {
  const res = await apiFetch(`${BASE}/users/${userId}/manager`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ manager_id: managerId }),
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error(detail?.detail ?? `assignManager: ${res.status}`);
  }
}

/** Bitta xodimning topshiriq holati — `Xodimlar nazorati` daraxtida. */
export interface MemberTaskStats {
  user_id: string;
  total: number;
  completed: number;
  open: number;
  in_progress: number;
  in_review: number;
  overdue: number;
}

/**
 * Daraxtdagi BARCHA xodimning statistikasi bitta so'rovda.
 *
 * Har bir qator uchun alohida so'rov yuborilsa, 40 xodimli bo'lim 40 ta
 * so'rov qilardi — shuning uchun id lar to'plami bilan bitta chaqiruv.
 */
export async function fetchMemberTaskStats(
  userIds: string[],
): Promise<Record<string, MemberTaskStats>> {
  if (userIds.length === 0) return {};
  const res = await apiFetch(
    `/api/v1/staff/task-stats?user_ids=${encodeURIComponent(userIds.join(","))}`,
  );
  if (!res.ok) return {};
  const body = (await res.json()) as { items?: MemberTaskStats[] };
  const map: Record<string, MemberTaskStats> = {};
  for (const it of body.items ?? []) map[it.user_id] = it;
  return map;
}
