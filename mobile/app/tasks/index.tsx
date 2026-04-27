import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  Pressable,
  RefreshControl,
  Text,
  TextInput,
  View,
} from "react-native";
import {
  ErrorState,
  extractErrorMessage,
} from "../../src/components/ScreenStatus";
import { router } from "expo-router";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { Task, TaskPriority, TaskStatus } from "@hokimiyat/shared/types";
import { tasksApi } from "../../src/lib/api";
import {
  STATUS_BG,
  STATUS_FG,
  statusLabel,
} from "../../src/lib/taskTransitions";
import {
  PRIORITY_BG,
  PRIORITY_FG,
  PRIORITY_ORDER,
  priorityLabel,
} from "../../src/lib/taskLabels";
import { useDebounce } from "../../src/lib/useDebounce";
import { formatDeadline } from "../../src/lib/format";
import { t } from "../../src/i18n";

const PAGE_SIZE = 50;

interface TasksResponse {
  total: number;
  page: number;
  page_size: number;
  items: Task[];
}

const STATUS_CHIPS: TaskStatus[] = [
  "assigned",
  "in_progress",
  "review",
  "blocker",
  "overdue",
  "done",
];

const PRIORITY_CHIPS: TaskPriority[] = ["high", "medium", "low"];

const PRIORITY_STRIPE: Record<TaskPriority, string> = {
  high: "bg-rose-500",
  medium: "bg-amber-500",
  low: "bg-emerald-500",
};

export default function TasksListScreen() {
  const [status, setStatus] = useState<TaskStatus | null>(null);
  const [priority, setPriority] = useState<TaskPriority | null>(null);
  const [searchRaw, setSearchRaw] = useState("");
  const search = useDebounce(searchRaw, 250);

  const params = useMemo(() => {
    const p: Record<string, unknown> = { page: 1, page_size: PAGE_SIZE };
    if (status) p.status = status;
    if (search.trim()) p.search = search.trim();
    return p;
  }, [status, search]);

  const { data, isLoading, isFetching, refetch, isError, error } = useQuery({
    queryKey: ["tasks", "list", params],
    queryFn: () => tasksApi.list(params).then((r) => r.data as TasksResponse),
    placeholderData: keepPreviousData,
  });

  const items = useMemo(() => {
    const raw = data?.items ?? [];
    const filtered = priority ? raw.filter((t) => t.priority === priority) : raw;
    return [...filtered].sort((a, b) => {
      const av = a.deadline ? new Date(a.deadline).getTime() : Number.POSITIVE_INFINITY;
      const bv = b.deadline ? new Date(b.deadline).getTime() : Number.POSITIVE_INFINITY;
      if (av !== bv) return av - bv;
      return PRIORITY_ORDER[a.priority] - PRIORITY_ORDER[b.priority];
    });
  }, [data, priority]);

  const total = data?.total ?? 0;

  return (
    <View className="flex-1 bg-slate-50">
      <View className="px-4 pt-3 pb-3 bg-white border-b border-slate-200 gap-3">
        <View className="flex-row items-baseline justify-between">
          <Text className="text-xs text-slate-500">
            {t("tasks.list.summary", { total, shown: items.length })}
          </Text>
          {isFetching && !isLoading ? (
            <ActivityIndicator size="small" color="#94a3b8" />
          ) : null}
        </View>

        <TextInput
          value={searchRaw}
          onChangeText={setSearchRaw}
          placeholder={t("tasks.list.search")}
          placeholderTextColor="#94a3b8"
          className="h-10 rounded-xl border border-slate-200 bg-slate-50 px-3 text-sm text-slate-900"
        />

        <View className="flex-row flex-wrap gap-1.5">
          <Chip
            label={t("tasks.list.allStatuses")}
            active={status === null}
            onPress={() => setStatus(null)}
          />
          {STATUS_CHIPS.map((s) => (
            <Chip
              key={s}
              label={statusLabel(s)}
              active={status === s}
              activeBg={STATUS_BG[s]}
              activeFg={STATUS_FG[s]}
              onPress={() => setStatus(status === s ? null : s)}
            />
          ))}
        </View>

        <View className="flex-row flex-wrap gap-1.5">
          {PRIORITY_CHIPS.map((p) => (
            <Chip
              key={p}
              label={priorityLabel(p)}
              active={priority === p}
              activeBg={PRIORITY_BG[p]}
              activeFg={PRIORITY_FG[p]}
              onPress={() => setPriority(priority === p ? null : p)}
            />
          ))}
          {priority !== null && (
            <Chip
              label={t("tasks.list.clearPriority")}
              active={false}
              onPress={() => setPriority(null)}
            />
          )}
        </View>
      </View>

      {isLoading ? (
        <View className="flex-1 items-center justify-center">
          <ActivityIndicator />
        </View>
      ) : isError && !data ? (
        <ErrorState
          detail={extractErrorMessage(error)}
          onRetry={() => refetch()}
        />
      ) : (
        <FlatList
          data={items}
          keyExtractor={(t) => t.id}
          contentContainerClassName="p-3 gap-2 pb-28"
          refreshControl={
            <RefreshControl refreshing={isFetching && !isLoading} onRefresh={() => refetch()} />
          }
          ListEmptyComponent={
            <View className="items-center py-16 px-6">
              <View className="w-14 h-14 rounded-full bg-slate-200 items-center justify-center mb-3">
                <Text className="text-2xl">📋</Text>
              </View>
              <Text className="text-sm font-medium text-slate-700">
                {t("tasks.list.empty")}
              </Text>
              <Text className="text-xs text-slate-500 mt-1 text-center">
                {t("tasks.list.emptyHint")}
              </Text>
            </View>
          }
          renderItem={({ item }) => <TaskRow task={item} />}
        />
      )}
    </View>
  );
}

function Chip({
  label,
  active,
  activeBg,
  activeFg,
  onPress,
}: {
  label: string;
  active: boolean;
  activeBg?: string;
  activeFg?: string;
  onPress: () => void;
}) {
  return (
    <Pressable
      onPress={onPress}
      className={`px-3 py-1.5 rounded-full border ${
        active
          ? `${activeBg ?? "bg-slate-900"} border-transparent`
          : "bg-white border-slate-200"
      }`}
    >
      <Text
        className={`text-xs font-medium ${
          active ? (activeFg ?? "text-white") : "text-slate-600"
        }`}
      >
        {label}
      </Text>
    </Pressable>
  );
}

function TaskRow({ task }: { task: Task }) {
  const isOverdue =
    !!task.deadline && new Date(task.deadline) < new Date() && task.status !== "done";
  return (
    <Pressable
      onPress={() => router.push(`/tasks/${task.id}`)}
      className="flex-row rounded-xl bg-white border border-slate-200 overflow-hidden active:bg-slate-50"
    >
      <View className={`w-1 ${PRIORITY_STRIPE[task.priority]}`} />
      <View className="flex-1 p-3">
        <View className="flex-row items-start justify-between gap-2">
          <Text
            className="flex-1 text-[15px] font-semibold text-slate-900 leading-5"
            numberOfLines={2}
          >
            {task.title}
          </Text>
          <Text
            className={`text-xs font-medium ${
              isOverdue ? "text-rose-600" : "text-slate-500"
            }`}
          >
            {isOverdue ? "⚠ " : ""}
            {formatDeadline(task.deadline)}
          </Text>
        </View>

        <View className="flex-row flex-wrap items-center gap-1.5 mt-2">
          <Pill bg={STATUS_BG[task.status]} fg={STATUS_FG[task.status]}>
            {statusLabel(task.status)}
          </Pill>
          {task.active_blocker_count > 0 && (
            <Pill bg="bg-rose-100" fg="text-rose-700">
              ⚠ {task.active_blocker_count}
            </Pill>
          )}
          <View className="flex-1" />
          <View className="flex-row">
            {task.assignees.slice(0, 3).map((a) => (
              <View
                key={a.user_id}
                className="w-6 h-6 rounded-full bg-indigo-500 items-center justify-center border-2 border-white -mr-1.5"
              >
                <Text className="text-[10px] font-bold text-white">
                  {a.full_name[0]}
                </Text>
              </View>
            ))}
            {task.assignees.length > 3 && (
              <View className="w-6 h-6 rounded-full bg-slate-200 items-center justify-center border-2 border-white -mr-1.5">
                <Text className="text-[10px] font-semibold text-slate-700">
                  +{task.assignees.length - 3}
                </Text>
              </View>
            )}
          </View>
        </View>
      </View>
    </Pressable>
  );
}

function Pill({
  children,
  bg,
  fg,
}: {
  children: React.ReactNode;
  bg: string;
  fg: string;
}) {
  return (
    <View className={`px-2 py-0.5 rounded-full ${bg}`}>
      <Text className={`text-[11px] font-medium ${fg}`}>{children}</Text>
    </View>
  );
}
