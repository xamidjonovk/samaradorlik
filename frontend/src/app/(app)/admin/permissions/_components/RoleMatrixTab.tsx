"use client";

import { Fragment, useState, useMemo } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useToast } from "@/hooks/use-toast";
import { PERMISSIONS_QUERY_KEY } from "@/hooks/use-permissions";
import {
  fetchPermissionCatalog,
  fetchRoleMatrix,
  updateRolePermissions,
  type PermissionEntry,
} from "@/lib/permissionsApi";
import { Button } from "@/components/ui/button";

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

const ROLES = [
  { value: "super_admin", label: "Super Admin" },
  { value: "rahbar", label: "Rahbar" },
  { value: "bolim_boshlighi", label: "Bo'lim Boshlig'i" },
  { value: "xodim", label: "Xodim" },
  { value: "kuzatuvchi", label: "Kuzatuvchi" },
] as const;

type RoleValue = (typeof ROLES)[number]["value"];

// Safety rail: these permission keys are locked for super_admin (always checked, cannot uncheck)
const SUPER_ADMIN_LOCKED: ReadonlySet<string> = new Set(["admin:permissions", "admin:users"]);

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

  // Local edit state: Map<role, Set<permKey>>
  const [editState, setEditState] = useState<Map<string, Set<string>> | null>(null);

  // Initialise edit state from server data whenever matrix loads or changes
  const roleState: Map<string, Set<string>> = useMemo(() => {
    if (editState !== null) return editState;
    if (!matrixData) return new Map();
    const m = new Map<string, Set<string>>();
    for (const r of ROLES) {
      m.set(r.value, new Set(matrixData.roles[r.value] ?? []));
    }
    return m;
  }, [editState, matrixData]);

  // Track which roles have been modified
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

  function toggle(role: string, permKey: string, checked: boolean) {
    // Safety rail: locked keys for super_admin cannot be unchecked
    if (role === "super_admin" && SUPER_ADMIN_LOCKED.has(permKey) && !checked) return;

    setEditState((prev) => {
      const base = prev ?? roleState;
      const next = new Map(base);
      const set = new Set(next.get(role) ?? []);
      if (checked) {
        set.add(permKey);
      } else {
        set.delete(permKey);
      }
      next.set(role, set);
      return next;
    });
    setDirtyRoles((prev) => new Set(prev).add(role));
  }

  if (catalogLoading || matrixLoading) {
    return (
      <div className="flex items-center justify-center h-48 text-muted-foreground text-sm">
        Yuklanmoqda...
      </div>
    );
  }

  const grouped = groupByCategory(catalog);
  const hasDirty = dirtyRoles.size > 0;

  return (
    <div className="space-y-4">
      {/* Header actions */}
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted-foreground">
          {hasDirty
            ? `${dirtyRoles.size} rol o'zgartirildi — saqlash kerak`
            : "Barcha o'zgarishlar saqlangan"}
        </p>
        <Button
          size="sm"
          loading={saveRole.isPending}
          disabled={!hasDirty}
          onClick={() => {
            for (const role of dirtyRoles) {
              saveRole.mutate(role);
            }
          }}
        >
          {saveRole.isPending ? "Saqlanmoqda..." : "O'zgarishlarni saqlash"}
        </Button>
      </div>

      {/* Matrix table */}
      <div className="overflow-x-auto border rounded-md">
        <table className="min-w-full text-sm">
          <thead className="bg-muted/50 sticky top-0">
            <tr>
              <th className="text-left px-3 py-2 font-medium min-w-[220px]">Ruxsat</th>
              {ROLES.map((r) => (
                <th key={r.value} className="px-3 py-2 font-medium text-center min-w-[110px]">
                  {r.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Array.from(grouped.entries()).map(([category, perms]) => (
              <Fragment key={category}>
                {/* Category header */}
                <tr className="bg-muted/20">
                  <td
                    colSpan={ROLES.length + 1}
                    className="px-3 py-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground"
                  >
                    {category}
                  </td>
                </tr>
                {perms.map((perm) => (
                  <tr
                    key={perm.key}
                    className="border-t border-border/50 hover:bg-muted/10 transition-colors"
                  >
                    <td className="px-3 py-2">
                      <span className="font-medium">{perm.label_uz}</span>
                      <span className="ml-2 text-xs text-muted-foreground font-mono">
                        {perm.key}
                      </span>
                    </td>
                    {ROLES.map((r) => {
                      const isLocked =
                        r.value === "super_admin" && SUPER_ADMIN_LOCKED.has(perm.key);
                      const checked = roleState.get(r.value)?.has(perm.key) ?? false;
                      const isDirty =
                        dirtyRoles.has(r.value) &&
                        (matrixData?.roles[r.value] ?? []).includes(perm.key) !== checked;

                      return (
                        <td key={r.value} className="px-3 py-2 text-center">
                          <input
                            type="checkbox"
                            checked={checked}
                            disabled={isLocked}
                            onChange={(e) => toggle(r.value, perm.key, e.target.checked)}
                            className={`h-4 w-4 rounded border-input accent-primary cursor-pointer ${
                              isLocked ? "opacity-50 cursor-not-allowed" : ""
                            } ${isDirty ? "ring-2 ring-amber-400 ring-offset-1" : ""}`}
                            title={isLocked ? "Bu ruxsatni o'chirib bo'lmaydi" : undefined}
                          />
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
