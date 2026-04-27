import { useEffect, useMemo, useRef, useState } from "react";
import {
  Dimensions,
  FlatList,
  Modal,
  Pressable,
  Text,
  TextInput,
  View,
  type NativeScrollEvent,
  type NativeSyntheticEvent,
} from "react-native";
import {
  ErrorState,
  LoadingState,
  ScreenErrorBoundary,
  extractErrorMessage,
} from "../src/components/ScreenStatus";
import { router } from "expo-router";
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { Gesture, GestureDetector } from "react-native-gesture-handler";
import Animated, {
  runOnJS,
  useAnimatedReaction,
  useAnimatedStyle,
  useSharedValue,
} from "react-native-reanimated";
import type {
  KanbanSort,
  KanbanViewConfig,
  SavedView,
  Task,
  TaskPriority,
  TaskStatus,
  TaskType,
} from "@hokimiyat/shared/types";
import { savedViewsApi, tasksApi } from "../src/lib/api";
import { formatDeadline } from "../src/lib/format";
import {
  STATUS_BG,
  STATUS_FG,
  canTransition,
  statusLabel,
  transitionNeedsReason,
} from "../src/lib/taskTransitions";
import { priorityLabel } from "../src/lib/taskLabels";
import {
  DEFAULT_VIEW_CONFIG,
  KANBAN_COLUMNS,
  applyFilters,
  normalizeViewConfig,
  sortTasks,
  viewConfigEqual,
} from "../src/lib/kanbanFilters";
import { t } from "../src/i18n";

interface TasksResponse {
  total: number;
  page: number;
  page_size: number;
  items: Task[];
}

const PRIORITY_STRIPE: Record<TaskPriority, string> = {
  high: "bg-rose-500",
  medium: "bg-amber-500",
  low: "bg-emerald-500",
};

const COLUMN_GAP = 12;
const EDGE_ZONE = 56;
const EDGE_INTERVAL_MS = 650;
const SORT_CYCLE: KanbanSort[] = ["priority", "deadline", "created_at"];
const PRIORITY_CYCLE: (TaskPriority | null)[] = [null, "high", "medium", "low"];
const TYPE_CYCLE: (TaskType | null)[] = [
  null,
  "simple",
  "linked",
  "urgent",
  "recurring",
  "team",
];

function sortLabel(s: KanbanSort): string {
  if (s === "deadline") return t("kanban.sortDeadline");
  if (s === "created_at") return t("kanban.sortCreated");
  return t("kanban.sortPriority");
}

function priorityChipLabel(p: TaskPriority | null): string {
  return p ? priorityLabel(p) : t("kanban.priorityAll");
}

function typeChipLabel(tp: TaskType | null): string {
  if (!tp) return t("kanban.typeAll");
  if (tp === "simple") return t("kanban.typeSimple");
  if (tp === "linked") return t("kanban.typeLinked");
  if (tp === "urgent") return t("kanban.typeUrgent");
  if (tp === "recurring") return t("kanban.typeRecurring");
  return t("kanban.typeTeam");
}

function nextInCycle<T>(arr: readonly T[], curr: T): T {
  const i = arr.indexOf(curr);
  return arr[(i + 1) % arr.length] as T;
}

export default function KanbanScreen() {
  return (
    <ScreenErrorBoundary>
      <KanbanScreenInner />
    </ScreenErrorBoundary>
  );
}

function KanbanScreenInner() {
  const { width: rawWidth } = Dimensions.get("window");
  // Dimensions can return 0 on first mount under New Arch — fall back so
  // FlatList horizontal snap doesn't get NaN/negative geometry and freeze.
  const width = rawWidth > 0 ? rawWidth : 360;
  const columnWidth = Math.max(0, width - 32);
  const snap = columnWidth + COLUMN_GAP;
  const qc = useQueryClient();

  const [config, setConfig] = useState<KanbanViewConfig>(DEFAULT_VIEW_CONFIG);
  const [activeViewId, setActiveViewId] = useState<string | null>(null);
  const [activeIdx, setActiveIdx] = useState(0);
  const [viewsOpen, setViewsOpen] = useState(false);
  const [columnsOpen, setColumnsOpen] = useState(false);
  const [saveOpen, setSaveOpen] = useState(false);
  const [saveName, setSaveName] = useState("");
  const [saveError, setSaveError] = useState<string | null>(null);
  const [moveError, setMoveError] = useState<string | null>(null);
  const [draggingTask, setDraggingTask] = useState<Task | null>(null);
  const [edgeDirJS, setEdgeDirJS] = useState(0);
  const listRef = useRef<FlatList<TaskStatus>>(null);
  const moveErrorTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const dragX = useSharedValue(0);
  const dragY = useSharedValue(0);
  const dragging = useSharedValue(0);
  const edgeDir = useSharedValue(0);

  const { data, isLoading, isFetching, refetch, isError, error } = useQuery({
    queryKey: ["tasks", "kanban"],
    queryFn: () =>
      tasksApi
        .list({ page: 1, page_size: 500 })
        .then((r) => r.data as TasksResponse),
    placeholderData: keepPreviousData,
  });

  const { data: views = [] } = useQuery({
    queryKey: ["saved-views", "kanban"],
    queryFn: () =>
      savedViewsApi.list("kanban").then((r) => r.data as SavedView[]),
  });

  const norm = useMemo(() => normalizeViewConfig(config), [config]);
  const visibleColumns = useMemo(
    () =>
      KANBAN_COLUMNS.filter((s) => norm.visible_columns.includes(s)),
    [norm.visible_columns],
  );

  const grouped = useMemo(() => {
    const filtered = applyFilters(data?.items ?? [], norm);
    const m = new Map<TaskStatus, Task[]>();
    for (const s of visibleColumns) {
      m.set(
        s,
        sortTasks(
          filtered.filter((x) => x.status === s),
          norm.sort,
        ),
      );
    }
    return m;
  }, [data, norm, visibleColumns]);

  const activeView = views.find((v) => v.id === activeViewId) ?? null;
  const isDirty = activeView
    ? !viewConfigEqual(normalizeViewConfig(activeView.config), norm)
    : false;
  const filtersActive =
    !!norm.filters.priority || !!norm.filters.type || !!norm.filters.search;

  useEffect(() => {
    if (activeIdx >= visibleColumns.length) {
      setActiveIdx(0);
      listRef.current?.scrollToOffset({ offset: 0, animated: false });
    }
  }, [visibleColumns.length, activeIdx]);

  const updateMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: TaskStatus }) =>
      tasksApi.updateStatus(id, status),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err: unknown) => {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? t("kanban.moveError");
      flashMoveError(detail);
    },
  });

  const createViewMutation = useMutation({
    mutationFn: (name: string) =>
      savedViewsApi
        .create({ name, scope: "kanban", config: norm })
        .then((r) => r.data as SavedView),
    onSuccess: (v) => {
      qc.invalidateQueries({ queryKey: ["saved-views", "kanban"] });
      setActiveViewId(v.id);
      setSaveOpen(false);
      setSaveName("");
      setSaveError(null);
    },
    onError: (err: unknown) => {
      const e = err as {
        response?: { status?: number; data?: { detail?: string } };
      };
      if (e.response?.status === 409) {
        setSaveError(t("kanban.saveDuplicate"));
      } else {
        setSaveError(e.response?.data?.detail ?? t("kanban.saveError"));
      }
    },
  });

  const updateViewMutation = useMutation({
    mutationFn: () => {
      if (!activeView) throw new Error("no view");
      return savedViewsApi
        .update(activeView.id, { config: norm })
        .then((r) => r.data as SavedView);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["saved-views", "kanban"] });
    },
  });

  const deleteViewMutation = useMutation({
    mutationFn: (id: string) => savedViewsApi.remove(id),
    onSuccess: (_, id) => {
      qc.invalidateQueries({ queryKey: ["saved-views", "kanban"] });
      if (activeViewId === id) {
        setActiveViewId(null);
        setConfig(DEFAULT_VIEW_CONFIG);
      }
    },
  });

  function flashMoveError(msg: string) {
    setMoveError(msg);
    if (moveErrorTimer.current) clearTimeout(moveErrorTimer.current);
    moveErrorTimer.current = setTimeout(() => setMoveError(null), 2400);
  }

  function applyView(v: SavedView | null) {
    if (!v) {
      setActiveViewId(null);
      setConfig(DEFAULT_VIEW_CONFIG);
    } else {
      setActiveViewId(v.id);
      setConfig(normalizeViewConfig(v.config));
    }
    setViewsOpen(false);
  }

  function onScroll(e: NativeSyntheticEvent<NativeScrollEvent>) {
    const x = e.nativeEvent.contentOffset.x;
    const idx = Math.round(x / snap);
    if (idx !== activeIdx && idx >= 0 && idx < visibleColumns.length) {
      setActiveIdx(idx);
    }
  }

  function scrollTo(i: number) {
    const clamped = Math.max(0, Math.min(visibleColumns.length - 1, i));
    setActiveIdx(clamped);
    listRef.current?.scrollToOffset({
      offset: clamped * snap,
      animated: true,
    });
  }

  // Auto-page when finger lingers near horizontal edges during drag.
  useEffect(() => {
    if (!draggingTask || edgeDirJS === 0) return;
    const id = setInterval(() => {
      setActiveIdx((curr) => {
        const next = Math.max(
          0,
          Math.min(visibleColumns.length - 1, curr + edgeDirJS),
        );
        if (next === curr) return curr;
        listRef.current?.scrollToOffset({
          offset: next * snap,
          animated: true,
        });
        return next;
      });
    }, EDGE_INTERVAL_MS);
    return () => clearInterval(id);
  }, [draggingTask, edgeDirJS, visibleColumns.length, snap]);

  useAnimatedReaction(
    () => edgeDir.value,
    (v, prev) => {
      if (v !== prev) runOnJS(setEdgeDirJS)(v);
    },
  );

  function beginDrag(task: Task, x: number, y: number) {
    setMoveError(null);
    setDraggingTask(task);
    dragX.value = x;
    dragY.value = y;
  }

  function endDrag() {
    const task = draggingTask;
    setDraggingTask(null);
    setEdgeDirJS(0);
    if (!task) return;
    const target = visibleColumns[activeIdx];
    if (!target || target === task.status) return;
    if (
      !canTransition(task.status, target) ||
      transitionNeedsReason(task.status, target)
    ) {
      flashMoveError(t("kanban.moveInvalid"));
      return;
    }
    updateMutation.mutate({ id: task.id, status: target });
  }

  function buildCardGesture(task: Task) {
    const longPress = Gesture.LongPress()
      .minDuration(320)
      .onStart((e) => {
        "worklet";
        dragging.value = 1;
        dragX.value = e.absoluteX;
        dragY.value = e.absoluteY;
        runOnJS(beginDrag)(task, e.absoluteX, e.absoluteY);
      });
    const pan = Gesture.Pan()
      .activateAfterLongPress(320)
      .onUpdate((e) => {
        "worklet";
        dragX.value = e.absoluteX;
        dragY.value = e.absoluteY;
        let dir = 0;
        if (e.absoluteX > width - EDGE_ZONE) dir = 1;
        else if (e.absoluteX < EDGE_ZONE) dir = -1;
        if (edgeDir.value !== dir) edgeDir.value = dir;
      })
      .onEnd(() => {
        "worklet";
        runOnJS(endDrag)();
      })
      .onFinalize(() => {
        "worklet";
        dragging.value = 0;
        edgeDir.value = 0;
      });
    return Gesture.Simultaneous(longPress, pan);
  }

  const ghostStyle = useAnimatedStyle(() => ({
    opacity: dragging.value,
    transform: [
      { translateX: dragX.value - columnWidth / 2 },
      { translateY: dragY.value - 40 },
    ],
  }));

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

  const targetStatus = visibleColumns[activeIdx];
  const dropOK =
    !!draggingTask &&
    !!targetStatus &&
    targetStatus !== draggingTask.status &&
    canTransition(draggingTask.status, targetStatus) &&
    !transitionNeedsReason(draggingTask.status, targetStatus);
  const dropBad =
    !!draggingTask &&
    !!targetStatus &&
    targetStatus !== draggingTask.status &&
    !dropOK;

  return (
    <View className="flex-1 bg-slate-50">
      <ViewBar
        config={norm}
        onConfigChange={setConfig}
        activeView={activeView}
        isDirty={isDirty}
        filtersActive={filtersActive}
        onOpenViews={() => setViewsOpen(true)}
        onOpenColumns={() => setColumnsOpen(true)}
        onOpenSave={() => {
          setSaveName("");
          setSaveError(null);
          setSaveOpen(true);
        }}
        onClear={() => setConfig(DEFAULT_VIEW_CONFIG)}
      />

      {moveError ? (
        <View className="mx-3 mt-1 mb-1 px-3 py-2 rounded-md bg-rose-100 border border-rose-200">
          <Text className="text-rose-800 text-xs font-medium">{moveError}</Text>
        </View>
      ) : null}

      <View className="bg-white px-2 py-2 border-b border-slate-200 flex-row">
        {visibleColumns.map((s, i) => {
          const count = grouped.get(s)?.length ?? 0;
          const active = i === activeIdx;
          const isTarget = !!draggingTask && active;
          return (
            <Pressable
              key={s}
              onPress={() => scrollTo(i)}
              className={`flex-1 px-2 py-1.5 rounded-lg mx-0.5 ${
                isTarget && dropOK
                  ? "bg-emerald-600"
                  : isTarget && dropBad
                    ? "bg-rose-600"
                    : active
                      ? "bg-slate-900"
                      : "bg-transparent"
              } active:bg-slate-200`}
            >
              <Text
                numberOfLines={1}
                className={`text-[11px] font-semibold text-center ${
                  active || isTarget ? "text-white" : "text-slate-600"
                }`}
              >
                {statusLabel(s)}
              </Text>
              <Text
                className={`text-[10px] text-center ${
                  active || isTarget ? "text-slate-200" : "text-slate-400"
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
        data={visibleColumns}
        keyExtractor={(s) => s}
        pagingEnabled={false}
        snapToInterval={snap}
        snapToAlignment="start"
        decelerationRate="fast"
        showsHorizontalScrollIndicator={false}
        scrollEnabled={!draggingTask}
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
            buildGesture={buildCardGesture}
            draggingId={draggingTask?.id ?? null}
          />
        )}
      />

      {/* Floating drag ghost */}
      <Animated.View
        pointerEvents="none"
        style={[
          {
            position: "absolute",
            left: 0,
            top: 0,
            width: columnWidth,
          },
          ghostStyle,
        ]}
      >
        {draggingTask ? <KanbanCard task={draggingTask} ghost /> : null}
      </Animated.View>

      <ViewsModal
        open={viewsOpen}
        onClose={() => setViewsOpen(false)}
        views={views}
        activeView={activeView}
        isDirty={isDirty}
        onApply={applyView}
        onDelete={(id) => deleteViewMutation.mutate(id)}
        onUpdateActive={() => updateViewMutation.mutate()}
        onSaveCurrent={() => {
          setViewsOpen(false);
          setSaveName("");
          setSaveError(null);
          setSaveOpen(true);
        }}
      />

      <ColumnsModal
        open={columnsOpen}
        onClose={() => setColumnsOpen(false)}
        visible={norm.visible_columns}
        onToggle={(s) => {
          const next = norm.visible_columns.includes(s)
            ? norm.visible_columns.filter((x) => x !== s)
            : [...norm.visible_columns, s];
          if (next.length === 0) return;
          setConfig({ ...norm, visible_columns: next });
        }}
      />

      <SaveViewModal
        open={saveOpen}
        name={saveName}
        error={saveError}
        pending={createViewMutation.isPending}
        onChangeName={(v) => {
          setSaveName(v);
          setSaveError(null);
        }}
        onCancel={() => setSaveOpen(false)}
        onSave={() => createViewMutation.mutate(saveName.trim())}
      />
    </View>
  );
}

function ViewBar({
  config,
  onConfigChange,
  activeView,
  isDirty,
  filtersActive,
  onOpenViews,
  onOpenColumns,
  onOpenSave,
  onClear,
}: {
  config: Required<KanbanViewConfig>;
  onConfigChange: (next: KanbanViewConfig) => void;
  activeView: SavedView | null;
  isDirty: boolean;
  filtersActive: boolean;
  onOpenViews: () => void;
  onOpenColumns: () => void;
  onOpenSave: () => void;
  onClear: () => void;
}) {
  const cyclePriority = () =>
    onConfigChange({
      ...config,
      filters: {
        ...config.filters,
        priority: nextInCycle(PRIORITY_CYCLE, config.filters.priority ?? null),
      },
    });
  const cycleType = () =>
    onConfigChange({
      ...config,
      filters: {
        ...config.filters,
        type: nextInCycle(TYPE_CYCLE, config.filters.type ?? null),
      },
    });
  const cycleSort = () =>
    onConfigChange({ ...config, sort: nextInCycle(SORT_CYCLE, config.sort) });

  return (
    <View className="bg-white px-3 pt-2 pb-2 border-b border-slate-200">
      <View className="flex-row items-center gap-1.5">
        <Pressable
          onPress={onOpenViews}
          className="flex-row items-center px-2.5 py-1.5 rounded-full bg-slate-100 active:bg-slate-200 max-w-[44%]"
        >
          <Text className="text-[11px]">🔖 </Text>
          <Text
            numberOfLines={1}
            className="text-[12px] font-semibold text-slate-800"
          >
            {activeView ? activeView.name : t("kanban.savedViewsDefault")}
            {isDirty ? " *" : ""}
          </Text>
          <Text className="text-[10px] text-slate-400 ml-1">▾</Text>
        </Pressable>

        <Pressable
          onPress={cycleSort}
          className="px-2.5 py-1.5 rounded-full bg-slate-100 active:bg-slate-200"
        >
          <Text className="text-[11px] font-semibold text-slate-800">
            ↕ {sortLabel(config.sort)}
          </Text>
        </Pressable>

        <Pressable
          onPress={onOpenColumns}
          className="px-2.5 py-1.5 rounded-full bg-slate-100 active:bg-slate-200"
        >
          <Text className="text-[11px] font-semibold text-slate-800">
            {t("kanban.columns")} ({config.visible_columns.length})
          </Text>
        </Pressable>

        <Pressable
          onPress={onOpenSave}
          className="px-2.5 py-1.5 rounded-full bg-indigo-100 active:bg-indigo-200 ml-auto"
        >
          <Text className="text-[11px] font-semibold text-indigo-700">
            {t("kanban.save")}
          </Text>
        </Pressable>
      </View>

      <View className="flex-row items-center gap-1.5 mt-1.5">
        <View className="flex-row items-center bg-slate-100 rounded-lg px-2 flex-1">
          <Text className="text-[11px] text-slate-500">🔍 </Text>
          <TextInput
            value={config.filters.search ?? ""}
            onChangeText={(v) =>
              onConfigChange({
                ...config,
                filters: { ...config.filters, search: v },
              })
            }
            placeholder={t("kanban.search")}
            placeholderTextColor="#94a3b8"
            className="flex-1 text-[12px] text-slate-800 py-1.5"
          />
        </View>

        <Pressable
          onPress={cyclePriority}
          className={`px-2.5 py-1.5 rounded-full ${
            config.filters.priority ? "bg-rose-100" : "bg-slate-100"
          } active:opacity-70`}
        >
          <Text
            className={`text-[11px] font-semibold ${
              config.filters.priority ? "text-rose-700" : "text-slate-700"
            }`}
          >
            {priorityChipLabel(config.filters.priority ?? null)}
          </Text>
        </Pressable>

        <Pressable
          onPress={cycleType}
          className={`px-2.5 py-1.5 rounded-full ${
            config.filters.type ? "bg-amber-100" : "bg-slate-100"
          } active:opacity-70`}
        >
          <Text
            className={`text-[11px] font-semibold ${
              config.filters.type ? "text-amber-800" : "text-slate-700"
            }`}
          >
            {typeChipLabel(config.filters.type ?? null)}
          </Text>
        </Pressable>

        {filtersActive ? (
          <Pressable
            onPress={onClear}
            className="px-2 py-1.5 rounded-full bg-slate-100 active:bg-slate-200"
          >
            <Text className="text-[11px] font-semibold text-slate-700">×</Text>
          </Pressable>
        ) : null}
      </View>
    </View>
  );
}

function ViewsModal({
  open,
  onClose,
  views,
  activeView,
  isDirty,
  onApply,
  onDelete,
  onUpdateActive,
  onSaveCurrent,
}: {
  open: boolean;
  onClose: () => void;
  views: SavedView[];
  activeView: SavedView | null;
  isDirty: boolean;
  onApply: (v: SavedView | null) => void;
  onDelete: (id: string) => void;
  onUpdateActive: () => void;
  onSaveCurrent: () => void;
}) {
  return (
    <Modal
      visible={open}
      transparent
      animationType="fade"
      onRequestClose={onClose}
    >
      <Pressable
        onPress={onClose}
        className="flex-1 bg-black/40 justify-end"
      >
        <Pressable
          onPress={(e) => e.stopPropagation()}
          className="bg-white rounded-t-2xl p-4 max-h-[70%]"
        >
          <Text className="text-base font-bold text-slate-900 mb-3">
            {t("kanban.savedViews")}
          </Text>
          <Pressable
            onPress={() => onApply(null)}
            className="flex-row items-center py-2.5 border-b border-slate-100"
          >
            <Text className="flex-1 text-sm text-slate-800">
              {t("kanban.savedViewsDefault")}
            </Text>
            {!activeView ? (
              <Text className="text-emerald-600 text-sm">✓</Text>
            ) : null}
          </Pressable>
          <FlatList
            data={views}
            keyExtractor={(v) => v.id}
            renderItem={({ item }) => (
              <View className="flex-row items-center py-2.5 border-b border-slate-100">
                <Pressable
                  onPress={() => onApply(item)}
                  className="flex-1 flex-row items-center"
                >
                  <Text
                    numberOfLines={1}
                    className="flex-1 text-sm text-slate-800"
                  >
                    {item.name}
                  </Text>
                  {activeView?.id === item.id ? (
                    <Text className="text-emerald-600 text-sm mr-2">✓</Text>
                  ) : null}
                </Pressable>
                <Pressable
                  onPress={() => onDelete(item.id)}
                  className="px-2 py-1 rounded bg-rose-50 active:bg-rose-100"
                >
                  <Text className="text-rose-700 text-xs">
                    {t("kanban.deleteView")}
                  </Text>
                </Pressable>
              </View>
            )}
            ListEmptyComponent={null}
          />
          {activeView && isDirty ? (
            <Pressable
              onPress={onUpdateActive}
              className="mt-2 py-2.5 rounded-lg bg-emerald-600 active:bg-emerald-700"
            >
              <Text className="text-center text-white text-sm font-semibold">
                {t("kanban.updateView", { name: activeView.name })}
              </Text>
            </Pressable>
          ) : null}
          <Pressable
            onPress={onSaveCurrent}
            className="mt-2 py-2.5 rounded-lg bg-indigo-600 active:bg-indigo-700"
          >
            <Text className="text-center text-white text-sm font-semibold">
              {t("kanban.saveCurrent")}
            </Text>
          </Pressable>
        </Pressable>
      </Pressable>
    </Modal>
  );
}

function ColumnsModal({
  open,
  onClose,
  visible,
  onToggle,
}: {
  open: boolean;
  onClose: () => void;
  visible: TaskStatus[];
  onToggle: (s: TaskStatus) => void;
}) {
  return (
    <Modal
      visible={open}
      transparent
      animationType="fade"
      onRequestClose={onClose}
    >
      <Pressable
        onPress={onClose}
        className="flex-1 bg-black/40 justify-end"
      >
        <Pressable
          onPress={(e) => e.stopPropagation()}
          className="bg-white rounded-t-2xl p-4"
        >
          <Text className="text-base font-bold text-slate-900 mb-3">
            {t("kanban.columns")}
          </Text>
          {KANBAN_COLUMNS.map((s) => {
            const checked = visible.includes(s);
            return (
              <Pressable
                key={s}
                onPress={() => onToggle(s)}
                className="flex-row items-center py-2.5 border-b border-slate-100"
              >
                <View
                  className={`w-5 h-5 rounded border ${
                    checked
                      ? "bg-indigo-600 border-indigo-600"
                      : "bg-white border-slate-300"
                  } items-center justify-center mr-3`}
                >
                  {checked ? (
                    <Text className="text-white text-[11px] font-bold">✓</Text>
                  ) : null}
                </View>
                <Text className="text-sm text-slate-800">{statusLabel(s)}</Text>
              </Pressable>
            );
          })}
        </Pressable>
      </Pressable>
    </Modal>
  );
}

function SaveViewModal({
  open,
  name,
  error,
  pending,
  onChangeName,
  onCancel,
  onSave,
}: {
  open: boolean;
  name: string;
  error: string | null;
  pending: boolean;
  onChangeName: (v: string) => void;
  onCancel: () => void;
  onSave: () => void;
}) {
  return (
    <Modal
      visible={open}
      transparent
      animationType="fade"
      onRequestClose={onCancel}
    >
      <Pressable
        onPress={onCancel}
        className="flex-1 bg-black/40 justify-center px-6"
      >
        <Pressable
          onPress={(e) => e.stopPropagation()}
          className="bg-white rounded-2xl p-4"
        >
          <Text className="text-base font-bold text-slate-900 mb-3">
            {t("kanban.saveTitle")}
          </Text>
          <Text className="text-xs font-semibold text-slate-700 mb-1">
            {t("kanban.saveName")}
          </Text>
          <TextInput
            value={name}
            onChangeText={onChangeName}
            placeholder={t("kanban.saveNamePlaceholder")}
            placeholderTextColor="#94a3b8"
            autoFocus
            className="border border-slate-200 rounded-lg px-3 py-2 text-sm text-slate-800"
          />
          {error ? (
            <Text className="text-rose-700 text-xs mt-2">{error}</Text>
          ) : null}
          <View className="flex-row gap-2 mt-4">
            <Pressable
              onPress={onCancel}
              className="flex-1 py-2.5 rounded-lg bg-slate-100 active:bg-slate-200"
            >
              <Text className="text-center text-slate-800 text-sm font-semibold">
                {t("kanban.cancel")}
              </Text>
            </Pressable>
            <Pressable
              disabled={!name.trim() || pending}
              onPress={onSave}
              className={`flex-1 py-2.5 rounded-lg ${
                !name.trim() || pending
                  ? "bg-indigo-300"
                  : "bg-indigo-600 active:bg-indigo-700"
              }`}
            >
              <Text className="text-center text-white text-sm font-semibold">
                {t("kanban.save")}
              </Text>
            </Pressable>
          </View>
        </Pressable>
      </Pressable>
    </Modal>
  );
}

function Column({
  status,
  tasks,
  width,
  refreshing,
  onRefresh,
  buildGesture,
  draggingId,
}: {
  status: TaskStatus;
  tasks: Task[];
  width: number;
  refreshing: boolean;
  onRefresh: () => void;
  buildGesture: (task: Task) => ReturnType<typeof Gesture.Simultaneous>;
  draggingId: string | null;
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
        contentContainerClassName="gap-2 pb-28"
        refreshing={refreshing}
        onRefresh={onRefresh}
        ListEmptyComponent={
          <View className="items-center py-10">
            <Text className="text-xs text-slate-500">{t("kanban.empty")}</Text>
          </View>
        }
        renderItem={({ item }) => (
          <GestureDetector gesture={buildGesture(item)}>
            <View style={{ opacity: draggingId === item.id ? 0.3 : 1 }}>
              <KanbanCard task={item} />
            </View>
          </GestureDetector>
        )}
      />
    </View>
  );
}

function KanbanCard({ task, ghost = false }: { task: Task; ghost?: boolean }) {
  const overdue =
    !!task.deadline &&
    new Date(task.deadline) < new Date() &&
    task.status !== "done";
  const soon =
    !!task.deadline &&
    !overdue &&
    new Date(task.deadline).getTime() - Date.now() < 24 * 60 * 60 * 1000;

  const inner = (
    <View
      className={`flex-row rounded-xl bg-white border border-slate-200 overflow-hidden ${
        ghost ? "shadow-2xl border-indigo-400" : ""
      }`}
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
    </View>
  );

  if (ghost) return inner;

  return (
    <Pressable
      onPress={() => router.push(`/tasks/${task.id}`)}
      className="active:opacity-90"
    >
      {inner}
    </Pressable>
  );
}
