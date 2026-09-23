"use client";

import { useState, useMemo } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useToast } from "@/hooks/use-toast";
import { PERMISSIONS_QUERY_KEY } from "@/hooks/use-permissions";
import {
  fetchPermissionCatalog,
  fetchRoleMatrix,
  updateRolePermissions,
} from "@/lib/permissionsApi";
import { Button } from "@/components/ui/button";
import { MSIcon } from "@/components/ui/ms-icon";
import { cn } from "@/lib/utils";
import {
  categoryLabel,
  CategorySection,
  CollapseControls,
  LoadingState,
  NoSearchResults,
  PermissionCell,
  SearchBox,
  PermissionPanel,
  Toolbar,
  useCollapsedCategories,
  useFilteredCatalog,
} from "./shared";

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

const ROLES = [
  { value: "super_admin", label: "Super Admin", short: "S.Admin" },
  { value: "rahbar", label: "Rahbar", short: "Rahbar" },
  { value: "bolim_boshlighi", label: "Bo'lim Boshlig'i", short: "B.Bosh." },
  { value: "xodim", label: "Xodim", short: "Xodim" },
  { value: "kuzatuvchi", label: "Kuzatuvchi", short: "Kuzat." },
] as const;

// Safety rail: these permission keys are locked for super_admin (always
// checked, cannot uncheck) — the server rejects removing them too.
const SUPER_ADMIN_LOCKED: ReadonlySet<string> = new Set([
  "admin:permissions",
  "admin:users",
]);

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

export function RoleMatrixTab() {
  const { toast } = useToast();
  const qc = useQueryClient();

  const { data: catalog = [], isLoading: catalogLoading } = useQuery({
    queryKey: ["admin", "permissions", "catalog"],
    queryFn: fetchPermissionCatalog,
    staleTime: 60_000,
  });

  const { data: matrixData, isLoading: matrixLoading } = useQuery({
    queryKey: ["admin", "permissions", "roles"],
    queryFn: fetchRoleMatrix,
    staleTime: 30_000,
  });

  const [query, setQuery] = useState("");
  const { filtered, groups } = useFilteredCatalog(catalog, query);
  const { open, toggle, openAll, collapseAll } = useCollapsedCategories();

  // Local edit state: Map<role, Set<permKey>>
  const [editState, setEditState] = useState<Map<string, Set<string>> | null>(null);

  const roleState: Map<string, Set<string>> = useMemo(() => {
    if (editState !== null) return editState;
    if (!matrixData) return new Map();
    const m = new Map<string, Set<string>>();
    for (const r of ROLES) {
      m.set(r.value, new Set(matrixData.roles[r.value] ?? []));
    }
    return m;
  }, [editState, matrixData]);

  const [dirtyRoles, setDirtyRoles] = useState<Set<string>>(new Set());

  const saveRole = useMutation({
    mutationFn: async (role: string) => {
      const keys = Array.from(roleState.get(role) ?? []);
      await updateRolePermissions(role, keys);
    },
    onSuccess: (_, role) => {
      toast({ title: "Saqlandi", description: `${role} ruxsatlari yangilandi.` });
      setDirtyRoles((prev) => {
        const next = new Set(prev);
        next.delete(role);
        return next;
      });
      void qc.invalidateQueries({ queryKey: ["admin", "permissions", "roles"] });
      void qc.invalidateQueries({ queryKey: PERMISSIONS_QUERY_KEY });
    },
    onError: (err: Error) => {
      toast({ title: "Xato", description: err.message, variant: "destructive" });
    },
  });

  function togglePerm(role: string, permKey: string, checked: boolean) {
    if (role === "super_admin" && SUPER_ADMIN_LOCKED.has(permKey) && !checked) return;

    setEditState((prev) => {
      const base = prev ?? roleState;
      const next = new Map(base);
      const set = new Set(next.get(role) ?? []);
      if (checked) set.add(permKey);
      else set.delete(permKey);
      next.set(role, set);
      return next;
    });
    setDirtyRoles((prev) => new Set(prev).add(role));
  }

  /** Toggle a whole category for one role — the row of checkboxes at once. */
  function toggleCategory(role: string, keys: string[], checked: boolean) {
    setEditState((prev) => {
      const base = prev ?? roleState;
      const next = new Map(base);
      const set = new Set(next.get(role) ?? []);
      for (const k of keys) {
        if (role === "super_admin" && SUPER_ADMIN_LOCKED.has(k) && !checked) continue;
        if (checked) set.add(k);
        else set.delete(k);
      }
      next.set(role, set);
      return next;
    });
    setDirtyRoles((prev) => new Set(prev).add(role));
  }

  if (catalogLoading || matrixLoading) return <LoadingState />;

  const hasDirty = dirtyRoles.size > 0;
  const searching = query.trim().length > 0;
  const columns = ROLES.length + 1;

  return (
    <PermissionPanel>
      <Toolbar>
        <SearchBox value={query} onChange={setQuery} resultCount={filtered.length} />
        <CollapseControls
          onExpandAll={() => openAll(groups.map(([c]) => c))}
          onCollapseAll={collapseAll}
        />
        <div className="ml-auto flex items-center gap-3">
          {hasDirty && (
            <span className="flex items-center gap-1.5 text-xs font-medium text-amber-600">
              <span className="h-1.5 w-1.5 rounded-full bg-amber-500" />
              {dirtyRoles.size} rol o&apos;zgardi
            </span>
          )}
          <Button
            size="sm"
            loading={saveRole.isPending}
            disabled={!hasDirty}
            onClick={() => {
              for (const role of dirtyRoles) saveRole.mutate(role);
            }}
          >
            {saveRole.isPending ? "Saqlanmoqda..." : "Saqlash"}
          </Button>
        </div>
      </Toolbar>

      {groups.length === 0 ? (
        <NoSearchResults query={query} />
      ) : (
        <div className="rounded-md border">
          <table className="w-full table-fixed text-sm">
            {/* Opaque, and offset by the toolbar's own height via a CSS var so
                a wrapped toolbar cannot leave rows peeking out underneath. */}
            <thead className="sticky top-[var(--perm-toolbar-h,0px)] z-10 bg-muted shadow-[0_1px_0_0_hsl(var(--border))]">
              <tr>
                <th className="w-[40%] px-3 py-2.5 text-left font-medium">
                  Ruxsat
                </th>
                {ROLES.map((r) => (
                  <th
                    key={r.value}
                    className="w-[12%] px-3 py-2.5 text-center font-medium"
                    title={r.label}
                  >
                    {r.short}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {groups.map(([category, perms]) => {
                const keys = perms.map((p) => p.key);
                // A search result is always expanded — hiding matches behind a
                // collapsed heading would make the search look broken.
                const isOpen = searching || open.has(category);

                return (
                  <CategorySection
                    key={category}
                    category={category}
                    count={perms.length}
                    isOpen={isOpen}
                    onToggle={() => toggle(category)}
                    columns={columns}
                    bulkCells={ROLES.map((r) => {
                      const set = roleState.get(r.value);
                      const all = keys.every((k) => set?.has(k));
                      return (
                        <td key={r.value} className="px-3 py-2 text-center">
                          <button
                            type="button"
                            onClick={() => toggleCategory(r.value, keys, !all)}
                            className="text-muted-foreground/70 transition-colors hover:text-foreground"
                            title={`${categoryLabel(category)} — ${
                              all ? "hammasini olib tashlash" : "hammasini belgilash"
                            } (${r.label})`}
                            aria-label={`${categoryLabel(category)} — ${r.label}`}
                          >
                            <MSIcon
                              name={all ? "remove_done" : "done_all"}
                              className="text-[16px]"
                            />
                          </button>
                        </td>
                      );
                    })}
                  >
                    {perms.map((perm) => (
                      <tr
                        key={perm.key}
                        className="border-t border-border/40 transition-colors hover:bg-muted/20"
                      >
                        <PermissionCell perm={perm} />
                        {ROLES.map((r) => {
                          const isLocked =
                            r.value === "super_admin" && SUPER_ADMIN_LOCKED.has(perm.key);
                          const checked = roleState.get(r.value)?.has(perm.key) ?? false;
                          const serverHas = (matrixData?.roles[r.value] ?? []).includes(
                            perm.key,
                          );
                          const isDirty = dirtyRoles.has(r.value) && serverHas !== checked;

                          return (
                            <td key={r.value} className="px-3 py-2 text-center">
                              <input
                                type="checkbox"
                                checked={checked}
                                disabled={isLocked}
                                onChange={(e) =>
                                  togglePerm(r.value, perm.key, e.target.checked)
                                }
                                className={cn(
                                  "h-4 w-4 cursor-pointer rounded border-input accent-primary",
                                  isLocked && "cursor-not-allowed opacity-50",
                                  isDirty && "ring-2 ring-amber-400 ring-offset-1",
                                )}
                                title={
                                  isLocked
                                    ? "Bu ruxsatni o'chirib bo'lmaydi"
                                    : `${perm.label_uz} — ${r.label}`
                                }
                                aria-label={`${perm.label_uz} — ${r.label}`}
                              />
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </CategorySection>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </PermissionPanel>
  );
}
