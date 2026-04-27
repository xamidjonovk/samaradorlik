import { useCallback, useMemo } from "react";
import {
  ActivityIndicator,
  FlatList,
  Pressable,
  RefreshControl,
  Text,
  View,
} from "react-native";
import { router } from "expo-router";
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import Svg, { Path } from "react-native-svg";
import { notificationsApi } from "../src/lib/api";
import { dismissAllTrayNotifications } from "../src/lib/push";
import { formatRelative } from "../src/lib/format";
import { t } from "../src/i18n";
import {
  ErrorState,
  extractErrorMessage,
} from "../src/components/ScreenStatus";

const PAGE_SIZE = 30;

type NotifType =
  | "task_assigned"
  | "task_status_changed"
  | "task_completed"
  | "deadline_48h"
  | "deadline_24h"
  | "deadline_missed"
  | "blocker_created"
  | "blocker_resolved"
  | "new_comment"
  | "weekly_digest"
  | "score_changed"
  | "deadline_request_created"
  | "deadline_request_approved"
  | "deadline_request_rejected"
  | "report_ready"
  | "manual.broadcast";

interface NotificationItem {
  id: string;
  user_id: string;
  type: NotifType;
  title: string;
  body: string;
  data: Record<string, unknown>;
  is_read: boolean;
  read_at: string | null;
  channel: string;
  created_at: string;
}

interface NotificationListResponse {
  items: NotificationItem[];
  total: number;
  unread: number;
  page: number;
  page_size: number;
}

export default function NotificationsScreen() {
  const qc = useQueryClient();

  const { data, isLoading, isFetching, refetch, isError, error } = useQuery({
    queryKey: ["notifications", { page: 1, page_size: PAGE_SIZE }],
    queryFn: () =>
      notificationsApi
        .list({ page: 1, page_size: PAGE_SIZE })
        .then((r) => r.data as NotificationListResponse),
    placeholderData: keepPreviousData,
  });

  const items = data?.items ?? [];
  const unread = data?.unread ?? 0;

  const markRead = useMutation({
    mutationFn: (id: string) => notificationsApi.markRead(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["notifications"] });
    },
  });

  const markAllRead = useMutation({
    mutationFn: () => notificationsApi.markAllRead(),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["notifications"] });
      void dismissAllTrayNotifications();
    },
  });

  const onPressItem = useCallback(
    (item: NotificationItem) => {
      if (!item.is_read) markRead.mutate(item.id);
      const target = routeFor(item);
      if (target) router.push(target);
    },
    [markRead],
  );

  const headerRight = useMemo(() => {
    if (unread === 0) return null;
    return (
      <Pressable
        onPress={() => markAllRead.mutate()}
        disabled={markAllRead.isPending}
        className="px-3 py-1.5 rounded-full bg-indigo-50 active:bg-indigo-100"
      >
        <Text className="text-xs font-semibold text-indigo-700">
          {t("notifications.markAllRead")}
        </Text>
      </Pressable>
    );
  }, [unread, markAllRead]);

  return (
    <View className="flex-1 bg-slate-50">
      <View className="px-4 pt-3 pb-3 bg-white border-b border-slate-200 flex-row items-center justify-between">
        <View className="flex-row items-baseline gap-2">
          <Text className="text-base font-semibold text-slate-900">
            {t("notifications.title")}
          </Text>
          {unread > 0 ? (
            <View className="px-2 py-0.5 rounded-full bg-rose-100">
              <Text className="text-[11px] font-semibold text-rose-700">
                {unread}
              </Text>
            </View>
          ) : null}
        </View>
        {headerRight}
      </View>

      {isLoading ? (
        <View className="flex-1 items-center justify-center">
          <ActivityIndicator />
        </View>
      ) : isError && !data ? (
        <ErrorState
          title={t("notifications.loadError")}
          detail={extractErrorMessage(error)}
          onRetry={() => refetch()}
        />
      ) : (
        <FlatList
          data={items}
          keyExtractor={(it) => it.id}
          contentContainerClassName="p-3 gap-2 pb-28"
          refreshControl={
            <RefreshControl
              refreshing={isFetching && !isLoading}
              onRefresh={() => refetch()}
            />
          }
          ListEmptyComponent={
            <View className="items-center py-20 px-6">
              <View className="w-14 h-14 rounded-full bg-slate-200 items-center justify-center mb-3">
                <BellIcon color="#64748b" size={26} />
              </View>
              <Text className="text-sm font-medium text-slate-700">
                {t("notifications.empty")}
              </Text>
              <Text className="text-xs text-slate-500 mt-1 text-center">
                {t("notifications.emptyHint")}
              </Text>
            </View>
          }
          renderItem={({ item }) => (
            <NotificationRow item={item} onPress={onPressItem} />
          )}
        />
      )}
    </View>
  );
}

function NotificationRow({
  item,
  onPress,
}: {
  item: NotificationItem;
  onPress: (item: NotificationItem) => void;
}) {
  const meta = META_FOR_TYPE[item.type] ?? META_DEFAULT;
  return (
    <Pressable
      onPress={() => onPress(item)}
      className={`flex-row gap-3 rounded-2xl border p-3 active:bg-slate-100 ${
        item.is_read
          ? "bg-white border-slate-200"
          : "bg-indigo-50/40 border-indigo-100"
      }`}
    >
      <View
        className={`w-10 h-10 rounded-2xl items-center justify-center ${meta.bg}`}
      >
        <meta.Icon color={meta.fgHex} size={20} />
      </View>
      <View className="flex-1 min-w-0">
        <View className="flex-row items-baseline gap-2">
          <Text
            className={`flex-1 text-[13px] leading-5 ${
              item.is_read
                ? "font-medium text-slate-800"
                : "font-semibold text-slate-900"
            }`}
            numberOfLines={2}
          >
            {item.title}
          </Text>
          {!item.is_read ? (
            <View className="w-2 h-2 rounded-full bg-indigo-500 mt-1" />
          ) : null}
        </View>
        {item.body ? (
          <Text className="text-xs text-slate-500 mt-0.5" numberOfLines={2}>
            {item.body}
          </Text>
        ) : null}
        <View className="flex-row items-center gap-2 mt-1.5">
          <View className={`px-2 py-0.5 rounded-full ${meta.pillBg}`}>
            <Text className={`text-[10px] font-medium ${meta.pillFg}`}>
              {t(meta.labelKey)}
            </Text>
          </View>
          <Text className="text-[11px] text-slate-400">
            {formatRelative(item.created_at)}
          </Text>
        </View>
      </View>
    </Pressable>
  );
}

function routeFor(item: NotificationItem): `/${string}` | null {
  const taskId = (item.data?.task_id as string | undefined) ?? null;
  switch (item.type) {
    case "task_assigned":
    case "task_status_changed":
    case "task_completed":
    case "deadline_48h":
    case "deadline_24h":
    case "deadline_missed":
    case "new_comment":
    case "blocker_created":
    case "blocker_resolved":
    case "deadline_request_created":
    case "deadline_request_approved":
    case "deadline_request_rejected":
      return taskId ? `/tasks/${taskId}` : null;
    case "report_ready":
      return "/reports";
    case "weekly_digest":
    case "score_changed":
      return "/dashboard";
    case "manual.broadcast":
    default:
      return null;
  }
}

type IconProps = { color: string; size?: number };
type IconCmp = (p: IconProps) => JSX.Element;

interface TypeMeta {
  Icon: IconCmp;
  bg: string;
  fgHex: string;
  pillBg: string;
  pillFg: string;
  labelKey: string;
}

const META_DEFAULT: TypeMeta = {
  Icon: BellIcon,
  bg: "bg-slate-100",
  fgHex: "#475569",
  pillBg: "bg-slate-100",
  pillFg: "text-slate-600",
  labelKey: "notifications.typeOther",
};

const META_FOR_TYPE: Record<NotifType, TypeMeta> = {
  task_assigned: {
    Icon: ClipboardIcon,
    bg: "bg-indigo-100",
    fgHex: "#4338ca",
    pillBg: "bg-indigo-100",
    pillFg: "text-indigo-700",
    labelKey: "notifications.typeTask",
  },
  task_status_changed: {
    Icon: ClipboardIcon,
    bg: "bg-indigo-100",
    fgHex: "#4338ca",
    pillBg: "bg-indigo-100",
    pillFg: "text-indigo-700",
    labelKey: "notifications.typeTask",
  },
  task_completed: {
    Icon: CheckIcon,
    bg: "bg-emerald-100",
    fgHex: "#047857",
    pillBg: "bg-emerald-100",
    pillFg: "text-emerald-700",
    labelKey: "notifications.typeTask",
  },
  deadline_48h: {
    Icon: ClockIcon,
    bg: "bg-amber-100",
    fgHex: "#b45309",
    pillBg: "bg-amber-100",
    pillFg: "text-amber-700",
    labelKey: "notifications.typeDeadline",
  },
  deadline_24h: {
    Icon: ClockIcon,
    bg: "bg-amber-100",
    fgHex: "#b45309",
    pillBg: "bg-amber-100",
    pillFg: "text-amber-700",
    labelKey: "notifications.typeDeadline",
  },
  deadline_missed: {
    Icon: ClockIcon,
    bg: "bg-rose-100",
    fgHex: "#be123c",
    pillBg: "bg-rose-100",
    pillFg: "text-rose-700",
    labelKey: "notifications.typeDeadline",
  },
  blocker_created: {
    Icon: WarnIcon,
    bg: "bg-rose-100",
    fgHex: "#be123c",
    pillBg: "bg-rose-100",
    pillFg: "text-rose-700",
    labelKey: "notifications.typeBlocker",
  },
  blocker_resolved: {
    Icon: CheckIcon,
    bg: "bg-emerald-100",
    fgHex: "#047857",
    pillBg: "bg-emerald-100",
    pillFg: "text-emerald-700",
    labelKey: "notifications.typeBlocker",
  },
  new_comment: {
    Icon: ChatIcon,
    bg: "bg-sky-100",
    fgHex: "#0369a1",
    pillBg: "bg-sky-100",
    pillFg: "text-sky-700",
    labelKey: "notifications.typeComment",
  },
  weekly_digest: {
    Icon: ChartIcon,
    bg: "bg-violet-100",
    fgHex: "#6d28d9",
    pillBg: "bg-violet-100",
    pillFg: "text-violet-700",
    labelKey: "notifications.typeDigest",
  },
  score_changed: {
    Icon: ChartIcon,
    bg: "bg-violet-100",
    fgHex: "#6d28d9",
    pillBg: "bg-violet-100",
    pillFg: "text-violet-700",
    labelKey: "notifications.typeScore",
  },
  deadline_request_created: {
    Icon: ClockIcon,
    bg: "bg-amber-100",
    fgHex: "#b45309",
    pillBg: "bg-amber-100",
    pillFg: "text-amber-700",
    labelKey: "notifications.typeRequest",
  },
  deadline_request_approved: {
    Icon: CheckIcon,
    bg: "bg-emerald-100",
    fgHex: "#047857",
    pillBg: "bg-emerald-100",
    pillFg: "text-emerald-700",
    labelKey: "notifications.typeRequest",
  },
  deadline_request_rejected: {
    Icon: WarnIcon,
    bg: "bg-rose-100",
    fgHex: "#be123c",
    pillBg: "bg-rose-100",
    pillFg: "text-rose-700",
    labelKey: "notifications.typeRequest",
  },
  report_ready: {
    Icon: ChartIcon,
    bg: "bg-sky-100",
    fgHex: "#0369a1",
    pillBg: "bg-sky-100",
    pillFg: "text-sky-700",
    labelKey: "notifications.typeReport",
  },
  "manual.broadcast": {
    Icon: BellIcon,
    bg: "bg-slate-100",
    fgHex: "#334155",
    pillBg: "bg-slate-100",
    pillFg: "text-slate-700",
    labelKey: "notifications.typeBroadcast",
  },
};

function BellIcon({ color, size = 22 }: IconProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M6 8a6 6 0 1 1 12 0c0 4 1.5 5.5 2 6.5H4c.5-1 2-2.5 2-6.5Zm4 9a2 2 0 0 0 4 0"
        stroke={color}
        strokeWidth={1.8}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Svg>
  );
}

function ClipboardIcon({ color, size = 20 }: IconProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M9 4h6a1 1 0 0 1 1 1v2H8V5a1 1 0 0 1 1-1Zm-3 3h12v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V7Z"
        stroke={color}
        strokeWidth={1.8}
        strokeLinejoin="round"
      />
    </Svg>
  );
}

function CheckIcon({ color, size = 20 }: IconProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="m5 13 4 4 10-10"
        stroke={color}
        strokeWidth={2}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Svg>
  );
}

function ClockIcon({ color, size = 20 }: IconProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M12 7v5l3 2m6-2a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z"
        stroke={color}
        strokeWidth={1.8}
        strokeLinecap="round"
      />
    </Svg>
  );
}

function WarnIcon({ color, size = 20 }: IconProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M12 4 2.5 20h19L12 4Zm0 6v5m0 2.5v.5"
        stroke={color}
        strokeWidth={1.8}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Svg>
  );
}

function ChatIcon({ color, size = 20 }: IconProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M4 6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-7l-4 4v-4H6a2 2 0 0 1-2-2V6Z"
        stroke={color}
        strokeWidth={1.8}
        strokeLinejoin="round"
      />
    </Svg>
  );
}

function ChartIcon({ color, size = 20 }: IconProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M4 20V10m6 10V4m6 16v-7m6 7v-4M3 20.5h18"
        stroke={color}
        strokeWidth={1.8}
        strokeLinecap="round"
      />
    </Svg>
  );
}
