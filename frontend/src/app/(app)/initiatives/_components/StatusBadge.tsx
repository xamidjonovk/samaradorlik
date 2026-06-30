import { Badge } from "@/components/ui/badge";
import type { InitiativeStatus } from "@hokimiyat/shared/types";

// Centralized labels & colors for Initiative statuses — no i18n lib; all Uzbek latin.
export const INITIATIVE_STATUS_LABEL: Record<InitiativeStatus, string> = {
  draft: "Qoralama",
  new: "Yangi",
  approved: "Tasdiqlangan",
  rejected: "Rad etilgan",
};

// spec: draft→gray, new→blue, approved→emerald, rejected→red
const STATUS_CLASS: Record<InitiativeStatus, string> = {
  draft: "bg-gray-100 text-gray-600 hover:bg-gray-100",
  new: "bg-blue-100 text-blue-700 hover:bg-blue-100",
  approved: "bg-emerald-100 text-emerald-700 hover:bg-emerald-100",
  rejected: "bg-red-100 text-red-700 hover:bg-red-100",
};

interface StatusBadgeProps {
  status: InitiativeStatus;
  className?: string;
}

export function StatusBadge({ status, className }: StatusBadgeProps) {
  return (
    <Badge className={`${STATUS_CLASS[status]} border-0 ${className ?? ""}`}>
      {INITIATIVE_STATUS_LABEL[status]}
    </Badge>
  );
}
