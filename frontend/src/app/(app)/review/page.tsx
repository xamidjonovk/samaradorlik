/**
 * /review — reviewer landing page.
 * Lists ENDED/DONE sessions that have any pending_review candidates.
 * Also shows a "Failed" tab for ERROR sessions with a retry button.
 *
 * Projects: projects-v3fx, projects-mtar
 */
"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { listReviewSessions, listCandidates, retryFinalize } from "@/lib/reviewApi";
import type { ReviewSession } from "@/lib/reviewApi";
import { DraftPanel } from "@/components/assistant/DraftPanel";
import { HistoryPanel } from "@/components/assistant/HistoryPanel";
import { RoutedPanel } from "@/components/assistant/RoutedPanel";
import { PendingBadge, usePendingCount } from "@/components/assistant/PendingBadge";
import { SHOW_HISTORY_TAB } from "@/components/assistant/reviewTabs";
import { S } from "@/components/assistant/strings";
import { useHasPermission } from "@/hooks/use-permissions";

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

// Ikkita yangi tab qo'shildi (Topshiriq tahlili / Topshiriq tarixi).
// "Navbat" va "Xatolik" tablari — yig'ilishlardan keladigan AI takliflari —
// tegilmagan holda qoladi: bir xil ma'lumot, bir xil xatti-harakat.
type Tab = "queue" | "failed" | "drafts" | "routed" | "history";

export default function ReviewLandingPage() {
  const [rows, setRows] = useState<SessionRow[]>([]);
  const [failedSessions, setFailedSessions] = useState<ReviewSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<Tab>("queue");
  // Xodim tabni o'zi tanlaganmi — avtomatik almashtirish faqat shundan
  // oldin ishlaydi.
  const tabChosenByUser = useRef(false);
  const [retrying, setRetrying] = useState<string | null>(null);
  const [retryError, setRetryError] = useState<string | null>(null);
  // Assistent tablari — topshiriq YARATA oladigan har bir xodimga.
  //
  // Ilgari bu `candidate:read` edi, u esa faqat reviewer/rahbar/super_admin
  // da bor. Bo'lim boshlig'i topshiriq yarata oladi, ya'ni bu ekranning ishi
  // — hokim murojaatini topshiriqqa aylantirish — aynan uning vazifasi, lekin
  // tablar unga ko'rinmasdi. `candidate:read` ham qabul qilinadi: eski
  // xodimlar huquqini yo'qotmasin.
  const canCreateTask = useHasPermission("task:create");
  const canReadCandidates = useHasPermission("candidate:read");
  const canReview = canCreateTask || canReadCandidates;
  // Sidebar belgisi bilan AYNAN bir manba (bitta react-query kaliti).
  const pendingCount = usePendingCount();

  // Yig'ilishlar navbatiga kirmaydigan xodim uchun standart tab "Navbat"
  // bo'lsa, u bo'sh ekranni ko'rib, yangi tablarni sezmasligi mumkin. Ruxsat
  // ma'lum bo'lgach bir marta "Topshiriq tahlili" ga o'tkazamiz — lekin xodim
  // allaqachon boshqa tabni bosgan bo'lsa tegmaymiz.
  useEffect(() => {
    if (tabChosenByUser.current) return;
    if (!canReadCandidates && canCreateTask && activeTab === "queue") {
      setActiveTab("drafts");
    }
  }, [canReadCandidates, canCreateTask, activeTab]);

  async function load() {
    try {
      const sessionsResp = await listReviewSessions();

      const ended = sessionsResp.data.filter(
        (s) => s.status === "ended" || s.status === "done"
      );
      const failed = sessionsResp.data.filter((s) => s.status === "error");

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
      setFailedSessions(failed);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleRetry(sessionId: string) {
    setRetrying(sessionId);
    setRetryError(null);
    try {
      await retryFinalize(sessionId);
      // Remove from failed list optimistically; session is now PROCESSING
      setFailedSessions((prev) => prev.filter((s) => s.id !== sessionId));
    } catch (err) {
      setRetryError((err as Error).message);
    } finally {
      setRetrying(null);
    }
  }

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

      {/* Tab bar */}
      <div className="flex gap-1 border-b">
        <button
          onClick={() => {
            tabChosenByUser.current = true;
            setActiveTab("queue");
          }}
          className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
            activeTab === "queue"
              ? "border-primary text-primary"
              : "border-transparent text-muted-foreground hover:text-foreground"
          }`}
        >
          Navbat
          {rows.length > 0 && (
            <span className="ml-2 rounded-full bg-primary/10 text-primary text-xs px-2 py-0.5">
              {rows.length}
            </span>
          )}
        </button>
        <button
          onClick={() => {
            tabChosenByUser.current = true;
            setActiveTab("failed");
          }}
          className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
            activeTab === "failed"
              ? "border-destructive text-destructive"
              : "border-transparent text-muted-foreground hover:text-foreground"
          }`}
        >
          Xatolik
          {failedSessions.length > 0 && (
            <span className="ml-2 rounded-full bg-destructive/10 text-destructive text-xs px-2 py-0.5">
              {failedSessions.length}
            </span>
          )}
        </button>

        {/* Hokimning to'g'ridan-to'g'ri murojaatlari — yig'ilish navbatidan
            alohida manba, shu sababli alohida tab. Ko'rish huquqi yo'q
            foydalanuvchiga (masalan hokimning o'ziga) umuman ko'rsatilmaydi. */}
        {canReview && (
        <>
        <button
          onClick={() => {
            tabChosenByUser.current = true;
            setActiveTab("drafts");
          }}
          className={`inline-flex items-center px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
            activeTab === "drafts"
              ? "border-primary text-primary"
              : "border-transparent text-muted-foreground hover:text-foreground"
          }`}
        >
          {S.tabDrafts}
          {/* Sidebardagi belgining AYNAN o'zi — bitta komponent, bitta
              so'rov. Ular hech qachon har xil son ko'rsata olmaydi. */}
          <PendingBadge count={pendingCount} />
        </button>
        <button
          onClick={() => {
            tabChosenByUser.current = true;
            setActiveTab("routed");
          }}
          className={`inline-flex items-center px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
            activeTab === "routed"
              ? "border-primary text-primary"
              : "border-transparent text-muted-foreground hover:text-foreground"
          }`}
        >
          {S.tabRouted}
        </button>
        {/* Topshiriq tarixi — bayroq bilan o'chirilgan, o'chirib
            tashlanmagan. `reviewTabs.ts` ga qarang. */}
        {SHOW_HISTORY_TAB && (
          <button
            onClick={() => {
            tabChosenByUser.current = true;
            setActiveTab("history");
          }}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
              activeTab === "history"
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            {S.tabHistory}
          </button>
        )}
        </>
        )}
      </div>

      {canReview && activeTab === "drafts" && <DraftPanel />}
      {canReview && activeTab === "routed" && <RoutedPanel />}
      {canReview && SHOW_HISTORY_TAB && activeTab === "history" && <HistoryPanel />}

      {/* Queue tab */}
      {activeTab === "queue" && (
        <>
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
        </>
      )}

      {/* Failed tab */}
      {activeTab === "failed" && (
        <>
          {retryError && (
            <div className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-2 text-sm text-destructive">
              Qayta urinish muvaffaqiyatsiz: {retryError}
            </div>
          )}
          {failedSessions.length === 0 ? (
            <div className="rounded-lg border p-8 text-center text-muted-foreground text-sm">
              Xatolikli yig&apos;ilish yo&apos;q
            </div>
          ) : (
            <div className="rounded-lg border overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-muted/50">
                  <tr>
                    <th className="text-left px-4 py-3 font-medium">Yig&apos;ilish</th>
                    <th className="text-left px-4 py-3 font-medium">Yoshi</th>
                    <th className="px-4 py-3" />
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {failedSessions.map((session) => (
                    <tr key={session.id} className="hover:bg-muted/30 transition-colors">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <span className="font-medium">
                            {session.title ?? `Yig'ilish ${session.started_at.slice(0, 10)}`}
                          </span>
                          <span className="inline-flex items-center rounded-full bg-destructive/10 text-destructive px-2 py-0.5 text-xs font-medium">
                            Xato
                          </span>
                        </div>
                      </td>
                      <td className="px-4 py-3 text-muted-foreground">
                        {formatAge(session.started_at)}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          onClick={() => handleRetry(session.id)}
                          disabled={retrying === session.id}
                          className="text-xs font-medium text-primary hover:underline disabled:opacity-50 disabled:cursor-not-allowed"
                        >
                          {retrying === session.id ? "Qayta urinilmoqda..." : "Qayta urinish"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}
