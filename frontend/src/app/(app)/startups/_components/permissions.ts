/**
 * Frontend permission helpers for the Startup module.
 * Mirrors backend service.can_* logic — UX-only, backend still enforces 403.
 *
 * Startups are a flat global list — no department scoping.
 */
import type { Startup, StartupMember } from "@hokimiyat/shared/types";
import type { User } from "@hokimiyat/shared/types";

export function canEditStartup(user: User | null, startup: Startup): boolean {
  if (!user) return false;
  if (user.role === "super_admin" || user.role === "rahbar") return true;
  if (user.role === "bolim_boshlighi") return true;
  if (startup.created_by === user.id) return true;
  return false;
}

export function canDeleteStartup(user: User | null, startup: Startup): boolean {
  if (!user) return false;
  if (
    user.role === "super_admin" ||
    user.role === "rahbar" ||
    user.role === "bolim_boshlighi"
  )
    return true;
  if (startup.created_by === user.id) return true;
  return false;
}

export function canManageStartupMembers(
  user: User | null,
  startup: Startup,
): boolean {
  if (!user) return false;
  if (
    user.role === "super_admin" ||
    user.role === "rahbar" ||
    user.role === "bolim_boshlighi"
  )
    return true;
  if (startup.created_by === user.id) return true;
  return false;
}
