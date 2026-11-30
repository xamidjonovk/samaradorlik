"use client";

/**
 * Bitta majlisning to'liq ko'rinishi.
 *
 * Fayllar oddiy havola: `/api/v1/majlis/{id}/files/{fileId}` — ruxsat
 * tekshiriladigan oqim endpointi. Presigned URL ham, ochiq bucket havolasi ham
 * yo'q, Topshiriq fayllaridagi qoidaning aynan o'zi.
 *
 * Yetkazish holati har bir ishtirokchi yonida ko'rinadi: kimga yetdi, kimga
 * yetmadi va NEGA. Jimgina o'tkazib yuborish — bu funksiyaning eng jiddiy
 * nosozlik turi bo'lardi.
 */

import { MSIcon } from "@/components/ui/ms-icon";
import type { Majlis, NoticeStatus } from "@/lib/majlisApi";
import { fileUrl } from "@/lib/majlisApi";
import { formatBytes, formatUzDateTime } from "@/lib/majlisTime";

import { M } from "./strings";

const NOTICE_LABEL: Record<NoticeStatus, string> = {
  sent: M.deliverySent,
  not_linked: M.deliveryNotLinked,
  quiet_hours: M.deliveryQuietHours,
  user_muted: M.deliveryMuted,
  policy_disabled: M.deliveryDisabled,
  not_configured: M.deliveryNotConfigured,
  failed: M.deliveryFailed,
};

/** Joy havolami yoki matnmi — havola bo'lsa bosiladigan qilib chizamiz. */
function isLink(value: string): boolean {
  return /^https?:\/\//i.test(value.trim());
}

function noticeTone(status: NoticeStatus | null): string {
  if (status === "sent") return "bg-emerald-500/12 text-emerald-700 dark:text-emerald-400";
  if (status === null) return "bg-muted text-muted-foreground";
  if (status === "failed") return "bg-destructive/12 text-destructive";
  return "bg-amber-500/15 text-amber-700 dark:text-amber-400";
}

export function MajlisDetail({
  majlis,
  onBack,
  onEdit,
  onCancelMeeting,
  busy = false,
}: {
  majlis: Majlis;
  onBack: () => void;
  onEdit?: () => void;
  onCancelMeeting?: () => void;
  busy?: boolean;
}) {
  const cancelled = majlis.status === "cancelled";

  return (
    <section className="rounded-[14px] border border-border/60 bg-card p-4">
      <div className="mb-3 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <button
            type="button"
            onClick={onBack}
            className="mb-2 inline-flex items-center gap-1 text-[11px] font-semibold text-muted-foreground hover:text-foreground"
          >
            <MSIcon name="arrow_back" className="h-4 w-4" aria-hidden="true" />
            {M.back}
          </button>
          <h2
            className={[
              "text-[17px] font-bold text-[#343C6A] dark:text-foreground",
              cancelled ? "line-through" : "",
            ].join(" ")}
          >
            {majlis.title}
          </h2>
          {cancelled && (
            <span className="mt-1 inline-block rounded-full bg-destructive/12 px-2 py-0.5 text-[11px] font-bold text-destructive">
              {M.cancelledTag}
            </span>
          )}
        </div>

        {majlis.can_manage && !cancelled && (
          <div className="flex shrink-0 gap-2">
            {onEdit && (
              <button
                type="button"
                onClick={onEdit}
                disabled={busy}
                className="rounded-md border border-border px-2.5 py-1 text-xs font-semibold hover:bg-muted disabled:opacity-50"
              >
                {M.edit}
              </button>
            )}
            {onCancelMeeting && (
              <button
                type="button"
                onClick={onCancelMeeting}
                disabled={busy}
                className="rounded-md border border-destructive/40 px-2.5 py-1 text-xs font-semibold text-destructive hover:bg-destructive/10 disabled:opacity-50"
              >
                {M.cancelMeeting}
              </button>
            )}
          </div>
        )}
      </div>

      <dl className="grid gap-x-6 gap-y-2.5 sm:grid-cols-2">
        <Row label={M.fieldWhen} value={formatUzDateTime(majlis.starts_at)} />
        <Row label={M.fieldCreator} value={majlis.creator_name ?? "—"} />
        <div className="sm:col-span-2">
          <dt className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
            {M.fieldLocation}
          </dt>
          <dd className="mt-0.5 text-[13.5px] font-medium">
            {majlis.location ? (
              isLink(majlis.location) ? (
                <a
                  href={majlis.location}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-[#1447E6] underline underline-offset-2 hover:opacity-80 dark:text-primary"
                >
                  <MSIcon name="videocam" className="h-4 w-4" aria-hidden="true" />
                  <span className="break-all">{majlis.location}</span>
                </a>
              ) : (
                <span className="inline-flex items-center gap-1.5">
                  <MSIcon
                    name="location_on"
                    className="h-4 w-4 text-muted-foreground"
                    aria-hidden="true"
                  />
                  {majlis.location}
                </span>
              )
            ) : (
              <span className="text-muted-foreground">{M.noLocation}</span>
            )}
          </dd>
        </div>
      </dl>

      <div className="mt-3">
        <dt className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
          {M.fieldDescription}
        </dt>
        <dd className="mt-1 whitespace-pre-wrap text-[13.5px]">
          {majlis.description || (
            <span className="text-muted-foreground">{M.noDescription}</span>
          )}
        </dd>
      </div>

      {/* Eslatma yuborilmaydigan holat — foydalanuvchi buni bilishi kerak. */}
      {majlis.skip_reminder && !cancelled && (
        <p className="mt-3 rounded-[10px] border border-amber-500/30 bg-amber-500/[0.07] px-3 py-2 text-[11.5px] text-amber-700 dark:text-amber-400">
          {M.reminderSkipped}
        </p>
      )}

      {/* ── Ishtirokchilar + yetkazish holati ───────────────────────── */}
      <div className="mt-4">
        <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
          {M.fieldParticipants} · {M.deliveryTitle}
        </h3>
        {majlis.participants.length === 0 ? (
          <p className="text-xs text-muted-foreground">{M.noParticipants}</p>
        ) : (
          <ul className="flex flex-col gap-1.5">
            {majlis.participants.map((p) => (
              <li
                key={p.user_id}
                className="flex items-center justify-between gap-3 rounded-[9px] border border-border/50 px-3 py-1.5"
              >
                <span className="min-w-0 flex-1 truncate text-[13px] font-medium">
                  {p.full_name}
                  {p.job_title && (
                    <span className="ml-1.5 text-[11px] font-normal text-muted-foreground">
                      {p.job_title}
                    </span>
                  )}
                </span>
                <span
                  className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${noticeTone(
                    p.notice_status,
                  )}`}
                >
                  {p.notice_status
                    ? NOTICE_LABEL[p.notice_status]
                    : M.deliveryPending}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* ── Fayllar ─────────────────────────────────────────────────── */}
      <div className="mt-4">
        <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
          {M.fieldFiles}
        </h3>
        {majlis.files.length === 0 ? (
          <p className="text-xs text-muted-foreground">{M.noFiles}</p>
        ) : (
          <ul className="flex flex-col gap-1.5">
            {majlis.files.map((f) => (
              <li key={f.id}>
                <a
                  href={fileUrl(majlis.id, f.id)}
                  download={f.filename}
                  aria-label={M.downloadAria(f.filename)}
                  className="flex items-center gap-2 rounded-[9px] border border-border/50 px-3 py-2 text-[13px] hover:bg-muted/60"
                >
                  <MSIcon
                    name="description"
                    className="h-4 w-4 shrink-0 text-muted-foreground"
                    aria-hidden="true"
                  />
                  <span className="min-w-0 flex-1 truncate">{f.filename}</span>
                  <span className="shrink-0 text-[11px] text-muted-foreground">
                    {formatBytes(f.size_bytes)}
                  </span>
                  <MSIcon
                    name="download"
                    className="h-4 w-4 shrink-0 text-muted-foreground"
                    aria-hidden="true"
                  />
                </a>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
        {label}
      </dt>
      <dd className="mt-0.5 text-[13.5px] font-medium">{value}</dd>
    </div>
  );
}
