/**
 * Frontend permission helpers for the Startup module.
 * Mirrors backend service.can_* logic — UX-only, backend still enforces auth.
 *
 * Startups are pure records, decoupled from users/departments.
 * Any authenticated user may read AND write.
 */
import type { Startup } from "@hokimiyat/shared/types";
import type { User } from "@hokimiyat/shared/types";

export function canCreateStartup(user: User | null): boolean {
  return !!user;
}

export function canEditStartup(user: User | null, startup: Startup): boolean {
  void startup;
  return !!user;
}

export function canDeleteStartup(user: User | null, startup: Startup): boolean {
  void startup;
  return !!user;
}

export function canManageStartupMembers(
  user: User | null,
  startup: Startup,
): boolean {
  void startup;
  return !!user;
}
