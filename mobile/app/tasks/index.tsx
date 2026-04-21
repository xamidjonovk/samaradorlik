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
import { router } from "expo-router";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { Task, TaskPriority, TaskStatus } from "@hokimiyat/shared/types";
import { tasksApi } from "../../src/lib/api";
import {
  STATUS_BG,
  STATUS_FG,
  STATUS_LABEL,
} from "../../src/lib/taskTransitions";
import {
  PRIORITY_BG,
  PRIORITY_FG,
  PRIORITY_LABEL,
  PRIORITY_ORDER,
} from "../../src/lib/taskLabels";
import { useDebounce } from "../../src/lib/useDebounce";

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

function formatDeadline(iso?: string) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleDateString("uz-UZ", {
    day: "numeric",
    month: "short",
  });
}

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

  const { data, isLoading, isFetching, refetch } = useQuery({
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
    <View className="flex-1 bg-white">
      <View className="px-4 pt-4 pb-2 gap-3 border-b border-slate-200">
        <View className="flex-row items-center justify-between">
          <Text className="text-xl font-bold text-slate-900">Topshiriqlar</Text>
          <Text className="text-xs text-slate-500">
            Jami: {total} · {items.length}
          </Text>
        </View>

        <TextInput
          value={searchRaw}
          onChangeText={setSearchRaw}
          placeholder="Qidiruv..."
          placeholderTextColor="#94a3b8"
          className="h-10 rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900"
        />

        <View className="flex-row flex-wrap gap-1.5">
          <Chip
            label="Barchasi"
            active={status === null}
            onPress={() => setStatus(null)}
          />
          {STATUS_CHIPS.map((s) => (
            <Chip
              key={s}
              label={STATUS_LABEL[s]}
              active={status === s}
              activeBg={STATUS_BG[s]}
              activeFg={STATUS_FG[s]}
              onPress={() => setStatus(status === s ? null : s)}
            />
          ))}
        </View>

        <View className="flex-row flex-wrap gap-1.5">
          <Chip
            label="Muhimlik"
            active={priority === null}
            onPress={() => setPriority(null)}
          />
          {PRIORITY_CHIPS.map((p) => (
            <Chip
              key={p}
              label={PRIORITY_LABEL[p]}
              active={priority === p}
              activeBg={PRIORITY_BG[p]}
              activeFg={PRIORITY_FG[p]}
              onPress={() => setPriority(priority === p ? null : p)}
            />
          ))}
        </View>
      </View>

      {isLoading ? (
        <View className="flex-1 items-center justify-center">
          <ActivityIndicator />
        </View>
      ) : (
        <FlatList
          data={items}
          keyExtractor={(t) => t.id}
          contentContainerClassName="p-3"
          ItemSeparatorComponent={() => <View className="h-2" />}
          refreshControl={
            <RefreshControl refreshing={isFetching && !isLoading} onRefresh={() => refetch()} />
          }
          ListEmptyComponent={
            <View className="items-center py-12">
              <Text className="text-sm text-slate-500">Topshiriq topilmadi</Text>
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
          : "bg-white border-slate-300"
      }`}
    >
      <Text
        className={`text-xs font-medium ${
          active ? (activeFg ?? "text-white") : "text-slate-700"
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
      className={`rounded-lg border p-3 active:bg-slate-50 ${
        isOverdue ? "border-rose-300 bg-rose-50" : "border-slate-200 bg-white"
      }`}
    >
      <Text className="text-[15px] font-semibold text-slate-900" numberOfLines={2}>
        {task.title}
      </Text>

      <View className="flex-row flex-wrap gap-1.5 mt-2">
        <Pill bg={STATUS_BG[task.status]} fg={STATUS_FG[task.status]}>
          {STATUS_LABEL[task.status]}
        </Pill>
        <Pill bg={PRIORITY_BG[task.priority]} fg={PRIORITY_FG[task.priority]}>
          {PRIORITY_LABEL[task.priority]}
        </Pill>
        {task.active_blocker_count > 0 && (
          <Pill bg="bg-rose-100" fg="text-rose-700">
            ⚠ {task.active_blocker_count} bloker
          </Pill>
        )}
      </View>

      <View className="flex-row items-center justify-between mt-2">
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
        <Text
          className={`text-xs font-mono ${
            isOverdue ? "text-rose-700 font-bold" : "text-slate-500"
          }`}
        >
          {formatDeadline(task.deadline)}
        </Text>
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
