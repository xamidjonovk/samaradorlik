/**
 * permissionsApi — thin REST client for /v1/me/permissions and admin permission endpoints.
 */
import { apiFetch } from "./apiClient";

const BASE = "/api/v1";

// ---------------------------------------------------------------------------
// /me/permissions
// ---------------------------------------------------------------------------

export interface MePermissionsResponse {
  permissions: string[];
}

export async function fetchMePermissions(): Promise<MePermissionsResponse> {
  const res = await apiFetch(`${BASE}/me/permissions`, {
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch permissions: ${res.status}`);
  }
  return res.json() as Promise<MePermissionsResponse>;
}

// ---------------------------------------------------------------------------
// Admin: permission catalog
// ---------------------------------------------------------------------------

export interface PermissionEntry {
  key: string;
  category: string;
  label_uz: string;
  label_ru: string;
  label_en: string;
  description: string | null;
  is_system: boolean;
}

export async function fetchPermissionCatalog(): Promise<PermissionEntry[]> {
  const res = await apiFetch(`${BASE}/admin/permissions`, {
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) throw new Error(`${res.status}`);
  return res.json() as Promise<PermissionEntry[]>;
}

// ---------------------------------------------------------------------------
// Admin: role matrix
// ---------------------------------------------------------------------------

export interface RoleMatrixResponse {
  roles: Record<string, string[]>;
}

export async function fetchRoleMatrix(): Promise<RoleMatrixResponse> {
  const res = await apiFetch(`${BASE}/admin/permissions/roles`, {
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) throw new Error(`${res.status}`);
  return res.json() as Promise<RoleMatrixResponse>;
}

export async function updateRolePermissions(role: string, keys: string[]): Promise<void> {
  const res = await apiFetch(`${BASE}/admin/permissions/roles/${role}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ keys }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error((err as { detail: string }).detail || res.statusText);
  }
}

// ---------------------------------------------------------------------------
// Admin: user overrides
// ---------------------------------------------------------------------------

export interface UserOverride {
  key: string;
  allow: boolean;
  reason?: string;
}

export interface UserPermissionDetail {
  role_defaults: string[];
  overrides: UserOverride[];
  effective: string[];
}

export async function fetchUserPermissions(userId: string): Promise<UserPermissionDetail> {
  const res = await apiFetch(`${BASE}/admin/permissions/users/${userId}`, {
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) throw new Error(`${res.status}`);
  return res.json() as Promise<UserPermissionDetail>;
}

export async function updateUserOverrides(userId: string, overrides: UserOverride[]): Promise<void> {
  const res = await apiFetch(`${BASE}/admin/permissions/users/${userId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ overrides }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error((err as { detail: string }).detail || res.statusText);
  }
}
