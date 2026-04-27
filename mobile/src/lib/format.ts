import { format, formatDistanceToNowStrict } from "date-fns";
import { uz } from "date-fns/locale/uz";
import { enUS } from "date-fns/locale/en-US";
import { getLocale, t } from "../i18n";

function localeFor() {
  return getLocale() === "en" ? enUS : uz;
}

export function formatDateTime(iso?: string): string {
  if (!iso) return t("common.dash");
  return format(new Date(iso), "d MMM yyyy, HH:mm", { locale: localeFor() });
}

export function formatDateShort(iso?: string): string {
  if (!iso) return t("common.dash");
  return format(new Date(iso), "d MMM", { locale: localeFor() });
}

export function formatTime(iso?: string): string {
  if (!iso) return t("common.dash");
  return format(new Date(iso), "HH:mm");
}

export type CountdownTone = "ok" | "soon" | "overdue";

export interface Countdown {
  value: string;
  tone: CountdownTone;
}

export function formatCountdown(iso?: string, now: Date = new Date()): Countdown | null {
  if (!iso) return null;
  const target = new Date(iso).getTime();
  const diff = target - now.getTime();
  const abs = Math.abs(diff);
  const days = Math.floor(abs / 86_400_000);
  const hours = Math.floor((abs % 86_400_000) / 3_600_000);
  const mins = Math.floor((abs % 3_600_000) / 60_000);

  let value: string;
  if (days >= 1) value = `${days}${t("common.unitDay")} ${hours}${t("common.unitHour")}`;
  else if (hours >= 1) value = `${hours}${t("common.unitHour")} ${mins}${t("common.unitMin")}`;
  else value = `${mins}${t("common.unitMin")}`;

  let tone: CountdownTone = "ok";
  if (diff < 0) tone = "overdue";
  else if (diff <= 24 * 3_600_000) tone = "soon";
  return { value, tone };
}

export function formatRelative(iso?: string, now: Date = new Date()): string {
  if (!iso) return t("common.dash");
  const target = new Date(iso);
  const diff = now.getTime() - target.getTime();
  if (diff < 60_000) return t("common.justNow");
  return formatDistanceToNowStrict(target, {
    addSuffix: true,
    locale: localeFor(),
  });
}

export function formatDeadline(iso?: string): string {
  if (!iso) return t("common.dash");
  const d = new Date(iso);
  const today = new Date();
  const diffDays = Math.round(
    (d.getTime() - today.setHours(0, 0, 0, 0)) / 86_400_000,
  );
  if (diffDays === 0) return t("common.today");
  if (diffDays === 1) return t("common.tomorrow");
  if (diffDays === -1) return t("common.yesterday");
  if (diffDays > 0 && diffDays < 7) return t("common.daysShort", { count: diffDays });
  return formatDateShort(iso);
}
