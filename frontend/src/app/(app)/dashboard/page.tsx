"use client";
import { useQuery } from "@tanstack/react-query";
import { tasksApi } from "@/lib/api";
import { useAuthStore } from "@/store/authStore";
import { PieChart, Pie, Cell, BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import type { Task, TaskStatus } from "@/types";

const STATUS_COLORS: Record<string, string> = {
  assigned: "#94a3b8",
  in_progress: "#f0883e",
  blocker: "#ff7b72",
  review: "#bc8cff",
  done: "#3fb950",
  overdue: "#ef4444",
};

const STATUS_LABELS: Record<string, string> = {
  assigned: "Yangi",
  in_progress: "Jarayonda",
  blocker: "Bloker",
  review: "Tekshirish",
  done: "Bajarildi",
  overdue: "Kechikdi",
};

function KpiCard({ label, value, sub, color }: { label: string; value: number | string; sub?: string; color: string }) {
  return (
    <div className={`bg-white rounded-xl border-l-4 ${color} p-4 shadow-sm`}>
      <p className="text-xs text-slate-500 font-medium uppercase tracking-wide">{label}</p>
      <p className="text-3xl font-bold text-slate-800 mt-1">{value}</p>
      {sub && <p className="text-xs text-slate-400 mt-1">{sub}</p>}
    </div>
  );
}

export default function DashboardPage() {
  const user = useAuthStore((s) => s.user);

  const { data, isLoading } = useQuery({
    queryKey: ["tasks", "all"],
    queryFn: () => tasksApi.list({ page_size: 200 }).then((r) => r.data.items as Task[]),
  });

  const tasks: Task[] = data ?? [];

  // KPI counts
  const total = tasks.length;
  const inProgress = tasks.filter((t) => t.status === "in_progress").length;
  const overdue = tasks.filter((t) => t.status === "overdue").length;
  const done = tasks.filter((t) => t.status === "done").length;
  const blocker = tasks.filter((t) => t.status === "blocker").length;

  const completionRate = total > 0 ? Math.round((done / total) * 100) : 0;

  // Donut data
  const donutData = Object.entries(
    tasks.reduce<Record<string, number>>((acc, t) => {
      acc[t.status] = (acc[t.status] ?? 0) + 1;
      return acc;
    }, {})
  ).map(([status, count]) => ({ name: STATUS_LABELS[status] ?? status, value: count, status }));

  // Deadline approaching (next 24h)
  const urgentTasks = tasks
    .filter((t) => {
      if (!t.deadline || t.status === "done") return false;
      const ms = new Date(t.deadline).getTime() - Date.now();
      return ms > 0 && ms < 24 * 60 * 60 * 1000;
    })
    .sort((a, b) => new Date(a.deadline!).getTime() - new Date(b.deadline!).getTime())
    .slice(0, 5);

  // Overdue list
  const overdueList = tasks
    .filter((t) => t.status === "overdue")
    .sort((a, b) => new Date(a.deadline ?? 0).getTime() - new Date(b.deadline ?? 0).getTime())
    .slice(0, 5);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-orange-500" />
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-800">Dashboard</h1>
        <p className="text-slate-500 text-sm mt-1">
          Salom, <span className="font-medium">{user?.full_name}</span>
        </p>
      </div>

      {/* KPI row */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <KpiCard label="Jami" value={total} color="border-slate-400" />
        <KpiCard label="Jarayonda" value={inProgress} color="border-orange-400" />
        <KpiCard label="Bajarildi" value={done} color="border-green-500" sub={`${completionRate}% bajarildi`} />
        <KpiCard label="Kechikdi" value={overdue} color="border-red-500" />
        <KpiCard label="Bloker" value={blocker} color="border-purple-400" />
      </div>

      {/* Charts row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Donut */}
        <div className="bg-white rounded-xl p-5 shadow-sm border border-slate-100">
          <h2 className="text-sm font-semibold text-slate-600 mb-4">Holat bo'yicha taqsimot</h2>
          {donutData.length > 0 ? (
            <ResponsiveContainer width="100%" height={200}>
              <PieChart>
                <Pie data={donutData} cx="50%" cy="50%" innerRadius={55} outerRadius={80} dataKey="value" paddingAngle={2}>
                  {donutData.map((entry) => (
                    <Cell key={entry.status} fill={STATUS_COLORS[entry.status] ?? "#94a3b8"} />
                  ))}
                </Pie>
                <Tooltip formatter={(v, n) => [`${v} ta`, n]} />
              </PieChart>
            </ResponsiveContainer>
          ) : (
            <p className="text-slate-400 text-sm text-center py-16">Ma'lumot yo'q</p>
          )}
          <div className="flex flex-wrap gap-2 mt-2">
            {donutData.map((d) => (
              <span key={d.status} className="flex items-center gap-1 text-xs text-slate-500">
                <span className="w-2.5 h-2.5 rounded-full inline-block" style={{ background: STATUS_COLORS[d.status] ?? "#94a3b8" }} />
                {d.name} ({d.value})
              </span>
            ))}
          </div>
        </div>

        {/* Upcoming deadlines */}
        <div className="bg-white rounded-xl p-5 shadow-sm border border-slate-100">
          <h2 className="text-sm font-semibold text-slate-600 mb-4">24 soatda deadline (yaqin)</h2>
          {urgentTasks.length === 0 ? (
            <p className="text-slate-400 text-sm text-center py-16">Hozircha yo'q</p>
          ) : (
            <div className="space-y-2">
              {urgentTasks.map((t) => {
                const minsLeft = Math.round((new Date(t.deadline!).getTime() - Date.now()) / 60000);
                return (
                  <div key={t.id} className="flex items-center gap-3 p-2 rounded-lg bg-orange-50 border border-orange-100">
                    <span className="text-orange-500 animate-pulse">⏰</span>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium text-slate-700 truncate">{t.title}</p>
                      <p className="text-xs text-slate-400">{t.assignees[0]?.full_name}</p>
                    </div>
                    <span className="text-xs font-mono text-orange-600 shrink-0">{minsLeft}min</span>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Overdue table */}
      {overdueList.length > 0 && (
        <div className="bg-white rounded-xl p-5 shadow-sm border border-red-100">
          <h2 className="text-sm font-semibold text-red-600 mb-4">🚨 Kechikkan topshiriqlar</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-400 border-b border-slate-100">
                  <th className="pb-2 font-medium">Topshiriq</th>
                  <th className="pb-2 font-medium">Ijrochi</th>
                  <th className="pb-2 font-medium">Deadline</th>
                  <th className="pb-2 font-medium">Ustunlik</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {overdueList.map((t) => (
                  <tr key={t.id} className="hover:bg-red-50 transition-colors">
                    <td className="py-2 font-medium text-slate-700">{t.title}</td>
                    <td className="py-2 text-slate-500">{t.assignees.map((a) => a.full_name).join(", ")}</td>
                    <td className="py-2 font-mono text-red-600 text-xs">
                      {t.deadline ? new Date(t.deadline).toLocaleDateString("uz-UZ") : "—"}
                    </td>
                    <td className="py-2">
                      <span className={`px-2 py-0.5 rounded text-xs font-medium ${
                        t.priority === "high" ? "bg-red-100 text-red-600" :
                        t.priority === "medium" ? "bg-yellow-100 text-yellow-600" :
                        "bg-green-100 text-green-600"
                      }`}>
                        {t.priority === "high" ? "Yuqori" : t.priority === "medium" ? "O'rta" : "Past"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
