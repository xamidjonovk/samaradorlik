"use client";

import type {
  DashboardDeadlineSchedule,
  DashboardPeriod,
} from "@hokimiyat/shared/types";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

export const DEFAULT_DEADLINE_SCHEDULE: DashboardDeadlineSchedule = {
  use_default: true,
  time: "20:00",
  weekday: 4,
  month_day: 10,
  quarterly_dates: ["03-31", "06-30", "09-30", "12-31"],
};

const WEEKDAYS = [
  "Dushanba",
  "Seshanba",
  "Chorshanba",
  "Payshanba",
  "Juma",
  "Shanba",
  "Yakshanba",
];

function copyDefault(): DashboardDeadlineSchedule {
  return { ...DEFAULT_DEADLINE_SCHEDULE, quarterly_dates: [...DEFAULT_DEADLINE_SCHEDULE.quarterly_dates] };
}

export function deadlineSchedule(
  value?: DashboardDeadlineSchedule | null,
): DashboardDeadlineSchedule {
  if (!value) return copyDefault();
  return {
    ...copyDefault(),
    ...value,
    quarterly_dates: [...value.quarterly_dates] as DashboardDeadlineSchedule["quarterly_dates"],
  };
}

export default function DeadlineScheduleFields({
  period,
  value,
  onChange,
}: {
  period: DashboardPeriod;
  value: DashboardDeadlineSchedule;
  onChange: (value: DashboardDeadlineSchedule) => void;
}) {
  const currentYear = new Date().getFullYear();
  const setCustom = (patch: Partial<DashboardDeadlineSchedule>) =>
    onChange({ ...value, ...patch, use_default: false });

  const reset = () => onChange(copyDefault());

  return (
    <div className="rounded-lg border bg-muted/20 p-3 space-y-3">
      <div>
        <p className="text-sm font-semibold">Topshirish muddatini belgilang</p>
        <p className="text-[11px] text-muted-foreground">
          Hisobot qaysi sana va vaqtda topshirilishini tanlang.
        </p>
      </div>
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <label className="flex items-center gap-2 text-sm font-medium">
          <input
            type="checkbox"
            checked={value.use_default}
            onChange={(event) =>
              event.target.checked
                ? reset()
                : onChange({ ...value, use_default: false })
            }
          />
          Standart muddatdan foydalanish
        </label>
        {!value.use_default && (
          <Button type="button" variant="outline" size="sm" onClick={reset}>
            Standartga qaytarish
          </Button>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {period === "weekly" && (
          <div className="space-y-1.5">
            <Label>Hafta kuni</Label>
            <Select
              disabled={value.use_default}
              value={String(value.weekday)}
              onValueChange={(weekday) => setCustom({ weekday: Number(weekday) })}
            >
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                {WEEKDAYS.map((label, index) => (
                  <SelectItem key={label} value={String(index)}>{label}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        )}

        {period === "monthly" && (
          <div className="space-y-1.5">
            <Label htmlFor="deadline-month-day">Oy sanasi</Label>
            <Input
              id="deadline-month-day"
              type="number"
              min={1}
              max={31}
              disabled={value.use_default}
              value={value.month_day}
              onChange={(event) =>
                setCustom({ month_day: Math.max(1, Math.min(31, Number(event.target.value) || 1)) })
              }
            />
          </div>
        )}

        {period === "quarterly" && value.quarterly_dates.map((date, index) => (
          <div key={index} className="space-y-1.5">
            <Label htmlFor={`quarter-date-${index}`}>{index + 1}-chorak sanasi</Label>
            <Input
              id={`quarter-date-${index}`}
              type="date"
              min={
                index === 0
                  ? `${currentYear}-01-01`
                  : `${currentYear}-${String(index * 3 + 1).padStart(2, "0")}-01`
              }
              max={
                index === 3
                  ? `${currentYear + 1}-01-31`
                  : `${currentYear}-${String(index * 3 + 4).padStart(2, "0")}-${index === 0 ? "30" : "31"}`
              }
              disabled={value.use_default}
              value={`${index === 3 && date.startsWith("01-") ? currentYear + 1 : currentYear}-${date}`}
              onChange={(event) => {
                if (!event.target.value) return;
                const dates = [...value.quarterly_dates] as DashboardDeadlineSchedule["quarterly_dates"];
                dates[index] = event.target.value.slice(5);
                setCustom({ quarterly_dates: dates });
              }}
            />
          </div>
        ))}

        <div className="space-y-1.5">
          <Label htmlFor={`deadline-time-${period}`}>Vaqt</Label>
          <Input
            id={`deadline-time-${period}`}
            type="time"
            disabled={value.use_default}
            value={value.time}
            onChange={(event) => setCustom({ time: event.target.value })}
          />
        </div>
      </div>

      <p className="text-[11px] text-muted-foreground">
        Standart: kunlik 20:00, haftalik juma 20:00, oylik 10-sana 20:00,
        choraklik 31-mart, 30-iyun, 30-sentabr va 31-dekabr 20:00.
        Telegram xabari topshiriq yaratilganda, muddatdan 1 soat oldin va fayl
        yuklanmasa 1 soat keyin yuboriladi.
      </p>
    </div>
  );
}
