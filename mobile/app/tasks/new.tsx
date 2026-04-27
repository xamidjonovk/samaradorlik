import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View,
} from "react-native";
import { router } from "expo-router";
import { useForm, Controller } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createTaskSchema,
  type CreateTaskInput,
} from "@hokimiyat/shared/validators/task";
import type { TaskPriority, User } from "@hokimiyat/shared/types";
import { tasksApi, usersApi } from "../../src/lib/api";
import {
  PRIORITY_BG,
  PRIORITY_FG,
  priorityLabel,
} from "../../src/lib/taskLabels";
import { formatDateTime } from "../../src/lib/format";
import { useAuthStore } from "../../src/store/authStore";
import { useDebounce } from "../../src/lib/useDebounce";
import { t } from "../../src/i18n";

const PRIORITY_CHIPS: TaskPriority[] = ["high", "medium", "low"];
const ALLOWED_ROLES = new Set(["super_admin", "rahbar", "bolim_boshlighi"]);

type DeadlinePreset = "none" | "today" | "tomorrow" | "plus3" | "plus7";

function deadlineFromPreset(preset: DeadlinePreset): string | undefined {
  if (preset === "none") return undefined;
  const d = new Date();
  d.setHours(18, 0, 0, 0);
  if (preset === "tomorrow") d.setDate(d.getDate() + 1);
  if (preset === "plus3") d.setDate(d.getDate() + 3);
  if (preset === "plus7") d.setDate(d.getDate() + 7);
  if (preset === "today" && d.getTime() <= Date.now()) {
    d.setHours(d.getHours() + 1);
    d.setMinutes(0, 0, 0);
  }
  return d.toISOString();
}

function errorDetail(err: unknown, fallback = t("common.error")): string {
  const detail = (err as { response?: { data?: { detail?: string } } })
    ?.response?.data?.detail;
  return detail ?? fallback;
}

export default function NewTaskScreen() {
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const allowed = !!user && ALLOWED_ROLES.has(user.role);

  const [preset, setPreset] = useState<DeadlinePreset>("none");
  const [searchRaw, setSearchRaw] = useState("");
  const search = useDebounce(searchRaw, 200);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const { data: users, isLoading: loadingUsers } = useQuery({
    queryKey: ["users", "active"],
    queryFn: () =>
      usersApi.list({ is_active: true }).then((r) => r.data as User[]),
    enabled: allowed,
  });

  const filteredUsers = useMemo(() => {
    const all = users ?? [];
    const q = search.trim().toLowerCase();
    if (!q) return all;
    return all.filter(
      (u) =>
        u.full_name.toLowerCase().includes(q) ||
        u.email.toLowerCase().includes(q),
    );
  }, [users, search]);

  const {
    control,
    handleSubmit,
    setValue,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<CreateTaskInput>({
    resolver: zodResolver(createTaskSchema),
    defaultValues: {
      title: "",
      description: "",
      type: "simple",
      priority: "medium",
      assignee_ids: [],
      department_id: "",
      deadline: undefined,
      tags_csv: "",
    },
  });

  const selectedAssignees = watch("assignee_ids") ?? [];
  const currentPriority = watch("priority");

  const mutation = useMutation({
    mutationFn: (body: CreateTaskInput) => {
      const payload = {
        title: body.title.trim(),
        description: body.description?.trim() || undefined,
        type: body.type,
        priority: body.priority,
        assignee_ids: body.assignee_ids,
        deadline: body.deadline,
        tags: [],
      };
      return tasksApi.create(payload);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      setSubmitError(null);
      router.replace("/tasks");
    },
    onError: (err) => setSubmitError(errorDetail(err)),
  });

  function applyPreset(next: DeadlinePreset) {
    setPreset(next);
    setValue("deadline", deadlineFromPreset(next), { shouldValidate: true });
  }

  function toggleAssignee(id: string) {
    const next = selectedAssignees.includes(id)
      ? selectedAssignees.filter((x) => x !== id)
      : [...selectedAssignees, id];
    setValue("assignee_ids", next, { shouldValidate: true });
  }

  if (!allowed) {
    return (
      <View className="flex-1 items-center justify-center bg-slate-50 px-6">
        <Text className="text-sm text-slate-700 text-center">
          {t("tasks.new.forbidden")}
        </Text>
        <Pressable
          onPress={() => router.back()}
          className="mt-4 h-11 px-5 rounded-lg bg-slate-900 items-center justify-center"
        >
          <Text className="text-white font-semibold">{t("common.cancel")}</Text>
        </Pressable>
      </View>
    );
  }

  const onSubmit = handleSubmit((values) => {
    setSubmitError(null);
    mutation.mutate(values);
  });

  return (
    <KeyboardAvoidingView
      style={{ flex: 1 }}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      <ScrollView
        className="flex-1 bg-slate-50"
        contentContainerClassName="pb-32"
        keyboardShouldPersistTaps="handled"
      >
        <Card>
          <Label>{t("tasks.new.titleField")} *</Label>
          <Controller
            control={control}
            name="title"
            render={({ field: { value, onChange, onBlur } }) => (
              <TextInput
                value={value}
                onChangeText={onChange}
                onBlur={onBlur}
                placeholder={t("tasks.new.titlePlaceholder")}
                placeholderTextColor="#94a3b8"
                className="h-12 rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900"
              />
            )}
          />
          {errors.title && (
            <ErrorText>
              {errors.title.message ?? t("tasks.new.errorTitleMin")}
            </ErrorText>
          )}
        </Card>

        <Card>
          <Label>{t("tasks.new.description")}</Label>
          <Controller
            control={control}
            name="description"
            render={({ field: { value, onChange, onBlur } }) => (
              <TextInput
                value={value ?? ""}
                onChangeText={onChange}
                onBlur={onBlur}
                placeholder={t("tasks.new.descriptionPlaceholder")}
                placeholderTextColor="#94a3b8"
                multiline
                className="min-h-24 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900"
              />
            )}
          />
        </Card>

        <Card>
          <Label>{t("tasks.new.priority")}</Label>
          <View className="flex-row flex-wrap gap-1.5">
            {PRIORITY_CHIPS.map((p) => {
              const active = currentPriority === p;
              return (
                <Pressable
                  key={p}
                  onPress={() =>
                    setValue("priority", p, { shouldValidate: true })
                  }
                  className={`px-3.5 min-h-11 justify-center rounded-full border ${
                    active
                      ? `${PRIORITY_BG[p]} border-transparent`
                      : "bg-white border-slate-200"
                  }`}
                >
                  <Text
                    className={`text-xs font-semibold ${
                      active ? PRIORITY_FG[p] : "text-slate-600"
                    }`}
                  >
                    {priorityLabel(p)}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </Card>

        <Card>
          <Label>{t("tasks.new.deadline")}</Label>
          <View className="flex-row flex-wrap gap-1.5">
            <PresetChip
              label={t("tasks.new.deadlineNone")}
              active={preset === "none"}
              onPress={() => applyPreset("none")}
            />
            <PresetChip
              label={t("tasks.new.deadlineToday")}
              active={preset === "today"}
              onPress={() => applyPreset("today")}
            />
            <PresetChip
              label={t("tasks.new.deadlineTomorrow")}
              active={preset === "tomorrow"}
              onPress={() => applyPreset("tomorrow")}
            />
            <PresetChip
              label={t("tasks.new.deadlinePlus", { count: 3 })}
              active={preset === "plus3"}
              onPress={() => applyPreset("plus3")}
            />
            <PresetChip
              label={t("tasks.new.deadlinePlus", { count: 7 })}
              active={preset === "plus7"}
              onPress={() => applyPreset("plus7")}
            />
          </View>
          {watch("deadline") ? (
            <Text className="text-xs text-slate-500">
              {t("tasks.new.deadlinePreview", {
                value: formatDateTime(watch("deadline")),
              })}
            </Text>
          ) : null}
        </Card>

        <Card>
          <View className="flex-row items-baseline justify-between">
            <Label>{t("tasks.new.assignees")} *</Label>
            {selectedAssignees.length > 0 ? (
              <Text className="text-[11px] text-slate-500">
                {t("tasks.new.assigneesSelected", {
                  count: selectedAssignees.length,
                })}
              </Text>
            ) : null}
          </View>

          <TextInput
            value={searchRaw}
            onChangeText={setSearchRaw}
            placeholder={t("tasks.new.assigneesSearch")}
            placeholderTextColor="#94a3b8"
            className="h-11 rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900"
          />

          {loadingUsers ? (
            <View className="py-6 items-center">
              <ActivityIndicator />
            </View>
          ) : filteredUsers.length === 0 ? (
            <Text className="text-xs text-slate-500 py-4 text-center">
              {t("tasks.new.assigneesEmpty")}
            </Text>
          ) : (
            <View className="rounded-lg border border-slate-200 bg-white overflow-hidden">
              {filteredUsers.map((u, i) => {
                const checked = selectedAssignees.includes(u.id);
                return (
                  <Pressable
                    key={u.id}
                    onPress={() => toggleAssignee(u.id)}
                    className={`flex-row items-center gap-3 px-3 min-h-12 active:bg-slate-50 ${
                      i > 0 ? "border-t border-slate-100" : ""
                    }`}
                  >
                    <View
                      className={`w-5 h-5 rounded border items-center justify-center ${
                        checked
                          ? "bg-indigo-600 border-indigo-600"
                          : "bg-white border-slate-300"
                      }`}
                    >
                      {checked ? (
                        <Text className="text-white text-[11px] font-bold">
                          ✓
                        </Text>
                      ) : null}
                    </View>
                    <View className="flex-1">
                      <Text
                        className="text-sm font-medium text-slate-900"
                        numberOfLines={1}
                      >
                        {u.full_name}
                      </Text>
                      <Text className="text-[11px] text-slate-500" numberOfLines={1}>
                        {u.email}
                      </Text>
                    </View>
                    <Text className="text-[10px] text-slate-500 uppercase">
                      {t(`role.${u.role}`)}
                    </Text>
                  </Pressable>
                );
              })}
            </View>
          )}
          {errors.assignee_ids && (
            <ErrorText>
              {errors.assignee_ids.message ?? t("tasks.new.errorAssigneeMin")}
            </ErrorText>
          )}
        </Card>

        {submitError ? (
          <View className="mx-3 mt-3 rounded-lg bg-rose-50 border border-rose-200 px-3 py-2">
            <Text className="text-xs text-rose-700">{submitError}</Text>
          </View>
        ) : null}
      </ScrollView>

      <View className="absolute left-0 right-0 bottom-0 px-4 pt-3 pb-6 bg-white border-t border-slate-200 flex-row gap-2">
        <Pressable
          onPress={() => router.back()}
          className="flex-1 h-12 rounded-lg border border-slate-200 items-center justify-center active:bg-slate-50"
        >
          <Text className="text-slate-700 font-semibold">
            {t("common.cancel")}
          </Text>
        </Pressable>
        <Pressable
          onPress={onSubmit}
          disabled={isSubmitting || mutation.isPending}
          className={`flex-1 h-12 rounded-lg bg-indigo-600 items-center justify-center active:opacity-80 ${
            isSubmitting || mutation.isPending ? "opacity-50" : ""
          }`}
        >
          <Text className="text-white font-semibold">
            {mutation.isPending
              ? t("tasks.new.submitting")
              : t("tasks.new.submit")}
          </Text>
        </Pressable>
      </View>
    </KeyboardAvoidingView>
  );
}

function Card({ children }: { children: React.ReactNode }) {
  return (
    <View className="mx-3 mt-3 rounded-xl bg-white border border-slate-200 p-4 gap-2">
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

function ErrorText({ children }: { children: React.ReactNode }) {
  return <Text className="text-xs text-rose-700">{children}</Text>;
}

function PresetChip({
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
      className={`px-3.5 min-h-11 justify-center rounded-full border ${
        active
          ? "bg-indigo-600 border-transparent"
          : "bg-white border-slate-200"
      }`}
    >
      <Text
        className={`text-xs font-semibold ${
          active ? "text-white" : "text-slate-600"
        }`}
      >
        {label}
      </Text>
    </Pressable>
  );
}
