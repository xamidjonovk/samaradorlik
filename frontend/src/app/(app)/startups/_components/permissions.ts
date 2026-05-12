/**
 * Frontend permission helpers for the Startup module.
 * Mirrors backend service.can_* logic — UX-only, backend still enforces 403.
 */
import type { Startup, StartupMember } from "@hokimiyat/shared/types";
import type { User } from "@hokimiyat/shared/types";

export function canEditStartup(user: User | null, startup: Startup): boolean {
  if (!user) return false;
  if (user.role === "super_admin" || user.role === "rahbar") return true;
  if (
    user.role === "bolim_boshlighi" &&
    startup.department_id &&
    startup.department_id === (user as User & { department_id?: string }).department_id
  )
    return true;
  if (user.role === "xodim") {
    return startup.members.some((m: StartupMember) => m.user_id === user.id);
  }
  return false;
}

export function canDeleteStartup(user: User | null, startup: Startup): boolean {
  if (!user) return false;
  if (user.role === "super_admin" || user.role === "rahbar") return true;
  if (
    user.role === "bolim_boshlighi" &&
    startup.department_id &&
    startup.department_id === (user as User & { department_id?: string }).department_id
  )
    return true;
  return false;
}

export function canManageStartupMembers(
  user: User | null,
  startup: Startup,
): boolean {
  if (!user) return false;
  if (user.role === "super_admin" || user.role === "rahbar") return true;
  if (
    user.role === "bolim_boshlighi" &&
    startup.department_id &&
    startup.department_id === (user as User & { department_id?: string }).department_id
  )
    return true;
  return false;
}
