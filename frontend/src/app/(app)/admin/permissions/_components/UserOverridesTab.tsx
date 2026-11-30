"use client";

import { useState } from "react";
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
  type UserOverride,
} from "@/lib/permissionsApi";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { MSIcon } from "@/components/ui/ms-icon";
import { cn } from "@/lib/utils";
import {
  CategorySection,
  CollapseControls,
  EmptyState,
  LoadingState,
  NoSearchResults,
  PermissionCell,
  PermissionPanel,
  SearchBox,
  Toolbar,
  TriStateControl,
  useCollapsedCategories,
  useFilteredCatalog,
  type OverrideState,
} from "./shared";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

interface LocalOverride {
  state: OverrideState;
  reason: string;
  showReason: boolean;
}

const EMPTY_OVERRIDE: LocalOverride = {
  state: "default",
  reason: "",
  showReason: false,
};

function computeEffective(
  roleDefaults: string[],
  overrides: Map<string, LocalOverride>,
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
  const [query, setQuery] = useState("");

  const { data: users = [] } = useQuery({
    queryKey: ["admin", "users", "all-for-picker"],
    queryFn: () => usersApi.list({}).then((r) => r.data as User[]),
    staleTime: 60_000,
  });

  const { data: catalog = [], isLoading: catalogLoading } = useQuery({
    queryKey: ["admin", "permissions", "catalog"],
    queryFn: fetchPermissionCatalog,
    staleTime: 60_000,
  });

  const { data: userPerms, isLoading: userPermsLoading } = useQuery({
    queryKey: ["admin", "permissions", "user", selectedUserId],
    queryFn: () => fetchUserPermissions(selectedUserId!),
    enabled: !!selectedUserId,
    staleTime: 30_000,
  });

  const { filtered, groups } = useFilteredCatalog(catalog, query);
  const { open, toggle, openAll, collapseAll } = useCollapsedCategories();

  const [localOverrides, setLocalOverrides] = useState<Map<string, LocalOverride>>(
    new Map(),
  );
  const [initialized, setInitialized] = useState<string | null>(null);

  // Seed local state once the selected user's overrides arrive.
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
      // If editing self, refresh own permission cache.
      if (selectedUserId === currentUser?.id) {
        void qc.invalidateQueries({ queryKey: PERMISSIONS_QUERY_KEY });
      }
    },
    onError: (err: Error) => {
      toast({ title: "Xato", description: err.message, variant: "destructive" });
    },
  });

  function updateOverride(key: string, patch: Partial<LocalOverride>) {
    setLocalOverrides((prev) => {
      const next = new Map(prev);
      next.set(key, { ...(next.get(key) ?? EMPTY_OVERRIDE), ...patch });
      return next;
    });
  }

  const configuredCount = Array.from(localOverrides.values()).filter(
    (o) => o.state !== "default",
  ).length;
  const searching = query.trim().length > 0;

  // Warn if editing self and the effective set loses admin:permissions.
  const selfWarning =
    selectedUserId === currentUser?.id && !effective.has("admin:permissions");

  return (
    <div className="space-y-3">
      {/* User picker */}
      <div className="flex flex-wrap items-center gap-2">
        <label
          htmlFor="user-picker"
          className="shrink-0 text-sm font-medium text-muted-foreground"
        >
          Foydalanuvchi
        </label>
        <select
          id="user-picker"
          className="h-9 w-full max-w-xs rounded-md border border-input bg-background px-3 text-sm shadow-sm"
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
        {selectedUserId && configuredCount > 0 && (
          <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground tabular-nums">
            {configuredCount} ta sozlangan
          </span>
        )}
      </div>

      {!selectedUserId && <EmptyState message="Foydalanuvchini tanlang" />}

      {selectedUserId && (catalogLoading || userPermsLoading) && <LoadingState />}

      {selectedUserId && userPerms && !catalogLoading && (
        <PermissionPanel>
          {selfWarning && (
            <div className="flex gap-2 rounded-md border border-destructive/50 bg-destructive/10 px-3 py-2 text-xs text-destructive">
              <MSIcon name="warning" className="mt-px shrink-0 text-[15px]" />
              <p>
                Diqqat: &laquo;admin:permissions&raquo; ruxsatini inkor etmoqdasiz.
                Saqlasangiz, bu sahifaga kira olmasligingiz mumkin.
              </p>
            </div>
          )}

          <Toolbar>
            <SearchBox value={query} onChange={setQuery} resultCount={filtered.length} />
            <CollapseControls
              onExpandAll={() => openAll(groups.map(([c]) => c))}
              onCollapseAll={collapseAll}
            />
            <Button
              size="sm"
              className="ml-auto"
              loading={saveOverrides.isPending}
              onClick={() => saveOverrides.mutate()}
            >
              {saveOverrides.isPending ? "Saqlanmoqda..." : "Saqlash"}
            </Button>
          </Toolbar>

          {groups.length === 0 ? (
            <NoSearchResults query={query} />
          ) : (
            <div className="rounded-md border">
              <table className="w-full table-fixed text-sm">
                <thead className="sticky top-[var(--perm-toolbar-h,0px)] z-10 bg-muted shadow-[0_1px_0_0_hsl(var(--border))]">
                  <tr>
                    <th className="w-[38%] px-3 py-2.5 text-left font-medium">
                      Ruxsat
                    </th>
                    <th className="w-[10%] px-3 py-2.5 text-center font-medium">
                      Rol
                    </th>
                    <th className="w-[42%] px-3 py-2.5 text-center font-medium">
                      Override
                    </th>
                    <th className="w-[10%] px-3 py-2.5 text-center font-medium">
                      Natija
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {groups.map(([category, perms]) => {
                    const isOpen = searching || open.has(category);
                    return (
                      <CategorySection
                        key={category}
                        category={category}
                        count={perms.length}
                        isOpen={isOpen}
                        onToggle={() => toggle(category)}
                        columns={4}
                      >
                        {perms.map((perm) => {
                          const roleHas = userPerms.role_defaults.includes(perm.key);
                          const ov = localOverrides.get(perm.key) ?? EMPTY_OVERRIDE;
                          const isEffective = effective.has(perm.key);

                          return (
                            <tr
                              key={perm.key}
                              className="border-t border-border/40 transition-colors hover:bg-muted/20"
                            >
                              <PermissionCell perm={perm} />

                              {/* Role default */}
                              <td className="px-3 py-2 text-center">
                                {/* Tooltip sits on the wrapper: MSIcon forwards
                                    Iconify props, which do not include title. */}
                                <span
                                  className="inline-flex"
                                  title={roleHas ? "Rolda bor" : "Rolda yo'q"}
                                >
                                  <MSIcon
                                    name={roleHas ? "check_circle" : "remove"}
                                    className={cn(
                                      "text-[16px]",
                                      roleHas
                                        ? "text-emerald-600"
                                        : "text-muted-foreground/40",
                                    )}
                                  />
                                </span>
                              </td>

                              {/* Override control */}
                              <td className="px-3 py-2">
                                <div className="flex items-center justify-center gap-1.5">
                                  <TriStateControl
                                    value={ov.state}
                                    onChange={(s) => updateOverride(perm.key, { state: s })}
                                  />
                                  {ov.state !== "default" && (
                                    <button
                                      type="button"
                                      onClick={() =>
                                        updateOverride(perm.key, {
                                          showReason: !ov.showReason,
                                        })
                                      }
                                      className="text-muted-foreground transition-colors hover:text-foreground"
                                      title="Sabab"
                                      aria-label="Sabab kiritish"
                                    >
                                      <MSIcon
                                        name={ov.reason ? "comment" : "add_comment"}
                                        className="text-[16px]"
                                      />
                                    </button>
                                  )}
                                </div>
                                {ov.showReason && ov.state !== "default" && (
                                  <Textarea
                                    rows={2}
                                    placeholder="Sabab (ixtiyoriy)"
                                    value={ov.reason}
                                    onChange={(e) =>
                                      updateOverride(perm.key, { reason: e.target.value })
                                    }
                                    className="mt-1.5 text-xs"
                                  />
                                )}
                              </td>

                              {/* Effective result */}
                              <td className="px-3 py-2 text-center">
                                <span
                                  className={cn(
                                    "inline-block h-2.5 w-2.5 rounded-full",
                                    isEffective
                                      ? "bg-emerald-500"
                                      : "bg-muted-foreground/30",
                                  )}
                                  title={isEffective ? "Ruxsat bor" : "Ruxsat yo'q"}
                                />
                              </td>
                            </tr>
                          );
                        })}
                      </CategorySection>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </PermissionPanel>
      )}
    </div>
  );
}
