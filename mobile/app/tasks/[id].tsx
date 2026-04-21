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
import type { Task, TaskStatus } from "@hokimiyat/shared/types";
import { api, tasksApi } from "../../src/lib/api";
import {
  STATUS_BG,
  STATUS_FG,
  STATUS_LABEL,
  STATUS_TRANSITIONS,
} from "../../src/lib/taskTransitions";
import {
  PRIORITY_BG,
  PRIORITY_FG,
  PRIORITY_LABEL,
} from "../../src/lib/taskLabels";

function formatDateTime(iso?: string) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("uz-UZ", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

const QUICK_EXTEND_DAYS = [1, 3, 7, 14];

function errorDetail(err: unknown, fallback = "Xatolik"): string {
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
      Alert.alert("Yuborildi", "Deadline so'rovi tasdiqqa yuborildi.");
    },
    onError: (err) => setMutationError(errorDetail(err)),
  });

  const nextStatuses = useMemo(
    () => (task ? STATUS_TRANSITIONS[task.status] : []),
    [task],
  );

  if (isLoading || !task) {
    return (
      <View className="flex-1 items-center justify-center bg-white">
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
      setMutationError("Yangi deadline kelajakda bo'lishi kerak");
      return;
    }
    deadlineMutation.mutate({
      new_deadline: next.toISOString(),
      reason: deadlineReason.trim(),
    });
  }

  return (
    <ScrollView
      className="flex-1 bg-white"
      contentContainerClassName="p-4 gap-5"
    >
      <View className="flex-row flex-wrap gap-1.5">
        <Badge bg={STATUS_BG[task.status]} fg={STATUS_FG[task.status]}>
          {STATUS_LABEL[task.status]}
        </Badge>
        <Badge bg={PRIORITY_BG[task.priority]} fg={PRIORITY_FG[task.priority]}>
          {PRIORITY_LABEL[task.priority]}
        </Badge>
      </View>

      <Text className="text-xl font-bold text-slate-900 leading-tight">
        {task.title}
      </Text>

      {task.description ? (
        <Section title="Tavsif">
          <Text className="text-sm text-slate-800 leading-5">
            {task.description}
          </Text>
        </Section>
      ) : null}

      <View className="flex-row gap-6">
        <View className="flex-1">
          <Label>Deadline</Label>
          {deadline ? (
            <Text
              className={`text-sm font-mono ${
                isOverdue ? "text-rose-700 font-bold" : "text-slate-800"
              }`}
            >
              {formatDateTime(task.deadline)}
              {isOverdue && "  ⚠"}
            </Text>
          ) : (
            <Text className="text-sm text-slate-500">—</Text>
          )}
        </View>
        <View className="flex-1">
          <Label>Blokerlar</Label>
          <Text
            className={`text-sm ${
              task.active_blocker_count > 0
                ? "text-rose-700 font-bold"
                : "text-slate-500"
            }`}
          >
            {task.active_blocker_count > 0
              ? `${task.active_blocker_count} faol`
              : "—"}
          </Text>
        </View>
      </View>

      {task.overdue_reason ? (
        <Section title="Kechikish sababi">
          <Text className="text-sm text-rose-900 bg-rose-50 border border-rose-200 rounded-md px-3 py-2">
            {task.overdue_reason}
          </Text>
        </Section>
      ) : null}

      {task.tags.length > 0 && (
        <Section title="Teglar">
          <View className="flex-row flex-wrap gap-1.5">
            {task.tags.map((t) => (
              <Badge key={t} bg="bg-slate-100" fg="text-slate-700">
                {t}
              </Badge>
            ))}
          </View>
        </Section>
      )}

      <Section title={`Ijrochilar (${task.assignees.length})`}>
        <View className="gap-1.5">
          {task.assignees.map((a) => (
            <View
              key={a.user_id}
              className="flex-row items-center gap-2 px-2 py-2 border border-slate-200 rounded-md"
            >
              <View className="w-8 h-8 rounded-full bg-indigo-500 items-center justify-center">
                <Text className="text-xs font-bold text-white">
                  {a.full_name[0]}
                </Text>
              </View>
              <View className="flex-1">
                <Text className="text-sm text-slate-900" numberOfLines={1}>
                  {a.full_name}
                </Text>
                <Text className="text-xs text-slate-500" numberOfLines={1}>
                  {a.email}
                </Text>
              </View>
              {a.is_responsible && (
                <Badge bg="bg-indigo-100" fg="text-indigo-700">
                  Mas'ul
                </Badge>
              )}
              <Badge bg={STATUS_BG[a.status]} fg={STATUS_FG[a.status]}>
                {STATUS_LABEL[a.status]}
              </Badge>
            </View>
          ))}
        </View>
      </Section>

      {nextStatuses.length > 0 && (
        <Section title="Holatni o'zgartirish">
          {overduePrompt ? (
            <View className="gap-2">
              <Label>Kechikish sababi (majburiy)</Label>
              <TextInput
                value={overdueReason}
                onChangeText={setOverdueReason}
                placeholder="Masalan: Boshqa bo'limdan ma'lumot kutildi"
                placeholderTextColor="#94a3b8"
                multiline
                className="min-h-20 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
              <View className="flex-row gap-2">
                <Pressable
                  onPress={() => {
                    setOverduePrompt(null);
                    setOverdueReason("");
                  }}
                  className="flex-1 h-12 rounded-md border border-slate-300 items-center justify-center active:opacity-80"
                >
                  <Text className="text-slate-800 font-semibold">Bekor</Text>
                </Pressable>
                <Pressable
                  disabled={overdueReason.trim().length < 3 || statusMutation.isPending}
                  onPress={submitOverdue}
                  className={`flex-1 h-12 rounded-md items-center justify-center bg-rose-600 active:opacity-80 ${
                    overdueReason.trim().length < 3 ? "opacity-50" : ""
                  }`}
                >
                  <Text className="text-white font-semibold">Tasdiqlash</Text>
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
                  className={`min-h-12 px-4 justify-center rounded-md border border-transparent ${STATUS_BG[s]} active:opacity-80`}
                >
                  <Text className={`text-sm font-semibold ${STATUS_FG[s]}`}>
                    → {STATUS_LABEL[s]}
                  </Text>
                </Pressable>
              ))}
            </View>
          )}
        </Section>
      )}

      <Section title="Deadline so'rovi">
        {showDeadlineForm ? (
          <View className="gap-2">
            <Label>Yangi deadline</Label>
            <View className="flex-row flex-wrap gap-1.5">
              {QUICK_EXTEND_DAYS.map((d) => (
                <Pressable
                  key={d}
                  onPress={() => setExtendDays(d)}
                  className={`px-3 py-2 rounded-full border ${
                    extendDays === d
                      ? "bg-indigo-600 border-transparent"
                      : "bg-white border-slate-300"
                  }`}
                >
                  <Text
                    className={`text-xs font-medium ${
                      extendDays === d ? "text-white" : "text-slate-700"
                    }`}
                  >
                    +{d} kun
                  </Text>
                </Pressable>
              ))}
            </View>
            <Text className="text-xs text-slate-500">
              Taxminiy yangi deadline:{" "}
              {formatDateTime(
                new Date(
                  (deadline ?? new Date()).getTime() +
                    extendDays * 24 * 60 * 60 * 1000,
                ).toISOString(),
              )}
            </Text>

            <Label>Sabab (majburiy)</Label>
            <TextInput
              value={deadlineReason}
              onChangeText={setDeadlineReason}
              placeholder="Nega qo'shimcha vaqt kerak?"
              placeholderTextColor="#94a3b8"
              multiline
              className="min-h-20 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            />

            <View className="flex-row gap-2">
              <Pressable
                onPress={() => {
                  setShowDeadlineForm(false);
                  setDeadlineReason("");
                }}
                className="flex-1 h-12 rounded-md border border-slate-300 items-center justify-center active:opacity-80"
              >
                <Text className="text-slate-800 font-semibold">Bekor</Text>
              </Pressable>
              <Pressable
                disabled={
                  deadlineReason.trim().length < 3 || deadlineMutation.isPending
                }
                onPress={submitDeadline}
                className={`flex-1 h-12 rounded-md items-center justify-center bg-indigo-600 active:opacity-80 ${
                  deadlineReason.trim().length < 3 ? "opacity-50" : ""
                }`}
              >
                <Text className="text-white font-semibold">Yuborish</Text>
              </Pressable>
            </View>
          </View>
        ) : (
          <Pressable
            onPress={() => setShowDeadlineForm(true)}
            className="h-12 rounded-md border border-slate-300 items-center justify-center active:opacity-80"
          >
            <Text className="text-slate-800 font-semibold">
              Yangi deadline taklif qilish
            </Text>
          </Pressable>
        )}
      </Section>

      {mutationError ? (
        <Text className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-md px-3 py-2">
          {mutationError}
        </Text>
      ) : null}

      <View className="pt-2 border-t border-slate-200">
        <Text className="text-xs text-slate-500">
          Yaratildi: {formatDateTime(task.created_at)}
        </Text>
        {task.completed_at ? (
          <Text className="text-xs text-slate-500">
            Bajarilgan: {formatDateTime(task.completed_at)}
          </Text>
        ) : null}
      </View>
    </ScrollView>
  );
}

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <View className="gap-2">
      <Text className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
        {title}
      </Text>
      {children}
    </View>
  );
}

function Label({ children }: { children: React.ReactNode }) {
  return (
    <Text className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
      {children}
    </Text>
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
