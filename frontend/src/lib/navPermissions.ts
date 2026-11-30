/**
 * Navigation permission keys — frontend mirror of
 * `backend/app/domains/permissions/nav.py`.
 *
 * NAV_ORDER must stay in the same order as the sidebar in
 * `src/app/(app)/layout.tsx`, because the login redirect sends the user to the
 * first module they are permitted to see.
 */

export const NAV_PREFIX = "nav:";

/** `"kanban"` -> `"nav:kanban"` */
export function navKey(module: string): string {
  return `${NAV_PREFIX}${module}`;
}

/** Sidebar modules in sidebar order: [permission key, href]. */
export const NAV_ORDER: ReadonlyArray<readonly [string, string]> = [
  [navKey("dashboard"), "/dashboard"],
  [navKey("problems"), "/problems"],
  [navKey("ai_hokimlik"), "/ai-hokimlik"],
  [navKey("kanban"), "/kanban"],
  [navKey("tasks"), "/tasks"],
  [navKey("calendar"), "/calendar"],
  [navKey("majlis"), "/majlis"],
  [navKey("review"), "/review"],
  [navKey("reports"), "/reports"],
  [navKey("messaging"), "/messaging"],
  [navKey("initiatives"), "/initiatives"],
  [navKey("region"), "/region"],
  [navKey("virtual_office"), "/virtual-office"],
  [navKey("org_tree"), "/org-tree"],
  [navKey("staff"), "/staff"],
  [navKey("dashboard_files"), "/dashboard-files"],
  [navKey("admin"), "/admin"],
] as const;

/** Longest-prefix match wins, so `/tasks/kechikkan` resolves to `nav:tasks`. */
export function navKeyForPath(pathname: string): string | null {
  let match: { key: string; length: number } | null = null;
  for (const [key, href] of NAV_ORDER) {
    if (pathname === href || pathname.startsWith(`${href}/`)) {
      if (!match || href.length > match.length) {
        match = { key, length: href.length };
      }
    }
  }
  return match ? match.key : null;
}

/**
 * Where to send a user after login: the first sidebar module they may see.
 * Returns null when they hold no nav key at all — the backend's
 * DEFAULT_NAV_KEYS fallback normally prevents this.
 */
export function firstPermittedHref(permissions: Set<string>): string | null {
  for (const [key, href] of NAV_ORDER) {
    if (permissions.has(key)) return href;
  }
  return null;
}
