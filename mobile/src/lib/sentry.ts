import Constants from "expo-constants";

type SentryModule = {
  init: (opts: Record<string, unknown>) => void;
  captureException: (e: unknown) => void;
  captureMessage: (m: string) => void;
};

let sentry: SentryModule | null = null;

export function initSentry(): void {
  const dsn =
    process.env.EXPO_PUBLIC_SENTRY_DSN ??
    (Constants.expoConfig?.extra?.sentryDsn as string | undefined);

  if (!dsn) return;

  try {
    // Dynamic require so the bundle stays safe if @sentry/react-native is
    // not yet installed in the workspace.
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const mod = require("@sentry/react-native") as SentryModule;
    mod.init({
      dsn,
      environment: process.env.APP_ENV ?? Constants.expoConfig?.extra?.appEnv ?? "production",
      release:
        (Constants.expoConfig?.version as string | undefined) ??
        (Constants.nativeAppVersion as string | undefined),
      dist: String(
        (Constants.expoConfig?.ios?.buildNumber as string | undefined) ??
          (Constants.expoConfig?.android?.versionCode as number | undefined) ??
          "0",
      ),
      enableAutoSessionTracking: true,
      tracesSampleRate: 0.2,
      attachStacktrace: true,
    });
    sentry = mod;
  } catch {
    // Module not installed — skip silently.
  }
}

export function captureException(e: unknown): void {
  if (sentry) sentry.captureException(e);
  else if (__DEV__) console.error("[sentry-stub]", e);
}

export function captureMessage(m: string): void {
  if (sentry) sentry.captureMessage(m);
  else if (__DEV__) console.log("[sentry-stub]", m);
}
