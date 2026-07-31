"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { assignManager, type StaffMember } from "@/lib/staffApi";

type Props = {
  user: StaffMember;
  candidates: StaffMember[];
  open: boolean;
  onClose: () => void;
};

export function ManagerAssignDialog({ user, candidates, open, onClose }: Props) {
  const [selected, setSelected] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const qc = useQueryClient();

  const mutation = useMutation({
    mutationFn: () => assignManager(user.id, selected || null),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["staff", "tree"] });
      setError(null);
      onClose();
    },
    onError: (e: Error) => setError(e.message),
  });

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="w-full max-w-sm rounded-lg bg-white p-4 dark:bg-slate-900">
        <h2 className="font-semibold">{user.full_name} — rahbarni belgilash</h2>
        <select
          value={selected}
          onChange={(e) => setSelected(e.target.value)}
          className="mt-3 w-full rounded-md border border-slate-200 p-2 text-sm dark:border-slate-700 dark:bg-slate-800"
        >
          <option value="">Rahbarsiz (bo&apos;lim darajasi)</option>
          {candidates
            .filter((c) => c.id !== user.id)
            .map((c) => (
              <option key={c.id} value={c.id}>
                {c.full_name}
              </option>
            ))}
        </select>
        {error ? <p className="mt-2 text-sm text-red-600">{error}</p> : null}
        <div className="mt-4 flex justify-end gap-2">
          <button type="button" onClick={onClose} className="px-3 py-1.5 text-sm">
            Bekor qilish
          </button>
          <button
            type="button"
            onClick={() => mutation.mutate()}
            disabled={mutation.isPending}
            className="rounded-md bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50 dark:bg-slate-100 dark:text-slate-900"
          >
            Saqlash
          </button>
        </div>
      </div>
    </div>
  );
}
