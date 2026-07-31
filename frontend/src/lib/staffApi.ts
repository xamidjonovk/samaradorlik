import { apiFetch } from "@/lib/apiClient";

const BASE = "/api/v1/staff";

export type StaffMember = {
  id: string;
  full_name: string;
  job_title: string | null;
  role: string;
  avatar_key: string | null;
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
