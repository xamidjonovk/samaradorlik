"use client";

import { useQuery } from "@tanstack/react-query";
import { isAuthenticated } from "@/lib/auth";
import { fetchMePermissions } from "@/lib/permissionsApi";

/**
 * Query key used for invalidation on login/logout and after admin writes.
 * Export so mutation callers can invalidate the same key.
 */
export const PERMISSIONS_QUERY_KEY = ["me", "permissions"] as const;

/**
 * usePermissions — fetches the current user's effective permission set.
 *
 * Backed by GET /v1/me/permissions with 60s stale time (matches server TTL).
 * Only enabled when the user is authenticated.
 *
 * Returns a Set<string> for O(1) membership checks.
 */
export function usePermissions(): {
  data: Set<string>;
  isLoading: boolean;
  isError: boolean;
} {
  const { data, isLoading, isError } = useQuery({
    queryKey: PERMISSIONS_QUERY_KEY,
    queryFn: async () => {
      const res = await fetchMePermissions();
      return new Set(res.permissions);
    },
    staleTime: 60_000,
    enabled: isAuthenticated(),
    // On error, return empty set so UI degrades gracefully (deny by default)
    placeholderData: new Set<string>(),
  });

  return {
    data: data ?? new Set<string>(),
    isLoading,
    isError,
  };
}

/**
 * useHasPermission — convenience hook for a single permission check.
 *
 * Returns false while loading or on error (deny-by-default).
 */
export function useHasPermission(key: string): boolean {
  const { data, isLoading } = usePermissions();
  if (isLoading) return false;
  return data.has(key);
}
