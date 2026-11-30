"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { initiativesApi, departmentsApi, usersApi } from "@hokimiyat/shared/api";
import type { Department, User } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { MSIcon } from "@/components/ui/ms-icon";

interface SharePanelProps {
  initiativeId: string;
  onSuccess?: () => void;
}

export function SharePanel({ initiativeId, onSuccess }: SharePanelProps) {
  const qc = useQueryClient();

  const [selectedDepts, setSelectedDepts] = useState<string[]>([]);
  const [includeOrgHead, setIncludeOrgHead] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const { data: depts } = useQuery<Department[]>({
    queryKey: ["departments"],
    queryFn: () => departmentsApi.list().then((r) => r.data),
    staleTime: 5 * 60 * 1000,
  });

  // Fetch org head (rahbar role user)
  const { data: orgHeads } = useQuery<User[]>({
    queryKey: ["users", { role: "rahbar" }],
    queryFn: () =>
      usersApi.list({ role: "rahbar" }).then((r) => r.data),
    staleTime: 5 * 60 * 1000,
  });

  const orgHead = orgHeads?.[0] ?? null;

  const toggleDept = (id: string) => {
    setSelectedDepts((prev) =>
      prev.includes(id) ? prev.filter((d) => d !== id) : [...prev, id],
    );
  };

  const handleShare = async () => {
    if (selectedDepts.length === 0 && !includeOrgHead) {
      setError("Kamida bitta bo'lim yoki rahbarni tanlang");
      return;
    }
    setSaving(true);
    setError(null);
    setSuccess(false);
    try {
      const body: { department_ids?: string[]; user_ids?: string[] } = {};
      if (selectedDepts.length > 0) body.department_ids = selectedDepts;
      if (includeOrgHead && orgHead) {
        body.user_ids = [orgHead.id];
      }
      await initiativesApi.share(initiativeId, body);
      qc.invalidateQueries({ queryKey: ["initiative", initiativeId] });
      setSuccess(true);
      setSelectedDepts([]);
      setIncludeOrgHead(false);
      onSuccess?.();
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setError(axiosErr?.response?.data?.detail ?? "Ulashishda xatolik yuz berdi.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4 rounded-lg border p-4 bg-muted/20">
      <h3 className="font-medium text-sm flex items-center gap-2">
        <MSIcon name="share" className="h-4 w-4" />
        Ulashish
      </h3>

      {/* Department multi-select */}
      {depts && depts.length > 0 && (
        <div className="space-y-2">
          <p className="text-xs text-muted-foreground font-medium uppercase tracking-wide">
            Bo&apos;limlar
          </p>
          <div className="flex flex-wrap gap-2">
            {depts.map((dept) => (
              <button
                key={dept.id}
                type="button"
                onClick={() => toggleDept(dept.id)}
                className={`px-3 py-1 text-xs rounded-full border transition-colors ${
                  selectedDepts.includes(dept.id)
                    ? "bg-primary text-primary-foreground border-primary"
                    : "bg-background border-border hover:bg-muted"
                }`}
              >
                {dept.name}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Org head toggle */}
      {orgHead && (
        <label className="flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            checked={includeOrgHead}
            onChange={(e) => setIncludeOrgHead(e.target.checked)}
            className="h-4 w-4 rounded border-border"
          />
          <span className="text-sm">
            Rahbarga ulashish ({orgHead.full_name})
          </span>
        </label>
      )}

      {error && <p className="text-sm text-destructive">{error}</p>}
      {success && (
        <p className="text-sm text-emerald-600 flex items-center gap-1">
          <MSIcon name="check_circle" className="h-4 w-4" />
          Muvaffaqiyatli ulashildi
        </p>
      )}

      <Button
        size="sm"
        onClick={handleShare}
        disabled={saving || (selectedDepts.length === 0 && !includeOrgHead)}
      >
        {saving ? "Ulashilmoqda..." : "Ulashish"}
      </Button>
    </div>
  );
}
