import { apiFetch } from "@/lib/apiClient";

export type OrgEmployee = {
  id: string;
  full_name: string;
  role: string;
  level: number;
  score: number;
  is_head: boolean;
  in_progress_count: number;
};

export type OrgDeptNode = {
  id: string;
  name: string;
  code: string | null;
  parent_id: string | null;
  head_id: string | null;
  member_count: number;
  members: OrgEmployee[];
  children: OrgDeptNode[];
};

export type OrgTreeResponse = {
  scope: "all" | "department";
  roots: OrgDeptNode[];
};

async function jsonOrThrow<T>(res: Response, label: string): Promise<T> {
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`${label} failed: ${res.status}${body ? ` — ${body}` : ""}`);
  }
  return res.json();
}

export async function fetchOrgTree(): Promise<OrgTreeResponse> {
  return jsonOrThrow(await apiFetch("/api/v1/org-tree"), "org-tree fetch");
}

// GET /v1/users/{id}/profile → UserProfileOut (read-only ko'rish uchun).
export type UserProfile = {
  id: string;
  username: string;
  email: string;
  phone: string | null;
  full_name: string;
  role: string;
  score: number;
  level: number;
  avatar_url: string | null;
  age: number | null;
  gender: string | null;
  telegram: string | null;
  address_line: string | null;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
  total_tasks_done: number;
  total_tasks_overdue: number;
  total_blockers_created: number;
  avg_completion_hours: number;
};

export async function fetchUserProfile(id: string): Promise<UserProfile> {
  return jsonOrThrow(await apiFetch(`/api/v1/users/${id}/profile`), "profile fetch");
}
