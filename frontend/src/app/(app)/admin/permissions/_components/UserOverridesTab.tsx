"use client";

import { Fragment, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { usersApi } from "@hokimiyat/shared/api";
import type { User } from "@hokimiyat/shared/types";
import { useToast } from "@/hooks/use-toast";
import { PERMISSIONS_QUERY_KEY } from "@/hooks/use-permissions";
import { useAuthStore } from "@/store/authStore";
import {
  fetchPermissionCatalog,
  fetchUserPermissions,
  updateUserOverrides,
  type PermissionEntry,
  type UserOverride,
} from "@/lib/permissionsApi";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

type OverrideState = "default" | "grant" | "deny";

interface LocalOverride {
  state: OverrideState;
  reason: string;
  showReason: boolean;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function groupByCategory(perms: PermissionEntry[]): Map<string, PermissionEntry[]> {
  const map = new Map<string, PermissionEntry[]>();
  for (const p of perms) {
    const list = map.get(p.category) ?? [];
    list.push(p);
    map.set(p.category, list);
  }
  return map;
}

function computeEffective(
  roleDefaults: string[],
  overrides: Map<string, LocalOverride>
): Set<string> {
  const base = new Set(roleDefaults);
  for (const [key, ov] of overrides.entries()) {
    if (ov.state === "grant") base.add(key);
    else if (ov.state === "deny") base.delete(key);
  }
  return base;
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

export function UserOverridesTab() {
  const { toast } = useToast();
  const qc = useQueryClient();
  const currentUser = useAuthStore((s) => s.user);

  const [selectedUserId, setSelectedUserId] = useState<string | null>(null);

  // Load all users for picker
  const { data: users = [] } = useQuery({
    queryKey: ["admin", "users", "all-for-picker"],
    queryFn: () => usersApi.list({}).then((r) => r.data as User[]),
    staleTime: 60_000,
  });

  // Load permission catalog
  const { data: catalog = [], isLoading: catalogLoading } = useQuery({
    queryKey: ["admin", "permissions", "catalog"],
    queryFn: fetchPermissionCatalog,
    staleTime: 60_000,
  });

  // Load selected user's permissions
  const {
    data: userPerms,
    isLoading: userPermsLoading,
  } = useQuery({
    queryKey: ["admin", "permissions", "user", selectedUserId],
    queryFn: () => fetchUserPermissions(selectedUserId!),
    enabled: !!selectedUserId,
    staleTime: 30_000,
  });

  // Local override state
  const [localOverrides, setLocalOverrides] = useState<Map<string, LocalOverride>>(new Map());
  const [initialized, setInitialized] = useState<string | null>(null);

  // Initialise local state when user data arrives
  if (userPerms && selectedUserId && initialized !== selectedUserId) {
    const m = new Map<string, LocalOverride>();
    for (const ov of userPerms.overrides) {
      m.set(ov.key, {
        state: ov.allow ? "grant" : "deny",
        reason: ov.reason ?? "",
        showReason: false,
      });
    }
    setLocalOverrides(m);
    setInitialized(selectedUserId);
  }

  const effective = userPerms
    ? computeEffective(userPerms.role_defaults, localOverrides)
    : new Set<string>();

  const saveOverrides = useMutation({
    mutationFn: async () => {
      if (!selectedUserId) return;
      const overrides: UserOverride[] = [];
      for (const [key, ov] of localOverrides.entries()) {
        if (ov.state !== "default") {
          overrides.push({
            key,
            allow: ov.state === "grant",
            reason: ov.reason || undefined,
          });
        }
      }
      await updateUserOverrides(selectedUserId, overrides);
    },
    onSuccess: () => {
      toast({ title: "Saqlandi", description: "Foydalanuvchi ruxsatlari yangilandi." });
      void qc.invalidateQueries({
        queryKey: ["admin", "permissions", "user", selectedUserId],
      });
      // If editing self, refresh own permission cache
      if (selectedUserId === currentUser?.id) {
        void qc.invalidateQueries({ queryKey: PERMISSIONS_QUERY_KEY });
      }
    },
    onError: (err: Error) => {
      toast({ title: "Xato", description: err.message, variant: "destructive" });
    },
  });

  function setOverrideState(key: string, state: OverrideState) {
    setLocalOverrides((prev) => {
      const next = new Map(prev);
      const existing = next.get(key) ?? { state: "default", reason: "", showReason: false };
      next.set(key, { ...existing, state });
      return next;
    });
  }

  function setReason(key: string, reason: string) {
    setLocalOverrides((prev) => {
      const next = new Map(prev);
      const existing = next.get(key) ?? { state: "default", reason: "", showReason: false };
      next.set(key, { ...existing, reason });
      return next;
    });
  }

  function toggleShowReason(key: string) {
    setLocalOverrides((prev) => {
      const next = new Map(prev);
      const existing = next.get(key) ?? { state: "default", reason: "", showReason: false };
      next.set(key, { ...existing, showReason: !existing.showReason });
      return next;
    });
  }

  const grouped = groupByCategory(catalog);

  // Warn if editing self and effective set loses admin:permissions
  const selfWarning =
    selectedUserId === currentUser?.id && !effective.has("admin:permissions");

  return (
    <div className="space-y-4">
      {/* User picker */}
      <div className="flex items-center gap-3">
        <label className="text-sm font-medium shrink-0">Foydalanuvchi:</label>
        <select
          className="flex h-9 w-full max-w-xs rounded-md border border-input bg-background px-3 py-1 text-sm shadow-sm"
          value={selectedUserId ?? ""}
          onChange={(e) => {
            const id = e.target.value;
            setSelectedUserId(id || null);
            setInitialized(null);
            setLocalOverrides(new Map());
          }}
        >
          <option value="">— tanlang —</option>
          {users.map((u) => (
            <option key={u.id} value={u.id}>
              {u.full_name} ({u.role})
            </option>
          ))}
        </select>
      </div>

      {!selectedUserId && (
        <div className="flex items-center justify-center h-32 text-muted-foreground text-sm border rounded-md">
          Foydalanuvchini tanlang
        </div>
      )}

      {selectedUserId && (catalogLoading || userPermsLoading) && (
        <div className="flex items-center justify-center h-32 text-muted-foreground text-sm">
          Yuklanmoqda...
        </div>
      )}

      {selectedUserId && userPerms && !catalogLoading && (
        <>
          {selfWarning && (
            <div className="rounded-md border border-destructive/50 bg-destructive/10 px-4 py-2 text-sm text-destructive">
              Diqqat: &quot;admin:permissions&quot; ruxsatini inkor etmoqdasiz. Saqlasangiz,
              bu sahifaga kira olmasligingiz mumkin.
            </div>
          )}

          <div className="overflow-x-auto border rounded-md">
            <table className="min-w-full text-sm">
              <thead className="bg-muted/50 sticky top-0">
                <tr>
                  <th className="text-left px-3 py-2 font-medium min-w-[200px]">Ruxsat</th>
                  <th className="px-3 py-2 font-medium text-center min-w-[120px]">
                    Rol asosiy
                  </th>
                  <th className="px-3 py-2 font-medium text-center min-w-[200px]">Override</th>
                  <th className="px-3 py-2 font-medium text-center min-w-[80px]">
                    Natija
                  </th>
                </tr>
              </thead>
              <tbody>
                {Array.from(grouped.entries()).map(([category, perms]) => (
                  <Fragment key={category}>
                    <tr className="bg-muted/20">
                      <td
                        colSpan={4}
                        className="px-3 py-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground"
                      >
                        {category}
                      </td>
                    </tr>
                    {perms.map((perm) => {
                      const roleHas = userPerms.role_defaults.includes(perm.key);
                      const ov = localOverrides.get(perm.key) ?? {
                        state: "default",
                        reason: "",
                        showReason: false,
                      };
                      const isEffective = effective.has(perm.key);

                      return (
                        <tr
                          key={perm.key}
                          className="border-t border-border/50 hover:bg-muted/10 transition-colors"
                        >
                          {/* Perm label */}
                          <td className="px-3 py-2">
                            <div className="font-medium">{perm.label_uz}</div>
                            <div className="text-xs text-muted-foreground font-mono">
                              {perm.key}
                            </div>
                          </td>

                          {/* Role default badge */}
                          <td className="px-3 py-2 text-center">
                            <span
                              className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${
                                roleHas
                                  ? "bg-green-100 text-green-800"
                                  : "bg-muted text-muted-foreground"
                              }`}
                            >
                              {roleHas ? "Ha" : "Yo'q"}
                            </span>
                          </td>

                          {/* 3-state control */}
                          <td className="px-3 py-2">
                            <div className="flex items-center justify-center gap-1">
                              {(["default", "grant", "deny"] as OverrideState[]).map((s) => (
                                <button
                                  key={s}
                                  onClick={() => setOverrideState(perm.key, s)}
                                  className={`rounded px-2 py-0.5 text-xs font-medium border transition-colors ${
                                    ov.state === s
                                      ? s === "grant"
                                        ? "bg-green-600 text-white border-green-600"
                                        : s === "deny"
                                          ? "bg-destructive text-destructive-foreground border-destructive"
                                          : "bg-primary text-primary-foreground border-primary"
                                      : "bg-background text-muted-foreground border-input hover:border-foreground"
                                  }`}
                                >
                                  {s === "default"
                                    ? "Default"
                                    : s === "grant"
                                      ? "Ruxsat"
                                      : "Inkor"}
                                </button>
                              ))}
                              {ov.state !== "default" && (
                                <button
                                  onClick={() => toggleShowReason(perm.key)}
                                  className="ml-1 text-xs text-muted-foreground underline"
                                >
                                  {ov.showReason ? "Yashirish" : "Sabab"}
                                </button>
                              )}
                            </div>
                            {ov.showReason && ov.state !== "default" && (
                              <div className="mt-1">
                                <Textarea
                                  rows={2}
                                  placeholder="Sabab (ixtiyoriy)"
                                  value={ov.reason}
                                  onChange={(e) => setReason(perm.key, e.target.value)}
                                  className="text-xs"
                                />
                              </div>
                            )}
                          </td>

                          {/* Effective result */}
                          <td className="px-3 py-2 text-center">
                            <span
                              className={`inline-block h-3 w-3 rounded-full ${
                                isEffective ? "bg-green-500" : "bg-muted-foreground/40"
                              }`}
                              title={isEffective ? "Ruxsat bor" : "Ruxsat yo'q"}
                            />
                          </td>
                        </tr>
                      );
                    })}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex justify-end">
            <Button
              loading={saveOverrides.isPending}
              onClick={() => saveOverrides.mutate()}
            >
              {saveOverrides.isPending ? "Saqlanmoqda..." : "Saqlash"}
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
