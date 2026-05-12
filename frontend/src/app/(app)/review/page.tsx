/**
 * /review — reviewer landing page.
 * Lists ENDED/DONE sessions that have any pending_review candidates.
 *
 * Projects: projects-v3fx
 */
"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { listReviewSessions, listCandidates } from "@/lib/reviewApi";
import type { ReviewSession } from "@/lib/reviewApi";

interface SessionRow {
  session: ReviewSession;
  pendingCount: number;
}

function formatAge(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 60) return `${mins} daqiqa oldin`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} soat oldin`;
  const days = Math.floor(hours / 24);
  return `${days} kun oldin`;
}

export default function ReviewLandingPage() {
  const [rows, setRows] = useState<SessionRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      try {
        const sessionsResp = await listReviewSessions();
        const ended = sessionsResp.data.filter(
          (s) => s.status === "ended" || s.status === "done"
        );

        // Fetch pending candidate counts in parallel
        const withCounts = await Promise.all(
          ended.map(async (s) => {
            try {
              const c = await listCandidates(s.id, "pending_review");
              return { session: s, pendingCount: c.total };
            } catch {
              return { session: s, pendingCount: 0 };
            }
          })
        );

        // Only show sessions with pending candidates
        setRows(withCounts.filter((r) => r.pendingCount > 0));
      } catch (err) {
        setError((err as Error).message);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  if (loading) {
    return (
      <div className="p-6 text-muted-foreground text-sm">Yuklanmoqda...</div>
    );
  }

  if (error) {
    return (
      <div className="p-6 text-destructive text-sm">Xato: {error}</div>
    );
  }

  return (
    <div className="p-6 max-w-4xl mx-auto space-y-4">
      <div>
        <h1 className="text-xl font-bold">Ko&apos;rib chiqish navbati</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Tasdiqlanishni kutayotgan AI vazifa takliflari bo&apos;lgan yig&apos;ilishlar
        </p>
      </div>

      {rows.length === 0 ? (
        <div className="rounded-lg border p-8 text-center text-muted-foreground text-sm">
          Hozircha ko&apos;rib chiqiladigan yig&apos;ilish yo&apos;q
        </div>
      ) : (
        <div className="rounded-lg border overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-muted/50">
              <tr>
                <th className="text-left px-4 py-3 font-medium">Yig&apos;ilish</th>
                <th className="text-left px-4 py-3 font-medium">Taklif</th>
                <th className="text-left px-4 py-3 font-medium">Yoshi</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody className="divide-y">
              {rows.map(({ session, pendingCount }) => (
                <tr key={session.id} className="hover:bg-muted/30 transition-colors">
                  <td className="px-4 py-3">
                    <span className="font-medium">
                      {session.title ?? `Yig'ilish ${session.started_at.slice(0, 10)}`}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-primary/10 text-primary px-2.5 py-0.5 text-xs font-medium">
                      {pendingCount} ta taklif
                    </span>
                  </td>
                  <td className="px-4 py-3 text-muted-foreground">
                    {formatAge(session.started_at)}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <Link
                      href={`/review/${session.id}`}
                      className="text-xs font-medium text-primary hover:underline"
                    >
                      Ko&apos;rib chiqish →
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
