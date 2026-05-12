import { Badge } from "@/components/ui/badge";
import type { StartupStatus } from "@hokimiyat/shared/types";

const STATUS_LABEL: Record<StartupStatus, string> = {
  idea: "G'oya",
  mvp: "MVP",
  dev: "Dev",
  prod: "Prod",
};

const STATUS_CLASS: Record<StartupStatus, string> = {
  idea: "bg-yellow-100 text-yellow-700 hover:bg-yellow-100",
  mvp: "bg-blue-100 text-blue-700 hover:bg-blue-100",
  dev: "bg-purple-100 text-purple-700 hover:bg-purple-100",
  prod: "bg-emerald-100 text-emerald-700 hover:bg-emerald-100",
};

interface StatusBadgeProps {
  status: StartupStatus;
  className?: string;
}

export function StatusBadge({ status, className }: StatusBadgeProps) {
  return (
    <Badge className={`${STATUS_CLASS[status]} border-0 ${className ?? ""}`}>
      {STATUS_LABEL[status]}
    </Badge>
  );
}
