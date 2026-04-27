import { Platform } from "react-native";
import Constants from "expo-constants";
import * as Device from "expo-device";
import * as Notifications from "expo-notifications";
import messaging, {
  FirebaseMessagingTypes,
} from "@react-native-firebase/messaging";
import { router } from "expo-router";
import type { QueryClient } from "@tanstack/react-query";
import { devicesApi, notificationPoliciesApi } from "./api";
import {
  clearDeviceRegistration,
  getDeviceIdSync,
  getFcmTokenSync,
  setDeviceRegistration,
} from "./storage";

type PushPriority = "high" | "normal" | "low";

interface NotificationPolicy {
  event_type: string;
  enabled: boolean;
  priority: PushPriority;
  ttl_seconds: number;
  android_channel_id: string | null;
  ios_interruption_level:
    | "active"
    | "passive"
    | "time_sensitive"
    | "critical";
  require_biometric_unlock: boolean;
  quiet_hours_respect: boolean;
}

// Channel-ID versioning policy: Android caches a channel's sound at first
// creation — editing setNotificationChannelAsync after that is a no-op for
// sound. To change the sound (or importance), BUMP the `_vN` suffix on the
// channel ID so a fresh channel is created. Keep backend
// NotificationPolicy.android_channel_id in sync with the bumped suffix, or
// legacy rows will continue firing the old channel's sound.
const DEFAULT_CHANNEL_ID = "default_v2";
// Custom sound bundled via expo-notifications plugin (app.json → sounds).
// Filename without extension matches res/raw/mixkit.wav on Android and the
// sound file in the iOS main bundle.
const DEFAULT_SOUND = "mixkit.wav";
const POLICY_CACHE_KEY = ["notification-policies"] as const;

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: true,
    shouldSetBadge: true,
    // Back-compat for older runtimes.
    shouldShowAlert: true,
  }),
});

export async function requestPushPermission(): Promise<boolean> {
  if (!Device.isDevice) return false;

  const authStatus = await messaging().requestPermission();
  const granted =
    authStatus === messaging.AuthorizationStatus.AUTHORIZED ||
    authStatus === messaging.AuthorizationStatus.PROVISIONAL;

  if (!granted) return false;

  // Also ensure expo-notifications permission (foreground + iOS presentation).
  const { status } = await Notifications.getPermissionsAsync();
  if (status !== "granted") {
    const req = await Notifications.requestPermissionsAsync({
      ios: {
        allowAlert: true,
        allowBadge: true,
        allowSound: true,
      },
    });
    return req.status === "granted";
  }
  return true;
}

function importanceForPriority(p: PushPriority): Notifications.AndroidImportance {
  switch (p) {
    case "high":
      return Notifications.AndroidImportance.HIGH;
    case "low":
      return Notifications.AndroidImportance.LOW;
    default:
      return Notifications.AndroidImportance.DEFAULT;
  }
}

export async function applyAndroidChannels(policies: NotificationPolicy[]) {
  if (Platform.OS !== "android") return;

  await Notifications.setNotificationChannelAsync(DEFAULT_CHANNEL_ID, {
    name: "General",
    importance: Notifications.AndroidImportance.DEFAULT,
    sound: DEFAULT_SOUND,
    enableVibrate: true,
  });

  const seen = new Set<string>([DEFAULT_CHANNEL_ID]);
  for (const p of policies) {
    const id = p.android_channel_id || p.event_type;
    if (!id || seen.has(id)) continue;
    seen.add(id);
    await Notifications.setNotificationChannelAsync(id, {
      name: p.event_type,
      importance: importanceForPriority(p.priority),
      sound: DEFAULT_SOUND,
      enableVibrate: true,
    });
  }
}

export async function loadAndApplyPolicies(qc: QueryClient) {
  try {
    const data = await qc.fetchQuery<NotificationPolicy[]>({
      queryKey: POLICY_CACHE_KEY,
      queryFn: async () => {
        const res = await notificationPoliciesApi.list();
        return res.data as NotificationPolicy[];
      },
      staleTime: 1000 * 60 * 30,
    });
    await applyAndroidChannels(data ?? []);
  } catch {
    // Policies optional — fall back to default channel only.
    if (Platform.OS === "android") {
      await Notifications.setNotificationChannelAsync(DEFAULT_CHANNEL_ID, {
        name: "General",
        importance: Notifications.AndroidImportance.DEFAULT,
        sound: DEFAULT_SOUND,
        enableVibrate: true,
      });
    }
  }
}

function currentAppVersion(): string | undefined {
  const v =
    (Constants.expoConfig?.version as string | undefined) ??
    (Constants.nativeAppVersion as string | undefined);
  return v ?? undefined;
}

async function registerTokenWithBackend(fcmToken: string) {
  const platform = Platform.OS === "ios" ? "ios" : "android";
  const existingId = getDeviceIdSync();
  const existingToken = getFcmTokenSync();

  if (existingId && existingToken === fcmToken) {
    try {
      await devicesApi.heartbeat(existingId, {
        app_version: currentAppVersion(),
      });
      return existingId;
    } catch {
      // Fall through to re-register if heartbeat failed (e.g. revoked).
    }
  }

  const res = await devicesApi.register({
    platform,
    fcm_token: fcmToken,
    app_version: currentAppVersion(),
  });
  const deviceId = (res.data as { id: string }).id;
  await setDeviceRegistration(deviceId, fcmToken);
  return deviceId;
}

export async function ensurePushRegistered(): Promise<string | null> {
  try {
    const granted = await requestPushPermission();
    if (!granted) return null;

    // iOS requires APNs token registration before FCM.
    if (Platform.OS === "ios") {
      await messaging().registerDeviceForRemoteMessages();
    }

    const token = await messaging().getToken();
    if (!token) return null;
    return await registerTokenWithBackend(token);
  } catch {
    return null;
  }
}

export async function dismissAllTrayNotifications(): Promise<void> {
  try {
    await Notifications.dismissAllNotificationsAsync();
    await Notifications.setBadgeCountAsync(0);
  } catch {
    // Best-effort — tray may already be empty or permission revoked.
  }
}

export async function unregisterPush(): Promise<void> {
  const id = getDeviceIdSync();
  if (id) {
    try {
      await devicesApi.unregister(id);
    } catch {
      // Server already pruned or network — continue clearing locally.
    }
  }
  await clearDeviceRegistration();
  try {
    await messaging().deleteToken();
  } catch {
    // best-effort
  }
}

type RouteTarget = string;

function routeFromPayload(data: Record<string, unknown> | undefined): RouteTarget | null {
  if (!data) return null;
  const route = data.route;
  if (typeof route === "string" && route.startsWith("/")) return route;

  const taskId = data.task_id;
  if (typeof taskId === "string" && taskId) return `/tasks/${taskId}`;

  const blockerId = data.blocker_id;
  if (typeof blockerId === "string" && blockerId) return `/blockers/${blockerId}`;

  const blockerTaskId = data.blocker_task_id;
  if (typeof blockerTaskId === "string" && blockerTaskId)
    return `/tasks/${blockerTaskId}`;

  if (data.reports === "1" || data.route_type === "reports") {
    const from = typeof data.from === "string" ? data.from : "";
    const to = typeof data.to === "string" ? data.to : "";
    const qs = [from && `from=${encodeURIComponent(from)}`, to && `to=${encodeURIComponent(to)}`]
      .filter(Boolean)
      .join("&");
    return qs ? `/reports?${qs}` : "/reports";
  }

  return null;
}

function navigateTo(route: RouteTarget) {
  // Delay slightly so the root stack is mounted.
  setTimeout(() => {
    try {
      router.push(route as Parameters<typeof router.push>[0]);
    } catch {
      // ignore malformed routes
    }
  }, 50);
}

export function attachPushListeners(qc: QueryClient): () => void {
  // Foreground FCM messages: invalidate + display via expo-notifications.
  const unsubOnMessage = messaging().onMessage(
    async (msg: FirebaseMessagingTypes.RemoteMessage) => {
      qc.invalidateQueries({ queryKey: ["notifications"] });

      const title =
        msg.notification?.title ?? (msg.data?.title as string | undefined) ?? "";
      const body =
        msg.notification?.body ?? (msg.data?.body as string | undefined) ?? "";
      const channelId =
        (msg.data?.android_channel_id as string | undefined) ??
        DEFAULT_CHANNEL_ID;

      if (!title && !body) return;

      await Notifications.scheduleNotificationAsync({
        content: {
          title,
          body,
          data: (msg.data ?? {}) as Record<string, unknown>,
          // iOS plays this bundled sound; Android uses the channel's sound.
          sound: DEFAULT_SOUND,
        },
        trigger: Platform.OS === "android" ? { channelId } as never : null,
      });
    },
  );

  // Token refresh → re-register.
  const unsubOnRefresh = messaging().onTokenRefresh(async (token: string) => {
    try {
      await registerTokenWithBackend(token);
    } catch {
      // ignore — next ensurePushRegistered() will retry
    }
  });

  // Background → foreground tap (notification opened app).
  const unsubOpened = messaging().onNotificationOpenedApp((msg) => {
    const route = routeFromPayload(msg?.data as Record<string, unknown> | undefined);
    if (route) navigateTo(route);
  });

  // Tap on local (foreground) notification.
  const tapSub = Notifications.addNotificationResponseReceivedListener(
    (response) => {
      const data = response.notification.request.content.data as
        | Record<string, unknown>
        | undefined;
      const route = routeFromPayload(data);
      if (route) navigateTo(route);
    },
  );

  // Cold start tap: killed-state initial notification.
  messaging()
    .getInitialNotification()
    .then((msg) => {
      if (!msg) return;
      const route = routeFromPayload(
        msg.data as Record<string, unknown> | undefined,
      );
      if (route) navigateTo(route);
    })
    .catch(() => {});

  return () => {
    unsubOnMessage();
    unsubOnRefresh();
    unsubOpened();
    tapSub.remove();
  };
}
