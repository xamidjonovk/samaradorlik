/**
 * Frontend permission helpers for the Startup module.
 * Mirrors backend service.can_* logic — UX-only, backend still enforces 403.
 *
 * Startups are pure records, decoupled from users/departments.
 * Permission rules:
 *   write: super_admin / rahbar / bolim_boshlighi
 *   read:  any authenticated user
 */
import type { Startup } from "@hokimiyat/shared/types";
import type { User } from "@hokimiyat/shared/types";

export function canCreateStartup(user: User | null): boolean {
  if (!user) return false;
  return (
    user.role === "super_admin" ||
    user.role === "rahbar" ||
    user.role === "bolim_boshlighi"
  );
}

export function canEditStartup(user: User | null, startup: Startup): boolean {
  void startup; // no creator-ownership check — startup has no created_by
  if (!user) return false;
  return (
    user.role === "super_admin" ||
    user.role === "rahbar" ||
    user.role === "bolim_boshlighi"
  );
}

export function canDeleteStartup(user: User | null, startup: Startup): boolean {
  void startup;
  if (!user) return false;
  return (
    user.role === "super_admin" ||
    user.role === "rahbar" ||
    user.role === "bolim_boshlighi"
  );
}

export function canManageStartupMembers(
  user: User | null,
  startup: Startup,
): boolean {
  void startup;
  if (!user) return false;
  return (
    user.role === "super_admin" ||
    user.role === "rahbar" ||
    user.role === "bolim_boshlighi"
  );
}
