import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View,
} from "react-native";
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
import { formatDateTime } from "../../src/lib/format";
import { t } from "../../src/i18n";

const PRIORITY_STRIPE: Record<TaskPriority, string> = {
  high: "bg-rose-500",
  medium: "bg-amber-500",
  low: "bg-emerald-500",
};

const QUICK_EXTEND_DAYS = [1, 3, 7, 14];

function errorDetail(err: unknown, fallback = t("common.error")): string {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
  return detail ?? fallback;
}

export default function TaskDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const qc = useQueryClient();
  const [overduePrompt, setOverduePrompt] = useState<TaskStatus | null>(null);
  const [overdueReason, setOverdueReason] = useState("");
  const [mutationError, setMutationError] = useState<string | null>(null);

  const [showDeadlineForm, setShowDeadlineForm] = useState(false);
  const [extendDays, setExtendDays] = useState<number>(3);
  const [deadlineReason, setDeadlineReason] = useState("");

  const { data: task, isLoading } = useQuery({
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

  if (isLoading || !task) {
    return (
      <View className="flex-1 items-center justify-center bg-slate-50">
        <ActivityIndicator />
      </View>
    );
  }

  const deadline = task.deadline ? new Date(task.deadline) : null;
  const isOverdue = deadline && deadline < new Date() && task.status !== "done";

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
      contentContainerClassName="pb-8"
    >
      <View className="flex-row bg-white border-b border-slate-200">
        <View className={`w-1 ${PRIORITY_STRIPE[task.priority]}`} />
        <View className="flex-1 p-4 gap-3">
          <View className="flex-row flex-wrap gap-1.5">
            <Badge bg={STATUS_BG[task.status]} fg={STATUS_FG[task.status]}>
              {statusLabel(task.status)}
            </Badge>
            <Badge bg={PRIORITY_BG[task.priority]} fg={PRIORITY_FG[task.priority]}>
              {priorityLabel(task.priority)}
            </Badge>
            {task.active_blocker_count > 0 && (
              <Badge bg="bg-rose-100" fg="text-rose-700">
                {t("tasks.detail.blockerCount", { count: task.active_blocker_count })}
              </Badge>
            )}
          </View>

          <Text className="text-xl font-bold text-slate-900 leading-tight">
            {task.title}
          </Text>

          <View className="flex-row gap-3 pt-1">
            <MetaCell
              label={t("tasks.detail.deadline")}
              value={deadline ? formatDateTime(task.deadline) : t("common.dash")}
              tone={isOverdue ? "danger" : "default"}
              suffix={isOverdue ? " ⚠" : ""}
            />
          </View>
        </View>
      </View>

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
              <Badge key={tag} bg="bg-slate-100" fg="text-slate-700">
                {tag}
              </Badge>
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
              <View className="w-9 h-9 rounded-full bg-indigo-500 items-center justify-center">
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
                  <Badge bg="bg-indigo-100" fg="text-indigo-700">
                    {t("tasks.detail.responsible")}
                  </Badge>
                )}
                <Badge bg={STATUS_BG[a.status]} fg={STATUS_FG[a.status]}>
                  {statusLabel(a.status)}
                </Badge>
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
    </ScrollView>
  );
}

function Card({ children }: { children: React.ReactNode }) {
  return (
    <View className="mx-3 mt-3 rounded-xl bg-white border border-slate-200 p-4 gap-2">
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

function MetaCell({
  label,
  value,
  tone,
  suffix,
}: {
  label: string;
  value: string;
  tone?: "default" | "danger";
  suffix?: string;
}) {
  return (
    <View className="flex-1">
      <Text className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
        {label}
      </Text>
      <Text
        className={`text-sm font-mono mt-0.5 ${
          tone === "danger" ? "text-rose-700 font-bold" : "text-slate-800"
        }`}
      >
        {value}
        {suffix}
      </Text>
    </View>
  );
}

function Badge({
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
