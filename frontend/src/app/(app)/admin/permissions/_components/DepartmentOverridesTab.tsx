"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { departmentsApi } from "@hokimiyat/shared/api";
import { useToast } from "@/hooks/use-toast";
import { PERMISSIONS_QUERY_KEY } from "@/hooks/use-permissions";
import { useAuthStore } from "@/store/authStore";
import {
  fetchDepartmentPermissions,
  fetchPermissionCatalog,
  updateDepartmentOverrides,
  type DepartmentOverride,
} from "@/lib/permissionsApi";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { MSIcon } from "@/components/ui/ms-icon";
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

interface DepartmentOption {
  id: string;
  name: string;
}

const EMPTY_OVERRIDE: LocalOverride = {
  state: "default",
  reason: "",
  showReason: false,
};

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

export function DepartmentOverridesTab() {
  const { toast } = useToast();
  const qc = useQueryClient();
  const currentUser = useAuthStore((s) => s.user);

  const [selectedDeptId, setSelectedDeptId] = useState<string | null>(null);
  const [query, setQuery] = useState("");

  const { data: departments = [] } = useQuery({
    queryKey: ["admin", "departments", "all-for-picker"],
    queryFn: () => departmentsApi.list().then((r) => r.data as DepartmentOption[]),
    staleTime: 60_000,
  });

  const { data: catalog = [], isLoading: catalogLoading } = useQuery({
    queryKey: ["admin", "permissions", "catalog"],
    queryFn: fetchPermissionCatalog,
    staleTime: 60_000,
  });

  const { data: deptPerms, isLoading: deptPermsLoading } = useQuery({
    queryKey: ["admin", "permissions", "department", selectedDeptId],
    queryFn: () => fetchDepartmentPermissions(selectedDeptId!),
    enabled: !!selectedDeptId,
    staleTime: 30_000,
  });

  const { filtered, groups } = useFilteredCatalog(catalog, query);
  const { open, toggle, openAll, collapseAll } = useCollapsedCategories();

  const [localOverrides, setLocalOverrides] = useState<Map<string, LocalOverride>>(
    new Map(),
  );
  const [initialized, setInitialized] = useState<string | null>(null);

  // Seed local state once the selected department's overrides arrive.
  if (deptPerms && selectedDeptId && initialized !== selectedDeptId) {
    const m = new Map<string, LocalOverride>();
    for (const ov of deptPerms.overrides) {
      m.set(ov.key, {
        state: ov.allow ? "grant" : "deny",
        reason: ov.reason ?? "",
        showReason: false,
      });
    }
    setLocalOverrides(m);
    setInitialized(selectedDeptId);
  }

  const saveOverrides = useMutation({
    mutationFn: async () => {
      if (!selectedDeptId) return;
      const overrides: DepartmentOverride[] = [];
      for (const [key, ov] of localOverrides.entries()) {
        if (ov.state !== "default") {
          overrides.push({
            key,
            allow: ov.state === "grant",
            reason: ov.reason || undefined,
          });
        }
      }
      await updateDepartmentOverrides(selectedDeptId, overrides);
    },
    onSuccess: () => {
      toast({ title: "Saqlandi", description: "Bo'lim ruxsatlari yangilandi." });
      void qc.invalidateQueries({
        queryKey: ["admin", "permissions", "department", selectedDeptId],
      });
      // Editing own department changes what the current user may see.
      if (selectedDeptId === currentUser?.department_id) {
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

  return (
    <div className="space-y-3">
      {/* Precedence explainer */}
      <div className="flex gap-2 rounded-md border bg-muted/30 px-3 py-2 text-xs leading-relaxed text-muted-foreground">
        <MSIcon name="info" className="mt-px shrink-0 text-[15px]" />
        <p>
          Bo&apos;lim sozlamasi <strong className="font-medium">rol</strong> ustidan
          ishlaydi, lekin <strong className="font-medium">foydalanuvchi</strong> ustidan
          belgilangani undan kuchli. Bu yerda inkor etilgan ruxsatni ayrim xodimlarga
          &laquo;Foydalanuvchilar&raquo; bo&apos;limidan qaytarib berish mumkin. Sozlama
          faqat shu bo&apos;limga tegishli — quyi bo&apos;limlarga o&apos;tmaydi.
        </p>
      </div>

      {/* Department picker */}
      <div className="flex flex-wrap items-center gap-2">
        <label
          htmlFor="dept-picker"
          className="shrink-0 text-sm font-medium text-muted-foreground"
        >
          Bo&apos;lim
        </label>
        <select
          id="dept-picker"
          className="h-9 w-full max-w-xs rounded-md border border-input bg-background px-3 text-sm shadow-sm"
          value={selectedDeptId ?? ""}
          onChange={(e) => {
            const id = e.target.value;
            setSelectedDeptId(id || null);
            setInitialized(null);
            setLocalOverrides(new Map());
          }}
        >
          <option value="">— tanlang —</option>
          {departments.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
        {selectedDeptId && configuredCount > 0 && (
          <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground tabular-nums">
            {configuredCount} ta sozlangan
          </span>
        )}
      </div>

      {!selectedDeptId && <EmptyState message="Bo'limni tanlang" />}

      {selectedDeptId && (catalogLoading || deptPermsLoading) && <LoadingState />}

      {selectedDeptId && deptPerms && !catalogLoading && (
        <PermissionPanel>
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
                    <th className="w-[45%] px-3 py-2.5 text-left font-medium">
                      Ruxsat
                    </th>
                    <th className="w-[55%] px-3 py-2.5 text-center font-medium">
                      Bo&apos;lim sozlamasi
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
                        columns={2}
                      >
                        {perms.map((perm) => {
                          const ov = localOverrides.get(perm.key) ?? EMPTY_OVERRIDE;
                          return (
                            <tr
                              key={perm.key}
                              className="border-t border-border/40 transition-colors hover:bg-muted/20"
                            >
                              <PermissionCell perm={perm} />
                              <td className="px-3 py-2">
                                <div className="flex items-center justify-center gap-1.5">
                                  <TriStateControl
                                    value={ov.state}
                                    onChange={(s) => updateOverride(perm.key, { state: s })}
                                    defaultLabel="Rolga ko'ra"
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
