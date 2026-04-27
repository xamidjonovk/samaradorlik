import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Platform,
  Pressable,
  ScrollView,
  Share,
  Text,
  View,
} from "react-native";
import { useQuery } from "@tanstack/react-query";
import * as FileSystem from "expo-file-system";
import Svg, { G, Line, Rect, Text as SvgText } from "react-native-svg";
import type { Department, Role } from "@hokimiyat/shared/types";
import { departmentsApi, reportsApi } from "../src/lib/api";
import { useAuthStore } from "../src/store/authStore";
import { t } from "../src/i18n";
import {
  ErrorState,
  LoadingState,
  extractErrorMessage,
} from "../src/components/ScreenStatus";

const ALLOWED_ROLES: Role[] = ["super_admin", "rahbar", "bolim_boshlighi", "kuzatuvchi"];
const DEPT_SCOPED_ROLES: Role[] = ["super_admin", "rahbar"];
const ALL_DEPTS = "__all__";

interface KPIRow {
  user_id: string;
  full_name: string;
  email: string;
  department_id: string | null;
  assigned: number;
  done: number;
  completion_pct: number;
  avg_delay_hours: number;
  blockers: number;
  blocker_freq: number;
  score: number;
}

interface KPIPayload {
  from: string;
  to: string;
  current: KPIRow[];
  yoy: KPIRow[];
}

function defaultRange(): { from: string; to: string } {
  const end = new Date();
  const start = new Date();
  start.setDate(start.getDate() - 30);
  const toIso = (d: Date) => d.toISOString().slice(0, 10);
  return { from: toIso(start), to: toIso(end) };
}

function shiftDays(ymd: string, days: number): string {
  const d = new Date(`${ymd}T00:00:00`);
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const result = reader.result as string | null;
      if (!result) return reject(new Error("empty"));
      const comma = result.indexOf(",");
      resolve(comma >= 0 ? result.slice(comma + 1) : result);
    };
    reader.onerror = () => reject(reader.error ?? new Error("read failed"));
    reader.readAsDataURL(blob);
  });
}

const PRESETS: { id: string; days: number; label: string }[] = [
  { id: "7", days: 7, label: "7d" },
  { id: "30", days: 30, label: "30d" },
  { id: "90", days: 90, label: "90d" },
];

export default function ReportsScreen() {
  const user = useAuthStore((s) => s.user);
  const canView = !!user && ALLOWED_ROLES.includes(user.role);
  const canScopeDept = !!user && DEPT_SCOPED_ROLES.includes(user.role);

  const [range, setRange] = useState(defaultRange());
  const [departmentId, setDepartmentId] = useState<string>(ALL_DEPTS);
  const [exporting, setExporting] = useState(false);

  const reportParams = useMemo(() => {
    const p: { from: string; to: string; department_id?: string } = {
      from: `${range.from}T00:00:00`,
      to: `${range.to}T23:59:59`,
    };
    if (departmentId !== ALL_DEPTS) p.department_id = departmentId;
    return p;
  }, [range, departmentId]);

  const { data: departments } = useQuery({
    queryKey: ["departments"],
    queryFn: () => departmentsApi.list().then((r) => r.data as Department[]),
    enabled: canView && canScopeDept,
  });

  const {
    data: report,
    isLoading,
    isFetching,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["reports", "kpi", reportParams],
    queryFn: () => reportsApi.kpi(reportParams).then((r) => r.data as KPIPayload),
    enabled: canView,
  });

  const summary = useMemo(() => {
    if (!report) return null;
    const rows = report.current;
    const totals = rows.reduce(
      (acc, r) => {
        acc.assigned += r.assigned;
        acc.done += r.done;
        acc.blockers += r.blockers;
        return acc;
      },
      { assigned: 0, done: 0, blockers: 0 },
    );
    const completionPct = totals.assigned ? (totals.done / totals.assigned) * 100 : 0;
    const avgDelay =
      rows.length > 0 ? rows.reduce((s, r) => s + r.avg_delay_hours, 0) / rows.length : 0;
    const yoyTotals = report.yoy.reduce(
      (acc, r) => {
        acc.assigned += r.assigned;
        acc.done += r.done;
        return acc;
      },
      { assigned: 0, done: 0 },
    );
    const yoyCompletionPct = yoyTotals.assigned ? (yoyTotals.done / yoyTotals.assigned) * 100 : 0;
    return {
      people: rows.length,
      assigned: totals.assigned,
      done: totals.done,
      blockers: totals.blockers,
      completionPct,
      avgDelay,
      deltaCompletion: completionPct - yoyCompletionPct,
    };
  }, [report]);

  const topRows = useMemo(() => {
    if (!report) return [];
    return [...report.current]
      .sort((a, b) => b.completion_pct - a.completion_pct)
      .slice(0, 10);
  }, [report]);

  const yoyById = useMemo(() => {
    const m = new Map<string, KPIRow>();
    report?.yoy.forEach((r) => m.set(r.user_id, r));
    return m;
  }, [report]);

  function applyPreset(days: number) {
    const end = new Date();
    const start = new Date();
    start.setDate(start.getDate() - days);
    const toIso = (d: Date) => d.toISOString().slice(0, 10);
    setRange({ from: toIso(start), to: toIso(end) });
  }

  async function onExport() {
    setExporting(true);
    try {
      const res = await reportsApi.exportXlsx(reportParams);
      const blob = res.data as Blob;
      const base64 = await blobToBase64(blob);
      const filename = `kpi_${range.from}_${range.to}.xlsx`;
      const dir = FileSystem.documentDirectory;
      if (!dir) throw new Error("no documentDirectory");
      const fileUri = dir + filename;
      await FileSystem.writeAsStringAsync(fileUri, base64, {
        encoding: FileSystem.EncodingType.Base64,
      });
      try {
        await Share.share({
          url: fileUri,
          title: filename,
          message: Platform.OS === "android" ? fileUri : undefined,
        });
      } catch {
        Alert.alert(t("reports.savedTitle"), t("reports.savedMessage", { path: fileUri }));
      }
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      Alert.alert(t("common.error"), msg);
    } finally {
      setExporting(false);
    }
  }

  if (!user) {
    return <LoadingState />;
  }

  if (!canView) {
    return (
      <View className="flex-1 items-center justify-center bg-slate-50 px-6">
        <Text className="text-sm text-slate-500 text-center">{t("reports.forbidden")}</Text>
      </View>
    );
  }

  if (isError && !report) {
    return (
      <ErrorState
        detail={extractErrorMessage(error)}
        onRetry={() => refetch()}
      />
    );
  }

  return (
    <ScrollView className="flex-1 bg-slate-50" contentContainerClassName="pb-28">
      <View className="bg-white px-5 pt-5 pb-4 border-b border-slate-200">
        <Text className="text-xl font-bold text-slate-900">{t("reports.title")}</Text>
        <Text className="text-xs text-slate-500 mt-1">{t("reports.subtitle")}</Text>
      </View>

      <View className="px-4 pt-4">
        <View className="rounded-xl bg-white border border-slate-200 p-3">
          <Text className="text-[11px] uppercase tracking-wide text-slate-500 font-semibold">
            {t("reports.range")}
          </Text>
          <View className="flex-row gap-2 mt-2">
            {PRESETS.map((p) => {
              const active =
                range.to === defaultRange().to && shiftDays(range.to, -p.days) === range.from;
              return (
                <Pressable
                  key={p.id}
                  onPress={() => applyPreset(p.days)}
                  className={`px-3 py-1.5 rounded-full border ${
                    active
                      ? "bg-indigo-600 border-indigo-600"
                      : "bg-white border-slate-300 active:bg-slate-100"
                  }`}
                >
                  <Text
                    className={`text-xs font-semibold ${active ? "text-white" : "text-slate-700"}`}
                  >
                    {p.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>
          <Text className="text-[11px] text-slate-500 mt-2 font-mono">
            {range.from} → {range.to}
          </Text>

          {canScopeDept ? (
            <View className="mt-3">
              <Text className="text-[11px] uppercase tracking-wide text-slate-500 font-semibold mb-1.5">
                {t("reports.department")}
              </Text>
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerClassName="gap-2"
              >
                <DeptChip
                  label={t("reports.allDepts")}
                  active={departmentId === ALL_DEPTS}
                  onPress={() => setDepartmentId(ALL_DEPTS)}
                />
                {departments?.map((d) => (
                  <DeptChip
                    key={d.id}
                    label={d.name}
                    active={departmentId === d.id}
                    onPress={() => setDepartmentId(d.id)}
                  />
                ))}
              </ScrollView>
            </View>
          ) : null}
        </View>
      </View>

      <View className="px-4 pt-3">
        <Pressable
          disabled={exporting || !report || isFetching}
          onPress={onExport}
          className={`h-12 rounded-xl items-center justify-center ${
            exporting || !report || isFetching ? "bg-indigo-400" : "bg-indigo-600 active:bg-indigo-700"
          }`}
        >
          <Text className="text-sm font-semibold text-white">
            {exporting ? t("reports.exporting") : t("reports.exportXlsx")}
          </Text>
        </Pressable>
      </View>

      {isLoading ? (
        <View className="px-4 pt-6 items-center">
          <ActivityIndicator size="large" color="#4f46e5" />
        </View>
      ) : !summary || summary.assigned === 0 ? (
        <View className="px-4 pt-6">
          <View className="rounded-xl bg-white border border-slate-200 p-6">
            <Text className="text-sm text-slate-500 text-center">{t("reports.empty")}</Text>
          </View>
        </View>
      ) : (
        <>
          <View className="px-4 pt-4 flex-row flex-wrap gap-2">
            <KpiCard
              label={t("reports.people")}
              value={summary.people}
              borderClass="border-l-slate-400"
            />
            <KpiCard
              label={t("reports.completionPct")}
              value={`${summary.completionPct.toFixed(1)}%`}
              sub={t("reports.yoyDelta", {
                value: `${summary.deltaCompletion >= 0 ? "+" : ""}${summary.deltaCompletion.toFixed(1)}`,
              })}
              subClass={summary.deltaCompletion >= 0 ? "text-emerald-600" : "text-rose-600"}
              borderClass="border-l-emerald-500"
            />
            <KpiCard
              label={t("reports.avgDelay")}
              value={summary.avgDelay.toFixed(1)}
              sub={t("reports.hours")}
              borderClass="border-l-amber-500"
            />
            <KpiCard
              label={t("reports.blockers")}
              value={summary.blockers}
              sub={t("reports.ofAssigned", { count: summary.assigned })}
              borderClass="border-l-rose-500"
            />
          </View>

          <View className="mx-4 mt-3 rounded-xl bg-white border border-slate-200 p-4">
            <Text className="text-xs uppercase tracking-wide text-slate-500 font-semibold">
              {t("reports.topPerformers")}
            </Text>
            {topRows.length === 0 ? (
              <Text className="text-sm text-slate-500 text-center py-6">
                {t("reports.empty")}
              </Text>
            ) : (
              <TopBarChart rows={topRows} />
            )}
          </View>

          <View className="mx-4 mt-3 rounded-xl bg-white border border-slate-200 p-3">
            <Text className="text-xs uppercase tracking-wide text-slate-500 font-semibold mb-2 px-1">
              {t("reports.byEmployee")}
            </Text>
            <View className="gap-2">
              {report!.current.map((r) => {
                const yoy = yoyById.get(r.user_id);
                const dComp = yoy ? r.completion_pct - yoy.completion_pct : 0;
                const dDelay = yoy ? r.avg_delay_hours - yoy.avg_delay_hours : 0;
                return (
                  <View
                    key={r.user_id}
                    className="rounded-lg border border-slate-200 bg-slate-50 p-3"
                  >
                    <Text className="text-sm font-semibold text-slate-900" numberOfLines={1}>
                      {r.full_name}
                    </Text>
                    <Text className="text-[11px] text-slate-500" numberOfLines={1}>
                      {r.email}
                    </Text>
                    <View className="flex-row flex-wrap gap-x-4 gap-y-1 mt-2">
                      <Stat label={t("reports.assigned")} value={String(r.assigned)} />
                      <Stat label={t("reports.done")} value={String(r.done)} />
                      <Stat
                        label={t("reports.completionPct")}
                        value={`${r.completion_pct.toFixed(1)}%`}
                      />
                      <Stat
                        label={t("reports.avgDelay")}
                        value={r.avg_delay_hours.toFixed(1)}
                      />
                      <Stat label={t("reports.blockers")} value={String(r.blockers)} />
                      <Stat label={t("reports.score")} value={String(r.score)} />
                    </View>
                    {yoy ? (
                      <View className="flex-row gap-3 mt-1.5">
                        <Text
                          className={`text-[11px] font-mono ${
                            dComp >= 0 ? "text-emerald-600" : "text-rose-600"
                          }`}
                        >
                          Δ% {dComp >= 0 ? "+" : ""}{dComp.toFixed(1)}
                        </Text>
                        <Text
                          className={`text-[11px] font-mono ${
                            dDelay <= 0 ? "text-emerald-600" : "text-rose-600"
                          }`}
                        >
                          Δh {dDelay >= 0 ? "+" : ""}{dDelay.toFixed(1)}
                        </Text>
                      </View>
                    ) : null}
                  </View>
                );
              })}
            </View>
          </View>
        </>
      )}
    </ScrollView>
  );
}

function DeptChip({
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
      className={`px-3 py-1.5 rounded-full border ${
        active
          ? "bg-indigo-600 border-indigo-600"
          : "bg-white border-slate-300 active:bg-slate-100"
      }`}
    >
      <Text className={`text-xs font-medium ${active ? "text-white" : "text-slate-700"}`}>
        {label}
      </Text>
    </Pressable>
  );
}

function KpiCard({
  label,
  value,
  sub,
  subClass,
  borderClass,
}: {
  label: string;
  value: number | string;
  sub?: string;
  subClass?: string;
  borderClass: string;
}) {
  return (
    <View
      className={`flex-1 min-w-[45%] rounded-xl bg-white border border-slate-200 border-l-4 ${borderClass} p-3`}
    >
      <Text className="text-[10px] uppercase tracking-wide text-slate-500 font-semibold">
        {label}
      </Text>
      <Text className="text-2xl font-bold text-slate-900 mt-1">{value}</Text>
      {sub ? (
        <Text className={`text-[10px] mt-0.5 ${subClass ?? "text-slate-500"}`} numberOfLines={1}>
          {sub}
        </Text>
      ) : null}
    </View>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <View>
      <Text className="text-[10px] uppercase tracking-wide text-slate-500 font-semibold">
        {label}
      </Text>
      <Text className="text-sm font-mono text-slate-900">{value}</Text>
    </View>
  );
}

function TopBarChart({ rows }: { rows: KPIRow[] }) {
  const width = 320;
  const rowH = 28;
  const labelW = 110;
  const padR = 36;
  const barW = width - labelW - padR;
  const height = rows.length * rowH + 8;

  return (
    <View className="mt-2">
      <Svg width={width} height={height}>
        <G>
          <Line
            x1={labelW}
            y1={0}
            x2={labelW}
            y2={height}
            stroke="#e2e8f0"
            strokeWidth={1}
          />
          {rows.map((r, i) => {
            const y = i * rowH + 4;
            const w = Math.max(2, (r.completion_pct / 100) * barW);
            const name = r.full_name.length > 14 ? r.full_name.slice(0, 13) + "…" : r.full_name;
            return (
              <G key={r.user_id}>
                <SvgText
                  x={labelW - 6}
                  y={y + rowH / 2 + 4}
                  fontSize={11}
                  fill="#475569"
                  textAnchor="end"
                >
                  {name}
                </SvgText>
                <Rect
                  x={labelW}
                  y={y + 4}
                  width={w}
                  height={rowH - 12}
                  rx={3}
                  fill="#4f46e5"
                />
                <SvgText
                  x={labelW + w + 4}
                  y={y + rowH / 2 + 4}
                  fontSize={10}
                  fill="#1e293b"
                >
                  {r.completion_pct.toFixed(0)}%
                </SvgText>
              </G>
            );
          })}
        </G>
      </Svg>
    </View>
  );
}
