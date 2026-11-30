"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { MSIcon } from "@/components/ui/ms-icon";
import { recurrencesApi } from "@hokimiyat/shared/api";
import type { TaskRecurrence, RecurrenceType } from "@hokimiyat/shared/types";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

// ─── Helpers ─────────────────────────────────────────────────────────────────

const DOW_LABELS: Record<number, string> = {
  0: "Dushanba",
  1: "Seshanba",
  2: "Chorshanba",
  3: "Payshanba",
  4: "Juma",
  5: "Shanba",
  6: "Yakshanba",
};

/** Format "HH:MM:SS" → "HH:MM". Falls back gracefully for null/undefined. */
function fmtTime(t: string | null | undefined): string {
  if (!t) return "—";
  return t.slice(0, 5);
}

/** Build a human-readable schedule description for structured rows. */
function describeSchedule(r: TaskRecurrence): string {
  const type = r.recurrence_type as RecurrenceType;
  const time = fmtTime(r.time_of_day);

  switch (type) {
    case "daily":
      return `Kunlik, ${time}`;
    case "weekly": {
      const day = r.day_of_week != null ? DOW_LABELS[r.day_of_week] ?? `${r.day_of_week}-kun` : "?";
      return `Haftalik, ${day} ${time}`;
    }
    case "monthly":
      return `Oylik, har oy ${r.day_of_month ?? "?"}-sana ${time}`;
    case "quarterly":
      return `Choraklik, har chorak ${r.day_of_month ?? "?"}-sana ${time}`;
    default:
      return type;
  }
}

// ─── Page ────────────────────────────────────────────────────────────────────

export default function RecurrencesPage() {
  const qc = useQueryClient();

  const { data: recurrences, isLoading } = useQuery({
    queryKey: ["recurrences"],
    queryFn: () => recurrencesApi.list().then((r) => r.data as TaskRecurrence[]),
  });

  const toggleActiveMut = useMutation({
    mutationFn: ({ id, active }: { id: string; active: boolean }) =>
      recurrencesApi.update(id, { active }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["recurrences"] }),
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => recurrencesApi.remove(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["recurrences"] }),
  });

  return (
    <div className="p-4 sm:p-6 space-y-4">
      <div className="flex items-center gap-2">
        <Link href="/admin">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <MSIcon name="arrow_back" className="h-4 w-4" />
          </Button>
        </Link>
        <div className="flex-1">
          <h1 className="text-xl sm:text-2xl font-bold">Takrorlanuvchi topshiriqlar</h1>
          <p className="text-xs text-muted-foreground">
            Yangi takrorlanuvchi topshiriqlar topshiriq yaratish formasida tuziladi
          </p>
        </div>
      </div>

      <Card className="overflow-hidden">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Nom</TableHead>
              <TableHead>Jadval</TableHead>
              <TableHead>Holat</TableHead>
              <TableHead>Keyingi</TableHead>
              <TableHead>Oxirgi</TableHead>
              <TableHead className="text-right">Amallar</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              Array.from({ length: 4 }).map((_, i) => (
                <TableRow key={i}>
                  {Array.from({ length: 6 }).map((__, j) => (
                    <TableCell key={j}>
                      <Skeleton className="h-4 w-full" />
                    </TableCell>
                  ))}
                </TableRow>
              ))
            ) : (recurrences ?? []).length === 0 ? (
              <TableRow>
                <TableCell
                  colSpan={6}
                  className="text-center text-sm text-muted-foreground py-10"
                >
                  Hozircha takrorlanuvchi topshiriqlar yo&apos;q
                </TableCell>
              </TableRow>
            ) : (
              (recurrences ?? []).map((r) => {
                const isStructured = r.recurrence_type != null;
                return (
                  <TableRow key={r.id}>
                    <TableCell className="font-medium">{r.name}</TableCell>

                    {/* Schedule display */}
                    <TableCell className="text-sm">
                      {isStructured ? (
                        describeSchedule(r)
                      ) : (
                        <span className="inline-flex items-center gap-2 flex-wrap">
                          <span className="font-mono text-xs">{r.cron_expr}</span>
                          <Badge
                            variant="secondary"
                            className="text-[10px] bg-slate-100 text-slate-500 hover:bg-slate-100 shrink-0"
                          >
                            eski format
                          </Badge>
                        </span>
                      )}
                    </TableCell>

                    {/* Active badge — toggle only on structured rows */}
                    <TableCell>
                      {isStructured ? (
                        <button
                          type="button"
                          disabled={toggleActiveMut.isPending}
                          onClick={() =>
                            toggleActiveMut.mutate({ id: r.id, active: !r.active })
                          }
                          title={r.active ? "O'chirish" : "Yoqish"}
                          className="focus:outline-none"
                        >
                          <Badge
                            variant="secondary"
                            className={
                              r.active
                                ? "bg-emerald-100 text-emerald-700 hover:bg-emerald-200 cursor-pointer"
                                : "bg-slate-100 text-slate-600 hover:bg-slate-200 cursor-pointer"
                            }
                          >
                            {r.active ? "Faol" : "O'chirilgan"}
                          </Badge>
                        </button>
                      ) : (
                        <Badge
                          variant="secondary"
                          className={
                            r.active
                              ? "bg-emerald-100 text-emerald-700 hover:bg-emerald-100"
                              : "bg-slate-100 text-slate-600 hover:bg-slate-100"
                          }
                        >
                          {r.active ? "Faol" : "O'chirilgan"}
                        </Badge>
                      )}
                    </TableCell>

                    <TableCell className="font-mono text-xs">
                      {r.next_run_at
                        ? new Date(r.next_run_at).toLocaleString("uz-UZ", {
                            day: "numeric",
                            month: "short",
                            hour: "2-digit",
                            minute: "2-digit",
                          })
                        : "—"}
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      {r.last_run_at
                        ? new Date(r.last_run_at).toLocaleString("uz-UZ", {
                            day: "numeric",
                            month: "short",
                            hour: "2-digit",
                            minute: "2-digit",
                          })
                        : "—"}
                    </TableCell>

                    <TableCell className="text-right">
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label="O'chirish"
                        loading={deleteMut.isPending}
                        onClick={() => {
                          if (confirm(`"${r.name}" o'chirilsinmi?`)) {
                            deleteMut.mutate(r.id);
                          }
                        }}
                      >
                        <MSIcon name="delete" className="h-4 w-4 text-destructive" />
                      </Button>
                    </TableCell>
                  </TableRow>
                );
              })
            )}
          </TableBody>
        </Table>
      </Card>
    </div>
  );
}
