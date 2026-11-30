"use client";

/**
 * HistoryPanel — "Topshiriq tarixi" tabi.
 *
 * Har bir murojaatning asl, tahrirlanmagan mazmuni: ovoz yozuvi va uning
 * matni, yozilgan matn, biriktirilgan fayllar, kim va qachon yuborgani.
 *
 * Faqat o'qish uchun. Bu yerda ham, boshqa hech qayerda tahrirlash yoki
 * o'chirish tugmasi yo'q — backendda ham bunday endpoint yozilmagan.
 */

import { useCallback, useEffect, useState } from "react";

import { MSIcon } from "@/components/ui/ms-icon";
import {
  listDraftEvents,
  listSubmissions,
  type DraftEvent,
  type Submission,
} from "@/lib/assistantApi";

import { S } from "./strings";
import { ModalityBadge, OriginalBlock, formatWhen } from "./shared";

export function HistoryPanel() {
  const [items, setItems] = useState<Submission[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [events, setEvents] = useState<Record<string, DraftEvent[]>>({});

  const load = useCallback(async () => {
    try {
      const data = await listSubmissions();
      setItems(data.items);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Yuklab bo'lmadi");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const toggle = useCallback(
    async (sub: Submission) => {
      const next = openId === sub.id ? null : sub.id;
      setOpenId(next);
      if (next && sub.draft_id && !events[sub.id]) {
        try {
          const ev = await listDraftEvents(sub.draft_id);
          setEvents((prev) => ({ ...prev, [sub.id]: ev }));
        } catch {
          // Harakatlar tarixi ochilmasa ham asl mazmun ko'rinaveradi.
        }
      }
    },
    [openId, events],
  );

  if (loading) {
    return <p className="py-10 text-center text-sm text-muted-foreground">Yuklanmoqda...</p>;
  }

  if (error) {
    return (
      <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-4 text-sm text-destructive" role="alert">
        {error}
      </div>
    );
  }

  if (items.length === 0) {
    return (
      <div className="rounded-lg border p-8 text-center text-sm text-muted-foreground">
        {S.historyEmpty}
      </div>
    );
  }

  return (
    <div className="space-y-2">
      <p className="text-[11px] text-muted-foreground">{S.historyNote}</p>

      {items.map((sub) => (
        <div key={sub.id} className="rounded-lg border bg-card">
          <button
            type="button"
            onClick={() => void toggle(sub)}
            aria-expanded={openId === sub.id}
            className="flex w-full items-center gap-3 px-4 py-3 text-left"
          >
            <ModalityBadge modality={sub.modality} />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm">
                {sub.transcript || sub.text_input || (sub.files[0]?.filename ?? "—")}
              </p>
              <p className="mt-0.5 text-[11px] text-muted-foreground">
                {sub.creator_name ?? ""} · {formatWhen(sub.created_at)}
              </p>
            </div>
            <MSIcon
              name={openId === sub.id ? "expand_less" : "expand_more"}
              className="h-4 w-4 shrink-0 text-muted-foreground"
              aria-hidden="true"
            />
          </button>

          {openId === sub.id && (
            <div className="space-y-3 border-t px-4 py-3">
              <OriginalBlock submission={sub} />

              {events[sub.id] && events[sub.id].length > 0 && (
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                    {S.events}
                  </p>
                  <ol className="mt-1 space-y-1">
                    {events[sub.id].map((e) => (
                      <li key={e.id} className="flex gap-2 text-xs text-muted-foreground">
                        <span className="shrink-0 font-mono">{formatWhen(e.created_at)}</span>
                        <span className="truncate">
                          {e.actor_name ? `${e.actor_name} · ` : ""}
                          {e.note ?? e.to_state}
                        </span>
                      </li>
                    ))}
                  </ol>
                </div>
              )}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
