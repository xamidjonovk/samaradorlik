import Image from "next/image";
import { TaskCard } from "./TaskCard";
import { Badge } from "@vo/components/ui/Badge";
import type { Deputy, Task } from "@vo/lib/types";

interface DeputyTaskGroupProps {
  deputy: Deputy;
  tasks: Task[];
}

export function DeputyTaskGroup({ deputy, tasks }: DeputyTaskGroupProps) {
  return (
    <section
      aria-labelledby={`deputy-${deputy.id}-heading`}
      className="border border-border rounded-xl overflow-hidden bg-white dark:bg-zinc-900 shadow-sm"
    >
      {/* Deputy header */}
      <div className="flex items-center gap-4 px-5 py-4 bg-gradient-to-r from-primary-50 to-transparent dark:from-primary-950/30 border-b border-border">
        {/* Avatar */}
        <div className="relative w-12 h-12 shrink-0">
          <Image
            src="/placeholders/deputy-avatar.svg"
            alt={`${deputy.full_name} rasmi`}
            width={48}
            height={48}
            className="rounded-full border-2 border-primary-200 dark:border-primary-800 object-cover bg-primary-100 dark:bg-primary-950"
          />
          {/* FIX 9: title attr is mouse-only tooltip — unreliable for screen readers. Kept aria-label
              and added role="img" so assistive tech announces the badge correctly. */}
          {deputy.is_governor && (
            <span
              role="img"
              aria-label="Hokim belgisi"
              className="absolute -bottom-0.5 -right-0.5 w-4 h-4 bg-accent-500 rounded-full border-2 border-white dark:border-zinc-900"
            />
          )}
        </div>

        {/* Name + position */}
        <div className="flex-1 min-w-0">
          <h3
            id={`deputy-${deputy.id}-heading`}
            className="font-semibold text-base truncate"
          >
            {deputy.full_name}
          </h3>
          <p className="text-sm text-muted-foreground truncate">{deputy.position}</p>
        </div>

        {/* Task count badge */}
        <Badge variant="primary" className="shrink-0">
          {tasks.length} ta topshiriq
        </Badge>
      </div>

      {/* Tasks list */}
      <div className="p-4 space-y-3">
        {tasks.map((task) => (
          <TaskCard key={task.id} task={task} />
        ))}
      </div>
    </section>
  );
}
