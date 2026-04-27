import { useMemo } from "react";
import {
  FlatList,
  Pressable,
  ScrollView,
  Text,
  View,
} from "react-native";
import {
  ErrorState,
  LoadingState,
  extractErrorMessage,
} from "../src/components/ScreenStatus";
import { router } from "expo-router";
import { useQuery } from "@tanstack/react-query";
import Svg, { Circle, G } from "react-native-svg";
import type { Task, TaskPriority, TaskStatus } from "@hokimiyat/shared/types";
import { tasksApi } from "../src/lib/api";
import { useAuthStore } from "../src/store/authStore";
import { priorityLabel } from "../src/lib/taskLabels";
import { statusLabel } from "../src/lib/taskTransitions";
import { formatDateShort } from "../src/lib/format";
import { t } from "../src/i18n";

interface TasksResponse {
  total: number;
  page: number;
  page_size: number;
  items: Task[];
}

const STATUS_COLORS: Record<TaskStatus, string> = {
  created: "#cbd5e1",
  assigned: "#94a3b8",
  in_progress: "#f0883e",
  blocker: "#ff7b72",
  review: "#bc8cff",
  overdue: "#ef4444",
  done: "#3fb950",
  archived: "#cbd5e1",
};

const PRIORITY_STYLE: Record<
  TaskPriority,
  { bg: string; fg: string }
> = {
  high: { bg: "bg-rose-100", fg: "text-rose-700" },
  medium: { bg: "bg-amber-100", fg: "text-amber-800" },
  low: { bg: "bg-emerald-100", fg: "text-emerald-700" },
};

const DONUT_SIZE = 180;
const DONUT_STROKE = 28;

export default function DashboardScreen() {
  const user = useAuthStore((s) => s.user);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["tasks", "dashboard"],
    queryFn: () =>
      tasksApi.list({ page: 1, page_size: 200 }).then((r) => r.data as TasksResponse),
  });

  const tasks: Task[] = data?.items ?? [];

  const total = tasks.length;
  const inProgress = tasks.filter((x) => x.status === "in_progress").length;
  const overdue = tasks.filter((x) => x.status === "overdue").length;
  const done = tasks.filter((x) => x.completed_at != null).length;
  const blocker = tasks.filter((x) => x.status === "blocker").length;
  const completionRate = total > 0 ? Math.round((done / total) * 100) : 0;

  const donutData = useMemo(() => {
    const counts: Partial<Record<TaskStatus, number>> = {};
    for (const x of tasks) counts[x.status] = (counts[x.status] ?? 0) + 1;
    const entries = Object.entries(counts) as [TaskStatus, number][];
    return entries
      .filter(([, v]) => v > 0)
      .sort((a, b) => b[1] - a[1])
      .map(([status, value]) => ({ status, value }));
  }, [tasks]);

  const urgentTasks = useMemo(() => {
    const now = Date.now();
    return tasks
      .filter((x) => {
        if (!x.deadline || x.status === "done") return false;
        const ms = new Date(x.deadline).getTime() - now;
        return ms > 0 && ms < 24 * 60 * 60 * 1000;
      })
      .sort(
        (a, b) =>
          new Date(a.deadline!).getTime() - new Date(b.deadline!).getTime(),
      )
      .slice(0, 5);
  }, [tasks]);

  const overdueList = useMemo(
    () =>
      tasks
        .filter((x) => x.status === "overdue")
        .sort(
          (a, b) =>
            new Date(a.deadline ?? 0).getTime() -
            new Date(b.deadline ?? 0).getTime(),
        )
        .slice(0, 5),
    [tasks],
  );

  if (isLoading) {
    return <LoadingState />;
  }

  if (isError && !data) {
    return (
      <ErrorState
        detail={extractErrorMessage(error)}
        onRetry={() => refetch()}
      />
    );
  }

  return (
    <ScrollView
      className="flex-1 bg-slate-50"
      contentContainerClassName="pb-28"
    >
      <View className="bg-white px-5 pt-5 pb-4 border-b border-slate-200">
        <Text className="text-xl font-bold text-slate-900">
          {t("dashboard.title")}
        </Text>
        {user ? (
          <Text className="text-xs text-slate-500 mt-1">
            {t("dashboard.greeting", { name: user.full_name })}
          </Text>
        ) : null}
      </View>

      <View className="px-4 pt-4 flex-row flex-wrap gap-2">
        <KpiCard
          label={t("dashboard.total")}
          value={total}
          borderClass="border-l-slate-400"
        />
        <KpiCard
          label={t("dashboard.inProgress")}
          value={inProgress}
          borderClass="border-l-indigo-500"
        />
        <KpiCard
          label={t("dashboard.done")}
          value={done}
          sub={t("dashboard.completionRate", { rate: completionRate })}
          borderClass="border-l-emerald-500"
        />
        <KpiCard
          label={t("dashboard.overdue")}
          value={overdue}
          borderClass="border-l-rose-500"
        />
        <KpiCard
          label={t("dashboard.blocker")}
          value={blocker}
          borderClass="border-l-purple-400"
        />
      </View>

      <View className="mx-4 mt-4 rounded-xl bg-white border border-slate-200 p-4">
        <Text className="text-xs uppercase tracking-wide text-slate-500 font-semibold">
          {t("dashboard.statusDistribution")}
        </Text>
        {donutData.length === 0 ? (
          <Text className="text-sm text-slate-500 text-center py-10">
            {t("dashboard.noData")}
          </Text>
        ) : (
          <View className="items-center pt-3">
            <StatusDonut data={donutData} total={total} />
            <View className="flex-row flex-wrap gap-x-3 gap-y-1.5 mt-3 justify-center">
              {donutData.map((d) => (
                <View
                  key={d.status}
                  className="flex-row items-center gap-1.5"
                >
                  <View
                    style={{ backgroundColor: STATUS_COLORS[d.status] }}
                    className="w-2.5 h-2.5 rounded-full"
                  />
                  <Text className="text-[11px] text-slate-600">
                    {statusLabel(d.status)} ({d.value})
                  </Text>
                </View>
              ))}
            </View>
          </View>
        )}
      </View>

      <View className="mx-4 mt-3 rounded-xl bg-white border border-slate-200 p-4">
        <Text className="text-xs uppercase tracking-wide text-slate-500 font-semibold">
          {t("dashboard.urgent24h")}
        </Text>
        {urgentTasks.length === 0 ? (
          <Text className="text-sm text-slate-500 text-center py-6">
            {t("dashboard.noUrgent")}
          </Text>
        ) : (
          <View className="gap-2 mt-2">
            {urgentTasks.map((x) => {
              const minsLeft = Math.round(
                (new Date(x.deadline!).getTime() - Date.now()) / 60000,
              );
              return (
                <Pressable
                  key={x.id}
                  onPress={() => router.push(`/tasks/${x.id}`)}
                  className="flex-row items-center gap-3 p-2.5 rounded-lg bg-indigo-50 border border-indigo-200 active:bg-indigo-100"
                >
                  <View className="w-2 h-2 rounded-full bg-indigo-600" />
                  <View className="flex-1 min-w-0">
                    <Text
                      className="text-sm font-medium text-slate-900"
                      numberOfLines={1}
                    >
                      {x.title}
                    </Text>
                    <Text className="text-[11px] text-slate-500">
                      {x.assignees[0]?.full_name ?? "—"}
                    </Text>
                  </View>
                  <Text className="text-xs font-mono text-indigo-700">
                    {t("dashboard.minutesLeft", { mins: minsLeft })}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        )}
      </View>

      {overdueList.length > 0 ? (
        <View className="mx-4 mt-3 rounded-xl bg-white border border-rose-200 p-4">
          <Text className="text-xs uppercase tracking-wide text-rose-600 font-semibold">
            {t("dashboard.overdueTitle")}
          </Text>
          <FlatList
            scrollEnabled={false}
            data={overdueList}
            keyExtractor={(x) => x.id}
            contentContainerClassName="gap-2 pt-2"
            renderItem={({ item }) => {
              const prio = PRIORITY_STYLE[item.priority];
              return (
                <Pressable
                  onPress={() => router.push(`/tasks/${item.id}`)}
                  className="flex-row items-start gap-2 p-2.5 rounded-lg bg-rose-50 border border-rose-100 active:bg-rose-100"
                >
                  <View className="flex-1 min-w-0">
                    <Text
                      className="text-sm font-medium text-slate-900"
                      numberOfLines={2}
                    >
                      {item.title}
                    </Text>
                    <Text
                      className="text-[11px] text-slate-500 mt-0.5"
                      numberOfLines={1}
                    >
                      {item.assignees.map((a) => a.full_name).join(", ") || "—"}
                    </Text>
                  </View>
                  <View className="items-end gap-1">
                    <Text className="text-[11px] font-mono text-rose-700">
                      {item.deadline ? formatDateShort(item.deadline) : "—"}
                    </Text>
                    <View
                      className={`px-1.5 py-0.5 rounded-full ${prio.bg}`}
                    >
                      <Text
                        className={`text-[10px] font-medium ${prio.fg}`}
                      >
                        {priorityLabel(item.priority)}
                      </Text>
                    </View>
                  </View>
                </Pressable>
              );
            }}
          />
        </View>
      ) : null}
    </ScrollView>
  );
}

function KpiCard({
  label,
  value,
  sub,
  borderClass,
}: {
  label: string;
  value: number | string;
  sub?: string;
  borderClass: string;
}) {
  return (
    <View
      className={`flex-1 min-w-[30%] rounded-xl bg-white border border-slate-200 border-l-4 ${borderClass} p-3`}
    >
      <Text className="text-[10px] uppercase tracking-wide text-slate-500 font-semibold">
        {label}
      </Text>
      <Text className="text-2xl font-bold text-slate-900 mt-1">{value}</Text>
      {sub ? (
        <Text className="text-[10px] text-slate-500 mt-0.5" numberOfLines={1}>
          {sub}
        </Text>
      ) : null}
    </View>
  );
}

function StatusDonut({
  data,
  total,
}: {
  data: { status: TaskStatus; value: number }[];
  total: number;
}) {
  const radius = (DONUT_SIZE - DONUT_STROKE) / 2;
  const circumference = 2 * Math.PI * radius;
  let cursor = 0;

  return (
    <View className="relative items-center justify-center">
      <Svg width={DONUT_SIZE} height={DONUT_SIZE}>
        <G
          rotation={-90}
          originX={DONUT_SIZE / 2}
          originY={DONUT_SIZE / 2}
        >
          <Circle
            cx={DONUT_SIZE / 2}
            cy={DONUT_SIZE / 2}
            r={radius}
            stroke="#e2e8f0"
            strokeWidth={DONUT_STROKE}
            fill="transparent"
          />
          {data.map((d) => {
            const fraction = d.value / total;
            const dash = fraction * circumference;
            const gap = circumference - dash;
            const offset = -cursor;
            cursor += dash;
            return (
              <Circle
                key={d.status}
                cx={DONUT_SIZE / 2}
                cy={DONUT_SIZE / 2}
                r={radius}
                stroke={STATUS_COLORS[d.status]}
                strokeWidth={DONUT_STROKE}
                strokeDasharray={`${dash} ${gap}`}
                strokeDashoffset={offset}
                strokeLinecap="butt"
                fill="transparent"
              />
            );
          })}
        </G>
      </Svg>
      <View className="absolute items-center">
        <Text className="text-3xl font-bold text-slate-900">{total}</Text>
        <Text className="text-[10px] uppercase tracking-wide text-slate-500 font-semibold">
          {t("dashboard.totalLabel")}
        </Text>
      </View>
    </View>
  );
}
