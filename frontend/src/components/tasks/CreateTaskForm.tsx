"use client";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { tasksApi, usersApi, departmentsApi } from "@/lib/api";
import type { User, Department, TaskType, TaskPriority } from "@/types";

const schema = z.object({
  title: z.string().min(3, "Sarlavha kamida 3 belgi"),
  description: z.string().optional(),
  type: z.enum(["simple", "linked", "recurring", "urgent", "team"]),
  priority: z.enum(["high", "medium", "low"]),
  assignee_ids: z.array(z.string().uuid()).min(1, "Kamida bitta ijrochi"),
  department_id: z.string().uuid().optional().or(z.literal("")),
  deadline: z.string().optional(),
  tags_csv: z.string().optional(),
});

type FormValues = z.infer<typeof schema>;

const TYPE_OPTIONS: { value: TaskType; label: string }[] = [
  { value: "simple", label: "Oddiy" },
  { value: "linked", label: "Bog'liq" },
  { value: "recurring", label: "Takrorlanuvchi" },
  { value: "urgent", label: "Tezkor" },
  { value: "team", label: "Jamoaviy" },
];

const PRIORITY_OPTIONS: { value: TaskPriority; label: string }[] = [
  { value: "high", label: "Yuqori" },
  { value: "medium", label: "O'rta" },
  { value: "low", label: "Past" },
];

export function CreateTaskForm({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();

  const { data: users } = useQuery({
    queryKey: ["users"],
    queryFn: () => usersApi.list({ is_active: true }).then((r) => r.data as User[]),
  });

  const { data: departments } = useQuery({
    queryKey: ["departments"],
    queryFn: () => departmentsApi.list().then((r) => r.data as Department[]),
  });

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
    setValue,
    watch,
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      type: "simple",
      priority: "medium",
      assignee_ids: [],
    },
  });

  const selectedAssignees = watch("assignee_ids") ?? [];

  const mutation = useMutation({
    mutationFn: (body: FormValues) => {
      const payload = {
        title: body.title,
        description: body.description || undefined,
        type: body.type,
        priority: body.priority,
        assignee_ids: body.assignee_ids,
        department_id: body.department_id || undefined,
        deadline: body.deadline ? new Date(body.deadline).toISOString() : undefined,
        tags: body.tags_csv
          ? body.tags_csv.split(",").map((t) => t.trim()).filter(Boolean)
          : [],
      };
      return tasksApi.create(payload);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      reset();
      onClose();
    },
  });

  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", handleEsc);
    return () => window.removeEventListener("keydown", handleEsc);
  }, [onClose]);

  const onSubmit = handleSubmit((values) => mutation.mutate(values));

  const toggleAssignee = (id: string) => {
    const next = selectedAssignees.includes(id)
      ? selectedAssignees.filter((x) => x !== id)
      : [...selectedAssignees, id];
    setValue("assignee_ids", next, { shouldValidate: true });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/40 p-4">
      <div className="relative w-full max-w-lg rounded-xl bg-white shadow-2xl my-8">
        <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
          <h2 className="text-lg font-semibold text-slate-800">Yangi topshiriq</h2>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600 text-xl leading-none">×</button>
        </div>

        <form onSubmit={onSubmit} className="space-y-4 px-6 py-5">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Sarlavha *</label>
            <input
              {...register("title")}
              placeholder="Topshiriq nomi"
              className="w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none focus:ring-1 focus:ring-orange-300"
            />
            {errors.title && <p className="text-xs text-red-500 mt-1">{errors.title.message}</p>}
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Tavsif</label>
            <textarea
              {...register("description")}
              rows={3}
              placeholder="Batafsil..."
              className="w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none focus:ring-1 focus:ring-orange-300"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Tur</label>
              <select
                {...register("type")}
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none"
              >
                {TYPE_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Ustunlik</label>
              <select
                {...register("priority")}
                className="w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none"
              >
                {PRIORITY_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Bo'lim</label>
            <select
              {...register("department_id")}
              className="w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none"
            >
              <option value="">— tanlanmagan —</option>
              {(departments ?? []).map((d) => (
                <option key={d.id} value={d.id}>{d.name}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">
              Ijrochilar * {selectedAssignees.length > 0 && <span className="text-slate-400">({selectedAssignees.length} tanlandi)</span>}
            </label>
            <div className="max-h-40 overflow-y-auto rounded border border-slate-200 p-2 space-y-1">
              {(users ?? []).map((u) => {
                const checked = selectedAssignees.includes(u.id);
                return (
                  <label key={u.id} className="flex items-center gap-2 px-2 py-1 hover:bg-slate-50 rounded cursor-pointer text-sm">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleAssignee(u.id)}
                      className="rounded text-orange-500 focus:ring-orange-400"
                    />
                    <span className="text-slate-700">{u.full_name}</span>
                    <span className="text-xs text-slate-400 ml-auto">{u.role}</span>
                  </label>
                );
              })}
            </div>
            {errors.assignee_ids && <p className="text-xs text-red-500 mt-1">{errors.assignee_ids.message}</p>}
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Deadline</label>
            <input
              type="datetime-local"
              {...register("deadline")}
              className="w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Teglar (vergul bilan)</label>
            <input
              {...register("tags_csv")}
              placeholder="hujjat, muhim, 2026"
              className="w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none"
            />
          </div>

          {mutation.isError && (
            <p className="text-xs text-red-600 bg-red-50 border border-red-200 rounded px-3 py-2">
              Xatolik: {(mutation.error as Error)?.message ?? "noma'lum"}
            </p>
          )}

          <div className="flex items-center justify-end gap-2 border-t border-slate-100 pt-4">
            <button type="button" onClick={onClose} className="px-4 py-2 text-sm text-slate-600 hover:bg-slate-100 rounded">
              Bekor
            </button>
            <button
              type="submit"
              disabled={isSubmitting || mutation.isPending}
              className="px-4 py-2 bg-orange-500 text-white rounded text-sm font-medium hover:bg-orange-600 disabled:opacity-50 transition-colors"
            >
              {mutation.isPending ? "Yaratilmoqda..." : "Yaratish"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
