import { useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  Dimensions,
  FlatList,
  Pressable,
  Text,
  View,
  type NativeScrollEvent,
  type NativeSyntheticEvent,
} from "react-native";
import { router } from "expo-router";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { Task, TaskPriority, TaskStatus } from "@hokimiyat/shared/types";
import { tasksApi } from "../src/lib/api";
import { formatDeadline } from "../src/lib/format";
import {
  STATUS_BG,
  STATUS_FG,
  statusLabel,
} from "../src/lib/taskTransitions";
import { priorityLabel } from "../src/lib/taskLabels";
import { t } from "../src/i18n";

interface TasksResponse {
  total: number;
  page: number;
  page_size: number;
  items: Task[];
}

const COLUMNS: TaskStatus[] = [
  "assigned",
  "in_progress",
  "blocker",
  "review",
  "done",
];

const PRIORITY_STRIPE: Record<TaskPriority, string> = {
  high: "bg-rose-500",
  medium: "bg-amber-500",
  low: "bg-emerald-500",
};

const COLUMN_GAP = 12;

export default function KanbanScreen() {
  const { width } = Dimensions.get("window");
  const columnWidth = width - 32;
  const snap = columnWidth + COLUMN_GAP;

  const [activeIdx, setActiveIdx] = useState(0);
  const listRef = useRef<FlatList<TaskStatus>>(null);

  const { data, isLoading, isFetching, refetch } = useQuery({
    queryKey: ["tasks", "kanban"],
    queryFn: () =>
      tasksApi
        .list({ page: 1, page_size: 500 })
        .then((r) => r.data as TasksResponse),
    placeholderData: keepPreviousData,
  });

  const grouped = useMemo(() => {
    const m = new Map<TaskStatus, Task[]>();
    for (const s of COLUMNS) m.set(s, []);
    for (const x of data?.items ?? []) {
      const arr = m.get(x.status);
      if (arr) arr.push(x);
    }
    for (const [, arr] of m) {
      arr.sort((a, b) => {
        const av = a.deadline ? new Date(a.deadline).getTime() : Infinity;
        const bv = b.deadline ? new Date(b.deadline).getTime() : Infinity;
        return av - bv;
      });
    }
    return m;
  }, [data]);

  function onScroll(e: NativeSyntheticEvent<NativeScrollEvent>) {
    const x = e.nativeEvent.contentOffset.x;
    const idx = Math.round(x / snap);
    if (idx !== activeIdx && idx >= 0 && idx < COLUMNS.length) setActiveIdx(idx);
  }

  function scrollTo(i: number) {
    setActiveIdx(i);
    listRef.current?.scrollToOffset({ offset: i * snap, animated: true });
  }

  if (isLoading) {
    return (
      <View className="flex-1 items-center justify-center bg-slate-50">
        <ActivityIndicator size="large" color="#4f46e5" />
      </View>
    );
  }

  return (
    <View className="flex-1 bg-slate-50">
      <View className="bg-white px-2 py-2 border-b border-slate-200 flex-row">
        {COLUMNS.map((s, i) => {
          const count = grouped.get(s)?.length ?? 0;
          const active = i === activeIdx;
          return (
            <Pressable
              key={s}
              onPress={() => scrollTo(i)}
              className={`flex-1 px-2 py-1.5 rounded-lg mx-0.5 ${
                active ? "bg-slate-900" : "bg-transparent"
              } active:bg-slate-200`}
            >
              <Text
                numberOfLines={1}
                className={`text-[11px] font-semibold text-center ${
                  active ? "text-white" : "text-slate-600"
                }`}
              >
                {statusLabel(s)}
              </Text>
              <Text
                className={`text-[10px] text-center ${
                  active ? "text-slate-300" : "text-slate-400"
                }`}
              >
                {count}
              </Text>
            </Pressable>
          );
        })}
      </View>

      <FlatList
        ref={listRef}
        horizontal
        data={COLUMNS}
        keyExtractor={(s) => s}
        pagingEnabled={false}
        snapToInterval={snap}
        snapToAlignment="start"
        decelerationRate="fast"
        showsHorizontalScrollIndicator={false}
        onScroll={onScroll}
        scrollEventThrottle={16}
        contentContainerStyle={{ paddingHorizontal: 16 }}
        ItemSeparatorComponent={() => <View style={{ width: COLUMN_GAP }} />}
        renderItem={({ item: status }) => (
          <Column
            status={status}
            tasks={grouped.get(status) ?? []}
            width={columnWidth}
            refreshing={isFetching && !isLoading}
            onRefresh={refetch}
          />
        )}
      />
    </View>
  );
}

function Column({
  status,
  tasks,
  width,
  refreshing,
  onRefresh,
}: {
  status: TaskStatus;
  tasks: Task[];
  width: number;
  refreshing: boolean;
  onRefresh: () => void;
}) {
  return (
    <View style={{ width }} className="pt-3">
      <View className="flex-row items-center mb-2 px-1">
        <View className={`px-2 py-0.5 rounded-full ${STATUS_BG[status]}`}>
          <Text className={`text-[11px] font-semibold ${STATUS_FG[status]}`}>
            {statusLabel(status)}
          </Text>
        </View>
        <Text className="ml-2 text-xs text-slate-500">
          {t("kanban.count", { count: tasks.length })}
        </Text>
      </View>
      <FlatList
        data={tasks}
        keyExtractor={(x) => x.id}
        contentContainerClassName="gap-2 pb-10"
        refreshing={refreshing}
        onRefresh={onRefresh}
        ListEmptyComponent={
          <View className="items-center py-10">
            <Text className="text-xs text-slate-500">{t("kanban.empty")}</Text>
          </View>
        }
        renderItem={({ item }) => <KanbanCard task={item} />}
      />
    </View>
  );
}

function KanbanCard({ task }: { task: Task }) {
  const overdue =
    !!task.deadline &&
    new Date(task.deadline) < new Date() &&
    task.status !== "done";
  const soon =
    !!task.deadline &&
    !overdue &&
    new Date(task.deadline).getTime() - Date.now() < 24 * 60 * 60 * 1000;

  return (
    <Pressable
      onPress={() => router.push(`/tasks/${task.id}`)}
      className="flex-row rounded-xl bg-white border border-slate-200 overflow-hidden active:bg-slate-50"
    >
      <View className={`w-1 ${PRIORITY_STRIPE[task.priority]}`} />
      <View className="flex-1 p-3">
        <Text
          className="text-[14px] font-semibold text-slate-900 leading-5"
          numberOfLines={2}
        >
          {task.title}
        </Text>
        <View className="flex-row items-center gap-1.5 mt-2 flex-wrap">
          <View className="px-1.5 py-0.5 rounded-full bg-slate-100">
            <Text className="text-[10px] font-medium text-slate-600">
              {priorityLabel(task.priority)}
            </Text>
          </View>
          {task.type === "urgent" ? (
            <View className="px-1.5 py-0.5 rounded-full bg-rose-100">
              <Text className="text-[10px] font-semibold text-rose-700">
                ⚡ {t("kanban.urgent")}
              </Text>
            </View>
          ) : null}
          {task.active_blocker_count > 0 ? (
            <View className="px-1.5 py-0.5 rounded-full bg-rose-100">
              <Text className="text-[10px] font-medium text-rose-700">
                ⚠ {task.active_blocker_count}
              </Text>
            </View>
          ) : null}
          <View className="flex-1" />
          <Text
            className={`text-[11px] font-medium ${
              overdue
                ? "text-rose-600"
                : soon
                  ? "text-amber-600"
                  : "text-slate-500"
            }`}
          >
            {overdue ? "⚠ " : soon ? "⏰ " : ""}
            {formatDeadline(task.deadline)}
          </Text>
        </View>
        {task.assignees.length > 0 ? (
          <View className="flex-row mt-2">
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
            {task.assignees.length > 3 ? (
              <View className="w-6 h-6 rounded-full bg-slate-200 items-center justify-center border-2 border-white -mr-1.5">
                <Text className="text-[10px] font-semibold text-slate-700">
                  +{task.assignees.length - 3}
                </Text>
              </View>
            ) : null}
          </View>
        ) : null}
      </View>
    </Pressable>
  );
}
