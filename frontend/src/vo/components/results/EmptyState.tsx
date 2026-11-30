import { Inbox } from "lucide-react";

interface EmptyStateProps {
  title?: string;
  description?: string;
  icon?: React.ReactNode;
}

export function EmptyState({
  title = "Ma'lumot topilmadi",
  description = "Hozircha hech narsa yo'q.",
  icon,
}: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center py-16 px-6 text-center space-y-4">
      <div className="flex items-center justify-center w-16 h-16 rounded-2xl bg-muted">
        {icon ?? <Inbox className="h-8 w-8 text-muted-foreground" aria-hidden="true" />}
      </div>
      <div className="space-y-1">
        <h3 className="font-semibold text-base">{title}</h3>
        <p className="text-sm text-muted-foreground max-w-xs">{description}</p>
      </div>
    </div>
  );
}
