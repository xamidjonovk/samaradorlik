import { useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  FlatList,
  Modal,
  Pressable,
  Text,
  TextInput,
  View,
} from "react-native";
import { router } from "expo-router";
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  Calendar,
  LocaleConfig,
  type DateData,
} from "react-native-calendars";
import type { Holiday, Task, WorkConfig } from "@hokimiyat/shared/types";
import { adminApi, calendarApi, tasksApi } from "../src/lib/api";
import {
  ErrorState,
  extractErrorMessage,
} from "../src/components/ScreenStatus";
import {
  DEFAULT_WORK_CONFIG,
  holidayFor,
  indexHolidays,
  isWorkDay,
  ymd,
} from "../src/lib/businessCalendar";
import { useAuthStore } from "../src/store/authStore";
import { STATUS_BG, STATUS_FG, statusLabel } from "../src/lib/taskTransitions";
import { formatDeadline, formatTime } from "../src/lib/format";
import { getLocale, onLocaleChange, t } from "../src/i18n";

LocaleConfig.locales.uz = {
  monthNames: [
    "Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun",
    "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr",
  ],
  monthNamesShort: [
    "Yan", "Fev", "Mar", "Apr", "May", "Iyn",
    "Iyl", "Avg", "Sen", "Okt", "Noy", "Dek",
  ],
  dayNames: [
    "Yakshanba", "Dushanba", "Seshanba", "Chorshanba",
    "Payshanba", "Juma", "Shanba",
  ],
  dayNamesShort: ["Ya", "Du", "Se", "Ch", "Pa", "Ju", "Sh"],
  today: "Bugun",
};
LocaleConfig.locales.en = {
  monthNames: [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
  ],
  monthNamesShort: [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
  ],
  dayNames: [
    "Sunday", "Monday", "Tuesday", "Wednesday",
    "Thursday", "Friday", "Saturday",
  ],
  dayNamesShort: ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"],
  today: "Today",
};
LocaleConfig.defaultLocale = getLocale();

const HOLIDAY_BG = "#fef3c7";
const HOLIDAY_FG = "#92400e";
const RESTDAY_BG = "#ffe4e6";
const RESTDAY_FG = "#9f1239";
const TODAY_FG = "#4f46e5";

interface TasksResponse {
  total: number;
  page: number;
  page_size: number;
  items: Task[];
}

function startOfMonth(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth(), 1);
}

function endOfMonth(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth() + 1, 0, 23, 59, 59);
}

export default function CalendarScreen() {
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const isAdmin = user?.role === "super_admin" || user?.role === "rahbar";
  const deptId = user?.department_id;

  const [anchor, setAnchor] = useState<Date>(() => startOfMonth(new Date()));
  const [selected, setSelected] = useState<string>(() => ymd(new Date()));
  const [holidayForm, setHolidayForm] = useState<null | {
    date: string;
    name: string;
    is_recurring: boolean;
  }>(null);
  const [, forceRerender] = useState(0);

  useEffect(() => {
    const unsub = onLocaleChange((l) => {
      LocaleConfig.defaultLocale = l;
      forceRerender((n) => n + 1);
    });
    return () => {
      unsub();
    };
  }, []);

  const { data: cfg } = useQuery({
    queryKey: ["calendar", "work-config", deptId ?? null],
    queryFn: () =>
      calendarApi.workConfig(deptId).then((r) => r.data as WorkConfig),
  });
  const workConfig = cfg ?? DEFAULT_WORK_CONFIG;

  const { data: holidays } = useQuery({
    queryKey: ["calendar", "holidays", deptId ?? null],
    queryFn: () =>
      calendarApi.holidays(deptId).then((r) => r.data as Holiday[]),
  });
  const holIdx = useMemo(() => indexHolidays(holidays ?? []), [holidays]);

  const monthStart = anchor;
  const monthEnd = useMemo(() => endOfMonth(anchor), [anchor]);

  const {
    data: tasksResp,
    isFetching: tasksFetching,
    isError: tasksIsError,
    error: tasksError,
    refetch: refetchTasks,
  } = useQuery({
    queryKey: [
      "tasks",
      "calendar",
      monthStart.toISOString(),
      monthEnd.toISOString(),
    ],
    queryFn: () =>
      tasksApi
        .list({
          page: 1,
          page_size: 500,
          deadline_from: monthStart.toISOString(),
          deadline_to: monthEnd.toISOString(),
        })
        .then((r) => r.data as TasksResponse),
    placeholderData: keepPreviousData,
  });

  const tasksByDay = useMemo(() => {
    const m = new Map<string, Task[]>();
    for (const item of tasksResp?.items ?? []) {
      if (!item.deadline) continue;
      const key = ymd(new Date(item.deadline));
      const arr = m.get(key) ?? [];
      arr.push(item);
      m.set(key, arr);
    }
    return m;
  }, [tasksResp]);

  const todayKey = useMemo(() => ymd(new Date()), []);

  const selectedDate = useMemo(() => new Date(selected), [selected]);
  const selectedHoliday = holidayFor(selectedDate, holIdx);
  const selectedTasks = tasksByDay.get(selected) ?? [];

  const todayTasks = useMemo(() => {
    const arr = [...(tasksByDay.get(todayKey) ?? [])];
    arr.sort((a, b) => {
      const ta = a.deadline ? new Date(a.deadline).getTime() : 0;
      const tb = b.deadline ? new Date(b.deadline).getTime() : 0;
      return ta - tb;
    });
    return arr;
  }, [tasksByDay, todayKey]);

  const monthProgress = useMemo(() => {
    const items = tasksResp?.items ?? [];
    const total = items.length;
    const done = items.filter(
      (it) => it.status === "done" || it.status === "archived",
    ).length;
    const pct = total > 0 ? Math.round((done / total) * 100) : 0;
    return { total, done, pct };
  }, [tasksResp]);

  const createHolidayMut = useMutation({
    mutationFn: (data: {
      holiday_date: string;
      name: string;
      is_recurring: boolean;
    }) => adminApi.createHoliday(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["calendar", "holidays"] });
      setHolidayForm(null);
    },
    onError: (err: unknown) => {
      const detail =
        (err as { response?: { data?: { detail?: string } } }).response?.data
          ?.detail ?? t("common.error");
      Alert.alert(
        t("common.error"),
        typeof detail === "string" ? detail : JSON.stringify(detail),
      );
    },
  });

  const deleteHolidayMut = useMutation({
    mutationFn: (id: string) => adminApi.deleteHoliday(id),
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ["calendar", "holidays"] }),
  });

  function confirmDeleteHoliday(h: Holiday) {
    Alert.alert(
      t("calendar.deleteHolidayTitle"),
      t("calendar.deleteHolidayMessage", { name: h.name }),
      [
        { text: t("common.cancel"), style: "cancel" },
        {
          text: t("common.confirm"),
          style: "destructive",
          onPress: () => deleteHolidayMut.mutate(h.id),
        },
      ],
    );
  }

  const calendarHeader = (
    <View>
      <Calendar
        key={LocaleConfig.defaultLocale}
        current={ymd(anchor)}
        firstDay={1}
        onDayPress={(d: DateData) => setSelected(d.dateString)}
        onMonthChange={(d: DateData) => {
          setAnchor(new Date(d.year, d.month - 1, 1));
        }}
        theme={{
          arrowColor: TODAY_FG,
        }}
        dayComponent={({
          date,
          state,
        }: {
          date?: DateData;
          state?: string;
        }) => {
          if (!date) return <View className="h-10 w-10" />;
          const key = date.dateString;
          const d = new Date(date.year, date.month - 1, date.day);
          const holiday = holidayFor(d, holIdx);
          const rest = !isWorkDay(d, workConfig, holIdx);
          const dayTasks = tasksByDay.get(key) ?? [];
          const isSelected = key === selected;
          const isToday = key === todayKey;
          const outside = state === "disabled";

          const bg = isSelected
            ? TODAY_FG
            : holiday
              ? HOLIDAY_BG
              : rest
                ? RESTDAY_BG
                : "transparent";
          const fg = isSelected
            ? "#ffffff"
            : outside
              ? "#cbd5e1"
              : holiday
                ? HOLIDAY_FG
                : rest
                  ? RESTDAY_FG
                  : isToday
                    ? TODAY_FG
                    : "#0f172a";

          const count = dayTasks.length;
          const nowMs = Date.now();
          const hasOverdue = dayTasks.some(
            (tk) =>
              tk.status !== "done" &&
              tk.status !== "archived" &&
              !!tk.deadline &&
              new Date(tk.deadline).getTime() < nowMs,
          );
          const badgeBg = isSelected
            ? "rgba(255,255,255,0.25)"
            : hasOverdue
              ? "#fecaca"
              : isToday
                ? "#fde68a"
                : "#e2e8f0";
          const badgeFg = isSelected
            ? "#ffffff"
            : hasOverdue
              ? "#991b1b"
              : isToday
                ? "#92400e"
                : "#475569";

          return (
            <Pressable
              onPress={() => setSelected(key)}
              className="h-10 w-10 items-center justify-center"
            >
              <View
                style={{ backgroundColor: bg }}
                className={`h-8 w-8 items-center justify-center rounded-lg ${
                  isToday && !isSelected ? "border border-indigo-500" : ""
                }`}
              >
                <Text
                  style={{ color: fg }}
                  className={`text-[13px] ${
                    isToday || isSelected || holiday || rest
                      ? "font-semibold"
                      : "font-normal"
                  }`}
                >
                  {date.day}
                </Text>
              </View>
              {count > 0 ? (
                <View
                  style={{ backgroundColor: badgeBg }}
                  className="mt-0.5 min-w-[14px] h-3.5 px-1 rounded-full items-center justify-center"
                >
                  <Text
                    style={{ color: badgeFg }}
                    className="text-[9px] font-semibold leading-3"
                  >
                    {count > 99 ? "99+" : count}
                  </Text>
                </View>
              ) : (
                <View className="h-3.5 mt-0.5" />
              )}
            </Pressable>
          );
        }}
      />

      <TodayPanel
        tasks={todayTasks}
        onPressTask={(id) => router.push(`/tasks/${id}`)}
      />

      <MonthProgressCard
        pct={monthProgress.pct}
        done={monthProgress.done}
        total={monthProgress.total}
      />

      <View className="px-4 pt-3 pb-2 flex-row items-center gap-2 border-t border-slate-200 mt-3 bg-white">
        <Text className="text-sm font-semibold text-slate-900 flex-1">
          {formatDeadline(selectedDate.toISOString())}
          <Text className="text-slate-400"> · {selected}</Text>
        </Text>
        {tasksFetching ? (
          <ActivityIndicator size="small" color="#94a3b8" />
        ) : null}
        {isAdmin &&
          (selectedHoliday ? (
            <Pressable
              onPress={() => confirmDeleteHoliday(selectedHoliday)}
              className="px-3 py-1.5 rounded-full bg-rose-100 active:bg-rose-200"
            >
              <Text className="text-xs font-medium text-rose-700">
                {t("calendar.deleteHoliday")}
              </Text>
            </Pressable>
          ) : (
            <Pressable
              onPress={() =>
                setHolidayForm({
                  date: selected,
                  name: "",
                  is_recurring: false,
                })
              }
              className="px-3 py-1.5 rounded-full bg-indigo-600 active:bg-indigo-700"
            >
              <Text className="text-xs font-medium text-white">
                {t("calendar.addHoliday")}
              </Text>
            </Pressable>
          ))}
      </View>

      {selectedHoliday ? (
        <View className="mx-4 mb-2 px-3 py-2 rounded-lg bg-amber-50 border border-amber-200">
          <Text className="text-xs font-semibold text-amber-900">
            {selectedHoliday.name}
            {selectedHoliday.is_recurring ? (
              <Text className="font-normal text-amber-700">
                {" "}
                · {t("calendar.recurringTag")}
              </Text>
            ) : null}
          </Text>
        </View>
      ) : null}
    </View>
  );

  if (tasksIsError && !tasksResp) {
    return (
      <ErrorState
        detail={extractErrorMessage(tasksError)}
        onRetry={() => refetchTasks()}
      />
    );
  }

  return (
    <View className="flex-1 bg-slate-50">
      <FlatList
        data={selectedTasks}
        keyExtractor={(it) => it.id}
        contentContainerClassName="px-3 gap-2 pb-28"
        ListHeaderComponent={calendarHeader}
        ListEmptyComponent={
          <View className="items-center py-10 px-6">
            <Text className="text-sm font-medium text-slate-700">
              {t("calendar.noTasks")}
            </Text>
          </View>
        }
        renderItem={({ item }) => <DayTaskRow task={item} />}
      />

      <Modal
        visible={holidayForm !== null}
        transparent
        animationType="fade"
        onRequestClose={() => setHolidayForm(null)}
      >
        <View className="flex-1 bg-black/40 items-center justify-center px-6">
          <View className="w-full bg-white rounded-2xl p-5 gap-3">
            <Text className="text-base font-semibold text-slate-900">
              {t("calendar.addHolidayTitle")}
            </Text>
            <View className="gap-1">
              <Text className="text-xs text-slate-500">{t("calendar.date")}</Text>
              <View className="h-10 rounded-xl border border-slate-200 bg-slate-50 px-3 justify-center">
                <Text className="text-sm text-slate-700">
                  {holidayForm?.date}
                </Text>
              </View>
            </View>
            <View className="gap-1">
              <Text className="text-xs text-slate-500">{t("calendar.name")}</Text>
              <TextInput
                value={holidayForm?.name ?? ""}
                onChangeText={(v) =>
                  setHolidayForm((f) => (f ? { ...f, name: v } : f))
                }
                placeholder={t("calendar.namePlaceholder")}
                placeholderTextColor="#94a3b8"
                className="h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-slate-900"
              />
            </View>
            <Pressable
              onPress={() =>
                setHolidayForm((f) =>
                  f ? { ...f, is_recurring: !f.is_recurring } : f,
                )
              }
              className="flex-row items-center gap-2 py-1"
            >
              <View
                className={`w-5 h-5 rounded border items-center justify-center ${
                  holidayForm?.is_recurring
                    ? "bg-indigo-600 border-indigo-600"
                    : "bg-white border-slate-300"
                }`}
              >
                {holidayForm?.is_recurring ? (
                  <Text className="text-white text-xs font-bold">✓</Text>
                ) : null}
              </View>
              <Text className="text-sm text-slate-700">
                {t("calendar.recurring")}
              </Text>
            </Pressable>
            <View className="flex-row gap-2 mt-2">
              <Pressable
                onPress={() => setHolidayForm(null)}
                className="flex-1 h-11 rounded-xl border border-slate-200 items-center justify-center active:bg-slate-100"
              >
                <Text className="text-sm font-medium text-slate-700">
                  {t("common.cancel")}
                </Text>
              </Pressable>
              <Pressable
                onPress={() => {
                  if (!holidayForm || !holidayForm.name.trim()) return;
                  createHolidayMut.mutate({
                    holiday_date: holidayForm.date,
                    name: holidayForm.name.trim(),
                    is_recurring: holidayForm.is_recurring,
                  });
                }}
                disabled={
                  !holidayForm?.name.trim() || createHolidayMut.isPending
                }
                className={`flex-1 h-11 rounded-xl items-center justify-center ${
                  !holidayForm?.name.trim() || createHolidayMut.isPending
                    ? "bg-indigo-300"
                    : "bg-indigo-600 active:bg-indigo-700"
                }`}
              >
                <Text className="text-sm font-semibold text-white">
                  {t("common.submit")}
                </Text>
              </Pressable>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

function TodayPanel({
  tasks,
  onPressTask,
}: {
  tasks: Task[];
  onPressTask: (id: string) => void;
}) {
  const visible = tasks.slice(0, 3);
  const overflow = Math.max(0, tasks.length - visible.length);
  return (
    <View className="mx-4 mt-3 rounded-2xl bg-white border border-slate-200 p-4">
      <View className="flex-row items-center justify-between mb-2">
        <Text className="text-[11px] uppercase tracking-wide text-slate-500">
          {t("calendar.todayPanel")}
        </Text>
        {tasks.length > 0 ? (
          <View className="px-2 py-0.5 rounded-full bg-indigo-100">
            <Text className="text-[10px] font-semibold text-indigo-700">
              {tasks.length}
            </Text>
          </View>
        ) : null}
      </View>
      {tasks.length === 0 ? (
        <Text className="text-sm text-slate-500">
          {t("calendar.todayEmpty")}
        </Text>
      ) : (
        <View>
          {visible.map((tk, idx) => {
            const overdue =
              !!tk.deadline &&
              new Date(tk.deadline) < new Date() &&
              tk.status !== "done" &&
              tk.status !== "archived";
            return (
              <Pressable
                key={tk.id}
                onPress={() => onPressTask(tk.id)}
                className={`flex-row items-center gap-3 py-2 ${
                  idx > 0 ? "border-t border-slate-100" : ""
                } active:bg-slate-50`}
              >
                <View
                  className={`w-2 h-2 rounded-full ${
                    overdue ? "bg-rose-500" : "bg-emerald-500"
                  }`}
                />
                <Text
                  className="flex-1 text-sm font-medium text-slate-900"
                  numberOfLines={1}
                >
                  {tk.title}
                </Text>
                <Text className="text-xs text-slate-500">
                  {formatTime(tk.deadline)}
                </Text>
              </Pressable>
            );
          })}
          {overflow > 0 ? (
            <Text className="text-[11px] text-slate-500 mt-1.5">
              {t("calendar.todayMore", { count: overflow })}
            </Text>
          ) : null}
        </View>
      )}
    </View>
  );
}

function MonthProgressCard({
  pct,
  done,
  total,
}: {
  pct: number;
  done: number;
  total: number;
}) {
  return (
    <View className="mx-4 mt-3 rounded-2xl bg-indigo-600 p-4">
      <View className="flex-row items-center gap-3">
        <View className="flex-1">
          <Text className="text-[11px] uppercase tracking-wide text-indigo-200">
            {t("calendar.monthProgress")}
          </Text>
          <Text className="text-2xl font-bold text-white mt-0.5">{pct}%</Text>
          <Text className="text-xs text-indigo-200 mt-0.5">
            {total === 0
              ? t("calendar.monthProgressEmpty")
              : t("calendar.monthProgressHint", { done, total })}
          </Text>
        </View>
        <View className="w-14 h-14 rounded-full bg-indigo-500/40 items-center justify-center">
          <Text className="text-[13px] font-bold text-white">
            {done}/{total}
          </Text>
        </View>
      </View>
      <View className="mt-3 h-2 rounded-full bg-indigo-500/40 overflow-hidden">
        <View
          className="h-2 rounded-full bg-white"
          style={{ width: `${pct}%` }}
        />
      </View>
    </View>
  );
}

function DayTaskRow({ task }: { task: Task }) {
  const overdue =
    !!task.deadline &&
    new Date(task.deadline) < new Date() &&
    task.status !== "done";
  return (
    <Pressable
      onPress={() => router.push(`/tasks/${task.id}`)}
      className="rounded-xl bg-white border border-slate-200 p-3 active:bg-slate-50"
    >
      <View className="flex-row items-start justify-between gap-2">
        <Text
          className="flex-1 text-[14px] font-semibold text-slate-900 leading-5"
          numberOfLines={2}
        >
          {task.title}
        </Text>
        <Text
          className={`text-xs font-medium ${
            overdue ? "text-rose-600" : "text-slate-500"
          }`}
        >
          {overdue ? "⚠ " : ""}
          {formatDeadline(task.deadline)}
        </Text>
      </View>
      <View className="flex-row flex-wrap items-center gap-1.5 mt-2">
        <View className={`px-2 py-0.5 rounded-full ${STATUS_BG[task.status]}`}>
          <Text className={`text-[11px] font-medium ${STATUS_FG[task.status]}`}>
            {statusLabel(task.status)}
          </Text>
        </View>
      </View>
    </Pressable>
  );
}
