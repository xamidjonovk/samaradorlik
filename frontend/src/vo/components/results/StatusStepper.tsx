import { Check, Upload, FileText, Sparkles, CheckCircle } from "lucide-react";
import { cn } from "@vo/lib/cn";
import type { RecordingStatus } from "@vo/lib/types";

interface Step {
  id: RecordingStatus | "uploaded";
  label: string;
  icon: React.ReactNode;
}

const STEPS: Step[] = [
  {
    id: "uploaded",
    label: "Yuborildi",
    icon: <Upload className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: "transcribing",
    label: "Matnga aylantirilmoqda",
    icon: <FileText className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: "summarizing",
    label: "Tahlil qilinmoqda",
    icon: <Sparkles className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: "done",
    label: "Tayyor",
    icon: <CheckCircle className="h-4 w-4" aria-hidden="true" />,
  },
];

const STATUS_TO_STEP_INDEX: Record<RecordingStatus, number> = {
  uploaded: 0,
  transcribing: 1,
  summarizing: 2,
  done: 3,
  failed: 3,
};

interface StatusStepperProps {
  currentStatus: RecordingStatus | null;
}

export function StatusStepper({ currentStatus }: StatusStepperProps) {
  const currentIdx =
    currentStatus !== null ? (STATUS_TO_STEP_INDEX[currentStatus] ?? -1) : -1;
  const isFailed = currentStatus === "failed";

  return (
    <nav aria-label="Ishlov berish bosqichlari">
      {/* FIX 3: connector line used magic px offset causing misalignment at narrow widths.
          Replaced with percentage-based inset so line always connects circle centers. */}
      <ol className="flex items-start justify-between relative">
        <div
          className="absolute top-5 left-[12.5%] right-[12.5%] h-0.5 bg-border"
          aria-hidden="true"
        />

        {STEPS.map((step, idx) => {
          const isCompleted = idx < currentIdx;
          const isActive = idx === currentIdx && !isFailed;
          const isFail = isFailed && idx === currentIdx;

          return (
            <li
              key={step.id}
              className="flex flex-col items-center gap-2 flex-1 relative z-10"
            >
              {/* Step circle */}
              <div
                className={cn(
                  "w-10 h-10 rounded-full flex items-center justify-center",
                  "border-2 transition-all duration-300",
                  {
                    // Completed
                    "bg-emerald-600 border-emerald-600 text-white": isCompleted,
                    // Active with spinner
                    "bg-primary-800 border-primary-800 text-white": isActive,
                    // Failed
                    "bg-red-600 border-red-600 text-white": isFail,
                    // Pending
                    "bg-white dark:bg-zinc-900 border-border text-muted-foreground":
                      !isCompleted && !isActive && !isFail,
                  }
                )}
                aria-current={isActive ? "step" : undefined}
              >
                {isCompleted ? (
                  <Check className="h-4 w-4" aria-hidden="true" />
                ) : isActive ? (
                  <span className="relative flex">
                    <span
                      className="absolute inset-0 rounded-full bg-white/30 animate-ping"
                      aria-hidden="true"
                    />
                    {step.icon}
                  </span>
                ) : (
                  step.icon
                )}
              </div>

              {/* Label */}
              <span
                className={cn(
                  "text-xs text-center leading-tight max-w-20",
                  {
                    "text-emerald-600 font-medium": isCompleted,
                    "text-primary-700 dark:text-primary-400 font-semibold": isActive,
                    "text-red-600 font-medium": isFail,
                    "text-muted-foreground": !isCompleted && !isActive && !isFail,
                  }
                )}
              >
                {isFail ? "Xatolik" : step.label}
              </span>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
