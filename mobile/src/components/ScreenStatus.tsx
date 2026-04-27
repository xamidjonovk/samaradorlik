import { Component, type ReactNode } from "react";
import { ActivityIndicator, Pressable, Text, View } from "react-native";
import { router } from "expo-router";
import Svg, { Path } from "react-native-svg";
import { t } from "../i18n";
import { captureException } from "../lib/sentry";

export function LoadingState({ tint = "#4f46e5" }: { tint?: string }) {
  return (
    <View className="flex-1 items-center justify-center bg-slate-50">
      <ActivityIndicator size="large" color={tint} />
    </View>
  );
}

export function extractErrorMessage(err: unknown): string | null {
  if (!err) return null;
  const e = err as {
    response?: { data?: { detail?: unknown } };
    message?: string;
  };
  const detail = e?.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (typeof e?.message === "string" && e.message.trim()) return e.message;
  return null;
}

interface ErrorStateProps {
  title?: string;
  message?: string | null;
  detail?: string | null;
  onRetry?: () => void;
  retryLabel?: string;
  showBack?: boolean;
  homeHref?: `/${string}`;
}

function goBackOrHome(homeHref: `/${string}` = "/") {
  if (router.canGoBack()) {
    router.back();
  } else {
    router.replace(homeHref);
  }
}

export function ErrorState({
  title,
  message,
  detail,
  onRetry,
  retryLabel,
  showBack = true,
  homeHref = "/",
}: ErrorStateProps) {
  return (
    <View className="flex-1 items-center justify-center bg-slate-50 px-6">
      <View className="w-16 h-16 rounded-full bg-rose-100 items-center justify-center mb-3">
        <WarnIcon color="#be123c" size={28} />
      </View>
      <Text className="text-base font-semibold text-slate-900 text-center">
        {title ?? t("common.loadError")}
      </Text>
      {message ? (
        <Text className="text-sm text-slate-600 mt-1.5 text-center">
          {message}
        </Text>
      ) : null}
      {detail ? (
        <Text className="text-xs text-slate-400 mt-1 text-center" numberOfLines={3}>
          {detail}
        </Text>
      ) : null}
      <View className="flex-row gap-2 mt-5">
        {showBack ? (
          <Pressable
            onPress={() => goBackOrHome(homeHref)}
            className="px-4 py-2.5 rounded-xl bg-slate-100 active:bg-slate-200"
          >
            <Text className="text-sm font-semibold text-slate-700">
              {t("common.goBack")}
            </Text>
          </Pressable>
        ) : null}
        {onRetry ? (
          <Pressable
            onPress={onRetry}
            className="px-4 py-2.5 rounded-xl bg-indigo-600 active:bg-indigo-700"
          >
            <Text className="text-sm font-semibold text-white">
              {retryLabel ?? t("common.retry")}
            </Text>
          </Pressable>
        ) : null}
      </View>
    </View>
  );
}

interface BoundaryState {
  err: Error | null;
}

export class ScreenErrorBoundary extends Component<
  { children: ReactNode },
  BoundaryState
> {
  state: BoundaryState = { err: null };

  static getDerivedStateFromError(err: Error): BoundaryState {
    return { err };
  }

  componentDidCatch(err: Error) {
    captureException(err);
  }

  reset = () => {
    this.setState({ err: null });
  };

  render() {
    if (this.state.err) {
      return (
        <ErrorState
          title={t("common.unexpectedError")}
          message={t("common.errorScreenHint")}
          detail={this.state.err.message || String(this.state.err)}
          onRetry={this.reset}
        />
      );
    }
    return this.props.children;
  }
}

function WarnIcon({ color, size = 22 }: { color: string; size?: number }) {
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
