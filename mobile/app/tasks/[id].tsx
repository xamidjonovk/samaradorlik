import { useEffect, useMemo, useState } from "react";
import {
  Alert,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View,
} from "react-native";
import {
  ErrorState,
  LoadingState,
  extractErrorMessage,
} from "../../src/components/ScreenStatus";
import { useLocalSearchParams } from "expo-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Task, TaskPriority, TaskStatus } from "@hokimiyat/shared/types";
import { api, tasksApi } from "../../src/lib/api";
import {
  STATUS_BG,
  STATUS_FG,
  STATUS_TRANSITIONS,
  statusLabel,
} from "../../src/lib/taskTransitions";
import {
  PRIORITY_BG,
  PRIORITY_FG,
  priorityLabel,
} from "../../src/lib/taskLabels";
import {
  formatCountdown,
  formatDateTime,
  type CountdownTone,
} from "../../src/lib/format";
import { t } from "../../src/i18n";

const PRIORITY_ACCENT: Record<TaskPriority, string> = {
  high: "bg-rose-500",
  medium: "bg-amber-500",
  low: "bg-emerald-500",
};

const COUNTDOWN_BG: Record<CountdownTone, string> = {
  ok: "bg-emerald-50 border-emerald-200",
  soon: "bg-amber-50 border-amber-200",
  overdue: "bg-rose-50 border-rose-200",
};

const COUNTDOWN_FG: Record<CountdownTone, string> = {
  ok: "text-emerald-700",
  soon: "text-amber-700",
  overdue: "text-rose-700",
};

const QUICK_EXTEND_DAYS = [1, 3, 7, 14];

type TabKey = "goals" | "chat";

function errorDetail(err: unknown, fallback = t("common.error")): string {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
  return detail ?? fallback;
}

export default function TaskDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const qc = useQueryClient();
  const [tab, setTab] = useState<TabKey>("goals");
  const [overduePrompt, setOverduePrompt] = useState<TaskStatus | null>(null);
  const [overdueReason, setOverdueReason] = useState("");
  const [mutationError, setMutationError] = useState<string | null>(null);

  const [showDeadlineForm, setShowDeadlineForm] = useState(false);
  const [extendDays, setExtendDays] = useState<number>(3);
  const [deadlineReason, setDeadlineReason] = useState("");

  // Live tick for countdown — re-render every 30s.
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const h = setInterval(() => setNow(new Date()), 30_000);
    return () => clearInterval(h);
  }, []);

  const { data: task, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["task", id],
    queryFn: () => tasksApi.get(id!).then((r) => r.data as Task),
    enabled: !!id,
  });

  const statusMutation = useMutation({
    mutationFn: (next: TaskStatus) => tasksApi.updateStatus(id!, next),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["task", id] });
      qc.invalidateQueries({ queryKey: ["tasks"] });
      setMutationError(null);
    },
    onError: (err) => setMutationError(errorDetail(err)),
  });

  const deadlineMutation = useMutation({
    mutationFn: (payload: { new_deadline: string; reason: string }) =>
      tasksApi.requestDeadline(id!, payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["task", id] });
      setShowDeadlineForm(false);
      setDeadlineReason("");
      setMutationError(null);
      Alert.alert(
        t("tasks.detail.deadlineSubmittedTitle"),
        t("tasks.detail.deadlineSubmittedMessage"),
      );
    },
    onError: (err) => setMutationError(errorDetail(err)),
  });

  const nextStatuses = useMemo(
    () => (task ? STATUS_TRANSITIONS[task.status] : []),
    [task],
  );

  if (isLoading) {
    return <LoadingState />;
  }

  if (isError || !task) {
    const status = (error as { response?: { status?: number } } | null)
      ?.response?.status;
    const isMissing = status === 404;
    return (
      <ErrorState
        title={isMissing ? t("common.notFound") : t("common.loadError")}
        message={isMissing ? t("common.notFoundHint") : null}
        detail={isMissing ? null : extractErrorMessage(error)}
        onRetry={isMissing ? undefined : () => refetch()}
      />
    );
  }

  const deadline = task.deadline ? new Date(task.deadline) : null;
  const isOverdue = !!deadline && deadline < now && task.status !== "done";
  const countdown = formatCountdown(task.deadline, now);

  function onTransition(next: TaskStatus) {
    setMutationError(null);
    if (next === "overdue" || task?.status === "overdue") {
      setOverduePrompt(next);
      return;
    }
    statusMutation.mutate(next);
  }

  async function submitOverdue() {
    if (!overduePrompt || overdueReason.trim().length < 3) return;
    try {
      await api.post(`/tasks/${id}/status`, {
        status: overduePrompt,
        overdue_reason: overdueReason.trim(),
      });
      qc.invalidateQueries({ queryKey: ["task", id] });
      qc.invalidateQueries({ queryKey: ["tasks"] });
      setOverduePrompt(null);
      setOverdueReason("");
      setMutationError(null);
    } catch (err) {
      setMutationError(errorDetail(err));
    }
  }

  function submitDeadline() {
    if (deadlineReason.trim().length < 3) return;
    const base = deadline ?? new Date();
    const next = new Date(base.getTime() + extendDays * 24 * 60 * 60 * 1000);
    if (next <= new Date()) {
      setMutationError(t("tasks.detail.deadlineInFuture"));
      return;
    }
    deadlineMutation.mutate({
      new_deadline: next.toISOString(),
      reason: deadlineReason.trim(),
    });
  }

  return (
    <ScrollView
      className="flex-1 bg-slate-50"
      contentContainerClassName="pb-10"
    >
      {/* Header card */}
      <View className="px-3 pt-3">
        <View className="rounded-3xl bg-white border border-slate-200 overflow-hidden shadow-sm shadow-black/5">
          <View className="flex-row">
            <View className={`w-1.5 ${PRIORITY_ACCENT[task.priority]}`} />
            <View className="flex-1 px-5 pt-5 pb-4 gap-3">
              <View className="flex-row items-center gap-1.5">
                <Pill bg={STATUS_BG[task.status]} fg={STATUS_FG[task.status]}>
                  {statusLabel(task.status)}
                </Pill>
                <Pill bg={PRIORITY_BG[task.priority]} fg={PRIORITY_FG[task.priority]}>
                  {priorityLabel(task.priority)}
                </Pill>
                {task.active_blocker_count > 0 && (
                  <Pill bg="bg-rose-100" fg="text-rose-700">
                    {t("tasks.detail.blockerCount", {
                      count: task.active_blocker_count,
                    })}
                  </Pill>
                )}
              </View>

              <Text className="text-2xl font-bold text-slate-900 leading-tight">
                {task.title}
              </Text>
            </View>
          </View>
        </View>
      </View>

      {/* Tile row */}
      <View className="px-3 mt-3 flex-row gap-3">
        <DeadlineTile
          deadline={deadline}
          countdown={countdown}
          isOverdue={isOverdue}
        />
        <PeopleTile task={task} />
      </View>

      {/* Goals/Chat segmented toggle */}
      <View className="px-3 mt-4">
        <View className="flex-row p-1 rounded-2xl bg-slate-200/60">
          <SegButton
            label={t("tasks.detail.tabGoals")}
            active={tab === "goals"}
            onPress={() => setTab("goals")}
          />
          <SegButton
            label={t("tasks.detail.tabChat")}
            active={tab === "chat"}
            onPress={() => setTab("chat")}
          />
        </View>
      </View>

      {tab === "chat" ? (
        <ChatPlaceholder />
      ) : (
        <GoalsTab
          task={task}
          nextStatuses={nextStatuses}
          overduePrompt={overduePrompt}
          overdueReason={overdueReason}
          setOverduePrompt={setOverduePrompt}
          setOverdueReason={setOverdueReason}
          onTransition={onTransition}
          statusMutation={statusMutation}
          submitOverdue={submitOverdue}
          showDeadlineForm={showDeadlineForm}
          setShowDeadlineForm={setShowDeadlineForm}
          extendDays={extendDays}
          setExtendDays={setExtendDays}
          deadline={deadline}
          deadlineReason={deadlineReason}
          setDeadlineReason={setDeadlineReason}
          deadlineMutation={deadlineMutation}
          submitDeadline={submitDeadline}
          mutationError={mutationError}
        />
      )}
    </ScrollView>
  );
}

function DeadlineTile({
  deadline,
  countdown,
  isOverdue,
}: {
  deadline: Date | null;
  countdown: ReturnType<typeof formatCountdown>;
  isOverdue: boolean;
}) {
  const tone = countdown?.tone ?? "ok";
  const bg = countdown ? COUNTDOWN_BG[tone] : "bg-slate-50 border-slate-200";
  const fg = countdown ? COUNTDOWN_FG[tone] : "text-slate-500";
  return (
    <View className={`flex-1 rounded-2xl border ${bg} p-3 gap-1.5`}>
      <Text className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
        {t("tasks.detail.tileDeadline")}
      </Text>
      <Text className="text-sm font-semibold text-slate-900" numberOfLines={1}>
        {deadline ? formatDateTime(deadline.toISOString()) : t("tasks.detail.tileNoDeadline")}
      </Text>
      {countdown ? (
        <Text className={`text-xs font-semibold ${fg}`} numberOfLines={1}>
          {isOverdue
            ? t("tasks.detail.countdownPast", { value: countdown.value })
            : t("tasks.detail.countdownLeft", { value: countdown.value })}
        </Text>
      ) : null}
    </View>
  );
}

function PeopleTile({ task }: { task: Task }) {
  const items = task.assignees;
  return (
    <View className="flex-1 rounded-2xl border border-slate-200 bg-white p-3 gap-2">
      <View className="flex-row items-baseline justify-between">
        <Text className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
          {t("tasks.detail.tilePeople")}
        </Text>
        {items.length > 0 ? (
          <Text className="text-[10px] text-slate-500">{items.length}</Text>
        ) : null}
      </View>
      {items.length === 0 ? (
        <Text className="text-xs text-slate-500">
          {t("tasks.detail.tilePeopleEmpty")}
        </Text>
      ) : (
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerClassName="gap-2"
        >
          {items.slice(0, 6).map((a) => (
            <View key={a.user_id} className="items-center w-14">
              <View
                className={`w-9 h-9 rounded-full items-center justify-center ${
                  a.is_responsible ? "bg-indigo-600" : "bg-slate-400"
                }`}
              >
                <Text className="text-xs font-bold text-white">
                  {a.full_name[0]}
                </Text>
              </View>
              <Text
                className="text-[10px] text-slate-700 mt-1"
                numberOfLines={1}
              >
                {a.full_name.split(" ")[0]}
              </Text>
            </View>
          ))}
          {items.length > 6 ? (
            <View className="items-center w-14 justify-start">
              <View className="w-9 h-9 rounded-full bg-slate-200 items-center justify-center">
                <Text className="text-[11px] font-semibold text-slate-700">
                  +{items.length - 6}
                </Text>
              </View>
            </View>
          ) : null}
        </ScrollView>
      )}
    </View>
  );
}

function ChatPlaceholder() {
  return (
    <View className="mx-3 mt-3 rounded-2xl bg-white border border-slate-200 px-5 py-10 items-center">
      <View className="w-12 h-12 rounded-full bg-slate-100 items-center justify-center mb-3">
        <Text className="text-xl">💬</Text>
      </View>
      <Text className="text-sm font-semibold text-slate-700">
        {t("tasks.detail.chatComingSoon")}
      </Text>
      <Text className="text-xs text-slate-500 mt-1 text-center">
        {t("tasks.detail.chatComingSoonHint")}
      </Text>
    </View>
  );
}

interface GoalsTabProps {
  task: Task;
  nextStatuses: TaskStatus[];
  overduePrompt: TaskStatus | null;
  overdueReason: string;
  setOverduePrompt: (s: TaskStatus | null) => void;
  setOverdueReason: (s: string) => void;
  onTransition: (s: TaskStatus) => void;
  statusMutation: { isPending: boolean };
  submitOverdue: () => void;
  showDeadlineForm: boolean;
  setShowDeadlineForm: (b: boolean) => void;
  extendDays: number;
  setExtendDays: (n: number) => void;
  deadline: Date | null;
  deadlineReason: string;
  setDeadlineReason: (s: string) => void;
  deadlineMutation: { isPending: boolean };
  submitDeadline: () => void;
  mutationError: string | null;
}

function GoalsTab(props: GoalsTabProps) {
  const {
    task,
    nextStatuses,
    overduePrompt,
    overdueReason,
    setOverduePrompt,
    setOverdueReason,
    onTransition,
    statusMutation,
    submitOverdue,
    showDeadlineForm,
    setShowDeadlineForm,
    extendDays,
    setExtendDays,
    deadline,
    deadlineReason,
    setDeadlineReason,
    deadlineMutation,
    submitDeadline,
    mutationError,
  } = props;

  return (
    <View>
      {task.description ? (
        <Card>
          <SectionTitle>{t("tasks.detail.description")}</SectionTitle>
          <Text className="text-sm text-slate-800 leading-5">
            {task.description}
          </Text>
        </Card>
      ) : null}

      {task.overdue_reason ? (
        <Card>
          <SectionTitle>{t("tasks.detail.overdueReason")}</SectionTitle>
          <View className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2">
            <Text className="text-sm text-rose-900 leading-5">
              {task.overdue_reason}
            </Text>
          </View>
        </Card>
      ) : null}

      {task.tags.length > 0 && (
        <Card>
          <SectionTitle>{t("tasks.detail.tags")}</SectionTitle>
          <View className="flex-row flex-wrap gap-1.5">
            {task.tags.map((tag) => (
              <Pill key={tag} bg="bg-slate-100" fg="text-slate-700">
                {tag}
              </Pill>
            ))}
          </View>
        </Card>
      )}

      <Card>
        <SectionTitle>
          {t("tasks.detail.assignees", { count: task.assignees.length })}
        </SectionTitle>
        <View className="gap-1.5">
          {task.assignees.map((a) => (
            <View
              key={a.user_id}
              className="flex-row items-center gap-3 py-2"
            >
              <View
                className={`w-9 h-9 rounded-full items-center justify-center ${
                  a.is_responsible ? "bg-indigo-600" : "bg-slate-400"
                }`}
              >
                <Text className="text-xs font-bold text-white">
                  {a.full_name[0]}
                </Text>
              </View>
              <View className="flex-1">
                <Text className="text-sm font-medium text-slate-900" numberOfLines={1}>
                  {a.full_name}
                </Text>
                <Text className="text-xs text-slate-500" numberOfLines={1}>
                  {a.email}
                </Text>
              </View>
              <View className="items-end gap-1">
                {a.is_responsible && (
                  <Pill bg="bg-indigo-100" fg="text-indigo-700">
                    {t("tasks.detail.responsible")}
                  </Pill>
                )}
                <Pill bg={STATUS_BG[a.status]} fg={STATUS_FG[a.status]}>
                  {statusLabel(a.status)}
                </Pill>
              </View>
            </View>
          ))}
        </View>
      </Card>

      {nextStatuses.length > 0 && (
        <Card>
          <SectionTitle>{t("tasks.detail.changeStatus")}</SectionTitle>
          {overduePrompt ? (
            <View className="gap-2">
              <Label>{t("tasks.detail.overdueReasonRequired")}</Label>
              <TextInput
                value={overdueReason}
                onChangeText={setOverdueReason}
                placeholder={t("tasks.detail.overdueReasonPlaceholder")}
                placeholderTextColor="#94a3b8"
                multiline
                className="min-h-20 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-900"
              />
              <View className="flex-row gap-2">
                <Pressable
                  onPress={() => {
                    setOverduePrompt(null);
                    setOverdueReason("");
                  }}
                  className="flex-1 h-12 rounded-lg border border-slate-200 items-center justify-center active:bg-slate-50"
                >
                  <Text className="text-slate-700 font-semibold">
                    {t("common.cancel")}
                  </Text>
                </Pressable>
                <Pressable
                  disabled={overdueReason.trim().length < 3 || statusMutation.isPending}
                  onPress={submitOverdue}
                  className={`flex-1 h-12 rounded-lg items-center justify-center bg-rose-600 active:opacity-80 ${
                    overdueReason.trim().length < 3 ? "opacity-50" : ""
                  }`}
                >
                  <Text className="text-white font-semibold">
                    {t("common.confirm")}
                  </Text>
                </Pressable>
              </View>
            </View>
          ) : (
            <View className="flex-row flex-wrap gap-2">
              {nextStatuses.map((s) => (
                <Pressable
                  key={s}
                  onPress={() => onTransition(s)}
                  disabled={statusMutation.isPending}
                  className={`min-h-12 px-4 justify-center rounded-lg ${STATUS_BG[s]} active:opacity-80`}
                >
                  <Text className={`text-sm font-semibold ${STATUS_FG[s]}`}>
                    → {statusLabel(s)}
                  </Text>
                </Pressable>
              ))}
            </View>
          )}
        </Card>
      )}

      <Card>
        <SectionTitle>{t("tasks.detail.deadlineRequest")}</SectionTitle>
        {showDeadlineForm ? (
          <View className="gap-2">
            <Label>{t("tasks.detail.newDeadline")}</Label>
            <View className="flex-row flex-wrap gap-1.5">
              {QUICK_EXTEND_DAYS.map((d) => (
                <Pressable
                  key={d}
                  onPress={() => setExtendDays(d)}
                  className={`px-3 py-2 rounded-full border ${
                    extendDays === d
                      ? "bg-indigo-600 border-transparent"
                      : "bg-white border-slate-200"
                  }`}
                >
                  <Text
                    className={`text-xs font-medium ${
                      extendDays === d ? "text-white" : "text-slate-600"
                    }`}
                  >
                    {t("tasks.detail.extendDays", { count: d })}
                  </Text>
                </Pressable>
              ))}
            </View>
            <Text className="text-xs text-slate-500">
              {t("tasks.detail.estimateNewDeadline", {
                value: formatDateTime(
                  new Date(
                    (deadline ?? new Date()).getTime() +
                      extendDays * 24 * 60 * 60 * 1000,
                  ).toISOString(),
                ),
              })}
            </Text>

            <Label>{t("tasks.detail.reasonRequired")}</Label>
            <TextInput
              value={deadlineReason}
              onChangeText={setDeadlineReason}
              placeholder={t("tasks.detail.reasonPlaceholder")}
              placeholderTextColor="#94a3b8"
              multiline
              className="min-h-20 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-900"
            />

            <View className="flex-row gap-2">
              <Pressable
                onPress={() => {
                  setShowDeadlineForm(false);
                  setDeadlineReason("");
                }}
                className="flex-1 h-12 rounded-lg border border-slate-200 items-center justify-center active:bg-slate-50"
              >
                <Text className="text-slate-700 font-semibold">
                  {t("common.cancel")}
                </Text>
              </Pressable>
              <Pressable
                disabled={
                  deadlineReason.trim().length < 3 || deadlineMutation.isPending
                }
                onPress={submitDeadline}
                className={`flex-1 h-12 rounded-lg items-center justify-center bg-indigo-600 active:opacity-80 ${
                  deadlineReason.trim().length < 3 ? "opacity-50" : ""
                }`}
              >
                <Text className="text-white font-semibold">
                  {t("common.submit")}
                </Text>
              </Pressable>
            </View>
          </View>
        ) : (
          <Pressable
            onPress={() => setShowDeadlineForm(true)}
            className="h-12 rounded-lg border border-slate-200 bg-white items-center justify-center active:bg-slate-50"
          >
            <Text className="text-slate-800 font-semibold">
              {t("tasks.detail.openDeadlineForm")}
            </Text>
          </Pressable>
        )}
      </Card>

      {mutationError ? (
        <View className="mx-3 rounded-lg bg-rose-50 border border-rose-200 px-3 py-2">
          <Text className="text-xs text-rose-700">{mutationError}</Text>
        </View>
      ) : null}

      <View className="px-4 pt-3 gap-1">
        <Text className="text-[11px] text-slate-500">
          {t("tasks.detail.createdAt", { value: formatDateTime(task.created_at) })}
        </Text>
        {task.completed_at ? (
          <Text className="text-[11px] text-slate-500">
            {t("tasks.detail.completedAt", { value: formatDateTime(task.completed_at) })}
          </Text>
        ) : null}
      </View>
    </View>
  );
}

function Card({ children }: { children: React.ReactNode }) {
  return (
    <View className="mx-3 mt-3 rounded-2xl bg-white border border-slate-200 p-4 gap-2">
      {children}
    </View>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return (
    <Text className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
      {children}
    </Text>
  );
}

function Label({ children }: { children: React.ReactNode }) {
  return (
    <Text className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
      {children}
    </Text>
  );
}

function SegButton({
  label,
  active,
  onPress,
}: {
  label: string;
  active: boolean;
  onPress: () => void;
}) {
  return (
    <Pressable
      onPress={onPress}
      className={`flex-1 h-10 rounded-xl items-center justify-center ${
        active ? "bg-white shadow-sm shadow-black/10" : ""
      }`}
      accessibilityRole="button"
      accessibilityState={{ selected: active }}
    >
      <Text
        className={`text-sm font-semibold ${
          active ? "text-slate-900" : "text-slate-500"
        }`}
      >
        {label}
      </Text>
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
      <Text className={`text-[11px] font-semibold ${fg}`}>{children}</Text>
    </View>
  );
}
