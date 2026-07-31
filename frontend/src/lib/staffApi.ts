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
