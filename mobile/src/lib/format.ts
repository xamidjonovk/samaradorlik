import { format } from "date-fns";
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
