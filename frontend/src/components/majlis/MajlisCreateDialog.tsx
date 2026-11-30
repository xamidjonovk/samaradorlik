"use client";

/**
 * Majlis yaratish / tahrirlash formasi.
 *
 * Beshta maydon: nomi, izohi, fayllar, sana-vaqt, ishtirokchilar.
 *
 * Xatolar HAR BIR MAYDON YONIDA chiqadi, tepadagi umumiy banner emas — banner
 * «nimadir noto'g'ri» deydi, xodim esa qaysi maydonni tuzatishni bilmaydi.
 *
 * Ishtirokchi tanlagichi — mavjud `AssigneePicker`. U allaqachon ochilishi
 * bilan ro'yxat chiqaradi, ko'p tanlaydi, chip qiladi va o'zbek lotin
 * variantlariga bardoshli qidiradi. Ikkinchi tanlagich yozilmadi; unga faqat
 * bo'lim nomlari uzatildi (ixtiyoriy prop), chunki `GET /v1/users` bo'lim
 * NOMINI qaytarmaydi — faqat `department_id`.
 *
 * Fayllar — mavjud yuklash yo'li: bir xil limitlar (10 ta fayl, 25 MB fayl,
 * 28 MB jami) va bir xil `put_object` saqlagichi.
 */

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { departmentsApi, usersApi } from "@hokimiyat/shared/api";
import type { Department, User } from "@hokimiyat/shared/types";

import {
  AssigneePicker,
  type DepartmentNameMap,
  type PickedUser,
} from "@/components/assistant/AssigneePicker";
import { MSIcon } from "@/components/ui/ms-icon";
import { createMajlis, updateMajlis, type Majlis } from "@/lib/majlisApi";
import {
  defaultStart,
  formatBytes,
  isPastInTashkent,
  toTashkentDay,
  toTashkentTime,
} from "@/lib/majlisTime";

import { DateTimeField } from "./DateTimeField";
import { M } from "./strings";

const MAX_FILES = 10;
const MAX_FILE_MB = 25;
const MAX_TOTAL_MB = 28;
const MAX_TITLE = 255;
const MAX_DESCRIPTION = 5000;
const MAX_LOCATION = 500;

type Errors = Partial<
  Record<"title" | "description" | "location" | "when" | "files" | "submit", string>
>;

export function MajlisCreateDialog({
  open,
  existing,
  onClose,
  onSaved,
}: {
  open: boolean;
  /** Berilsa — tahrirlash rejimi. */
  existing?: Majlis | null;
  onClose: () => void;
  onSaved: (majlis: Majlis) => void;
}) {
  const editing = !!existing;

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [location, setLocation] = useState("");
  // Boshlang'ich qiymat — hozirgi vaqtdan keyingi butun soat (17:30 → 18:00).
  const [day, setDay] = useState(() => defaultStart().day);
  const [time, setTime] = useState(() => defaultStart().time);
  const [participantIds, setParticipantIds] = useState<string[]>([]);
  const [files, setFiles] = useState<File[]>([]);
  const [errors, setErrors] = useState<Errors>({});
  const [saving, setSaving] = useState(false);
  const [progress, setProgress] = useState(0);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // ── Katalog: bo'lim nomlari + Telegram qamrovi ───────────────────────
  const { data: departments } = useQuery({
    queryKey: ["departments", "list"],
    queryFn: async () => ((await departmentsApi.list()).data as Department[]) ?? [],
    staleTime: 10 * 60_000,
    enabled: open,
  });

  const { data: users } = useQuery({
    queryKey: ["users", "directory-active"],
    queryFn: async () =>
      ((await usersApi.list({ is_active: true })).data as User[]) ?? [],
    staleTime: 10 * 60_000,
    enabled: open,
  });

  const departmentNames: DepartmentNameMap = useMemo(() => {
    const map: DepartmentNameMap = {};
    for (const d of departments ?? []) map[d.id] = d.name;
    return map;
  }, [departments]);

  const knownUsers: PickedUser[] = useMemo(
    () =>
      (users ?? []).map((u) => ({
        id: u.id,
        full_name: u.full_name,
        department_id:
          (u as unknown as { department_id?: string | null }).department_id ?? null,
        role: (u as unknown as { role?: string }).role,
      })),
    [users],
  );

  const linkedCount = useMemo(() => {
    if (!users) return null;
    const byId = new Map(users.map((u) => [u.id, u]));
    let linked = 0;
    for (const id of participantIds) {
      const u = byId.get(id) as unknown as { telegram_linked?: boolean } | undefined;
      if (u?.telegram_linked) linked += 1;
    }
    return linked;
  }, [users, participantIds]);

  // ── Ochilganda holatni tiklash ───────────────────────────────────────
  useEffect(() => {
    if (!open) return;
    if (existing) {
      setTitle(existing.title);
      setDescription(existing.description ?? "");
      setLocation(existing.location ?? "");
      setDay(toTashkentDay(existing.starts_at));
      setTime(toTashkentTime(existing.starts_at));
      setParticipantIds(existing.participants.map((p) => p.user_id));
    } else {
      setTitle("");
      setDescription("");
      setLocation("");
      // Forma har ochilganda qaytadan hisoblanadi: soat o'tib ketgan bo'lsa
      // eski default o'tmishda qolib ketardi.
      const start = defaultStart();
      setDay(start.day);
      setTime(start.time);
      setParticipantIds([]);
    }
    setFiles([]);
    setErrors({});
    setProgress(0);
  }, [open, existing]);

  if (!open) return null;

  // ── Fayl tanlash ─────────────────────────────────────────────────────
  const addFiles = (picked: FileList | null) => {
    if (!picked || picked.length === 0) return;
    const next = [...files];
    let error: string | undefined;

    for (const f of Array.from(picked)) {
      if (next.length >= MAX_FILES) {
        error = M.errTooManyFiles(MAX_FILES);
        break;
      }
      if (f.size > MAX_FILE_MB * 1024 * 1024) {
        error = M.errFileTooBig(f.name, MAX_FILE_MB);
        continue;
      }
      next.push(f);
    }

    const total = next.reduce((sum, f) => sum + f.size, 0);
    if (total > MAX_TOTAL_MB * 1024 * 1024) {
      setErrors((e) => ({ ...e, files: M.errTotalTooBig(MAX_TOTAL_MB) }));
      return;
    }

    setFiles(next);
    setErrors((e) => ({ ...e, files: error }));
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const removeFile = (idx: number) => {
    setFiles((prev) => prev.filter((_, i) => i !== idx));
    setErrors((e) => ({ ...e, files: undefined }));
  };

  // ── Tekshiruv ────────────────────────────────────────────────────────
  const validate = (): Errors => {
    const next: Errors = {};
    const trimmed = title.trim();
    if (!trimmed) next.title = M.errNameRequired;
    else if (trimmed.length > MAX_TITLE) next.title = M.errNameTooLong;
    if (description.length > MAX_DESCRIPTION)
      next.description = M.errDescriptionTooLong;
    if (location.length > MAX_LOCATION) next.location = M.errLocationTooLong;
    if (!day || !time) next.when = M.errWhenRequired;
    else if (isPastInTashkent(day, time)) next.when = M.errWhenPast;
    return next;
  };

  const submit = async () => {
    const found = validate();
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    setSaving(true);
    setProgress(0);
    try {
      let saved: Majlis;
      if (editing && existing) {
        saved = await updateMajlis(existing.id, {
          title: title.trim(),
          description: description.trim() || null,
          location: location.trim() || null,
          starts_at_local: `${day}T${time}`,
          participant_ids: participantIds,
        });
      } else {
        saved = await createMajlis(
          {
            title: title.trim(),
            description: description.trim() || null,
            location: location.trim() || null,
            startsAtLocal: `${day}T${time}`,
            participantIds,
            files,
          },
          setProgress,
        );
      }
      onSaved(saved);
      onClose();
    } catch (err) {
      setErrors({
        submit: err instanceof Error && err.message ? err.message : M.errSubmit,
      });
    } finally {
      setSaving(false);
    }
  };

  const totalBytes = files.reduce((sum, f) => sum + f.size, 0);

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/45 p-4 sm:p-8"
      role="dialog"
      aria-modal="true"
      aria-label={editing ? M.editTitle : M.createTitle}
    >
      <div className="w-full max-w-2xl rounded-[16px] border border-border/60 bg-card p-5 shadow-xl">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-[17px] font-bold text-[#343C6A] dark:text-foreground">
            {editing ? M.editTitle : M.createTitle}
          </h2>
          <button
            type="button"
            onClick={onClose}
            disabled={saving}
            aria-label={M.cancel}
            className="grid h-8 w-8 place-items-center rounded-md text-muted-foreground hover:bg-muted disabled:opacity-50"
          >
            <MSIcon name="close" className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        <div className="flex flex-col gap-4">
          {/* ── 1. Nomi ─────────────────────────────────────────────── */}
          <Field label={M.labelName} required error={errors.title} htmlFor="majlis-title">
            <input
              id="majlis-title"
              value={title}
              maxLength={MAX_TITLE + 50}
              disabled={saving}
              placeholder={M.placeholderName}
              onChange={(e) => {
                setTitle(e.target.value);
                if (errors.title) setErrors((x) => ({ ...x, title: undefined }));
              }}
              className={inputCls(!!errors.title)}
            />
          </Field>

          {/* ── 2. Izohi ────────────────────────────────────────────── */}
          <Field label={M.labelDescription} error={errors.description} htmlFor="majlis-desc">
            <textarea
              id="majlis-desc"
              value={description}
              rows={3}
              disabled={saving}
              placeholder={M.placeholderDescription}
              onChange={(e) => setDescription(e.target.value)}
              className={`${inputCls(!!errors.description)} min-h-[76px] resize-y py-2`}
            />
          </Field>

          {/* ── 3. Sana va vaqt ─────────────────────────────────────── */}
          <Field label={M.labelWhen} required error={errors.when} htmlFor="majlis-when">
            <DateTimeField
              day={day}
              time={time}
              disabled={saving}
              invalid={!!errors.when}
              onChange={(d, t) => {
                setDay(d);
                setTime(t);
                if (errors.when) setErrors((x) => ({ ...x, when: undefined }));
              }}
            />
          </Field>

          {/* ── 4. Majlis joyi ──────────────────────────────────────── */}
          <Field label={M.labelLocation} error={errors.location} htmlFor="majlis-loc">
            <input
              id="majlis-loc"
              value={location}
              maxLength={MAX_LOCATION + 50}
              disabled={saving}
              placeholder={M.placeholderLocation}
              onChange={(e) => {
                setLocation(e.target.value);
                if (errors.location) setErrors((x) => ({ ...x, location: undefined }));
              }}
              className={inputCls(!!errors.location)}
            />
            <p className="mt-1 text-[11px] text-muted-foreground">{M.locationHint}</p>
          </Field>

          {/* ── 5. Ishtirokchilar ───────────────────────────────────── */}
          <Field label={M.labelParticipants}>
            <AssigneePicker
              value={participantIds}
              known={knownUsers}
              disabled={saving}
              departmentNames={departmentNames}
              placeholder={M.placeholderParticipants}
              emptyHint={M.participantsEmptyHint}
              onChange={(ids) => setParticipantIds(ids)}
            />
            {participantIds.length > 0 && linkedCount !== null && (
              <p
                className={`mt-1.5 text-[11.5px] ${
                  linkedCount === 0
                    ? "text-destructive"
                    : linkedCount < participantIds.length
                      ? "text-amber-600 dark:text-amber-400"
                      : "text-muted-foreground"
                }`}
              >
                {linkedCount === 0
                  ? M.reachNone
                  : M.reachSummary(linkedCount, participantIds.length)}
              </p>
            )}
          </Field>

          {/* ── 6. Fayllar ──────────────────────────────────────────── */}
          {!editing && (
            <Field label={M.labelFiles} error={errors.files}>
              <input
                ref={fileInputRef}
                type="file"
                multiple
                hidden
                disabled={saving}
                onChange={(e) => addFiles(e.target.files)}
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={saving || files.length >= MAX_FILES}
                className="inline-flex items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-xs font-semibold hover:bg-muted disabled:opacity-50"
              >
                <MSIcon name="attach_file" className="h-4 w-4" aria-hidden="true" />
                {M.addFiles}
              </button>

              {files.length > 0 && (
                <ul className="mt-2 flex flex-col gap-1.5">
                  {files.map((f, i) => (
                    <li
                      key={`${f.name}-${i}`}
                      className="flex items-center gap-2 rounded-[9px] border border-border/50 px-3 py-1.5 text-[13px]"
                    >
                      <MSIcon
                        name="description"
                        className="h-4 w-4 shrink-0 text-muted-foreground"
                        aria-hidden="true"
                      />
                      <span className="min-w-0 flex-1 truncate">{f.name}</span>
                      <span className="shrink-0 text-[11px] text-muted-foreground">
                        {formatBytes(f.size)}
                      </span>
                      <button
                        type="button"
                        onClick={() => removeFile(i)}
                        disabled={saving}
                        aria-label={M.removeFileAria(f.name)}
                        className="shrink-0 rounded p-0.5 text-muted-foreground hover:bg-muted disabled:opacity-50"
                      >
                        <MSIcon name="close" className="h-4 w-4" aria-hidden="true" />
                      </button>
                    </li>
                  ))}
                </ul>
              )}

              {files.length > 0 && (
                <p className="mt-1 text-[11px] text-muted-foreground">
                  {files.length} / {MAX_FILES} · {formatBytes(totalBytes)} /{" "}
                  {MAX_TOTAL_MB} MB
                </p>
              )}

              {saving && progress > 0 && progress < 100 && (
                <div className="mt-2">
                  <div className="mb-1 flex justify-between text-[11px] text-muted-foreground">
                    <span>{M.uploadPercent}</span>
                    <span>{progress}%</span>
                  </div>
                  <div
                    role="progressbar"
                    aria-valuenow={progress}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-label={M.uploadPercent}
                    className="h-1.5 overflow-hidden rounded-full bg-muted"
                  >
                    <div
                      className="h-full rounded-full bg-primary transition-[width]"
                      style={{ width: `${progress}%` }}
                    />
                  </div>
                </div>
              )}
            </Field>
          )}

          {errors.submit && (
            <p className="rounded-[9px] bg-destructive/10 px-3 py-2 text-xs font-medium text-destructive">
              {errors.submit}
            </p>
          )}
        </div>

        <div className="mt-5 flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            disabled={saving}
            className="rounded-md border border-border px-3.5 py-1.5 text-sm font-semibold hover:bg-muted disabled:opacity-50"
          >
            {M.cancel}
          </button>
          <button
            type="button"
            onClick={submit}
            disabled={saving}
            className="rounded-md bg-[#343C6A] px-3.5 py-1.5 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-50 dark:bg-primary dark:text-primary-foreground"
          >
            {saving ? M.submitting : editing ? M.saveChanges : M.submit}
          </button>
        </div>
      </div>
    </div>
  );
}

function inputCls(invalid: boolean): string {
  return [
    "h-9 w-full rounded-md border bg-background px-2.5 text-sm outline-none focus-visible:ring-2",
    invalid
      ? "border-destructive focus-visible:ring-destructive/40"
      : "border-input focus-visible:ring-ring/40",
  ].join(" ");
}

function Field({
  label,
  required = false,
  error,
  htmlFor,
  children,
}: {
  label: string;
  required?: boolean;
  error?: string;
  htmlFor?: string;
  children: ReactNode;
}) {
  return (
    <div>
      <label
        htmlFor={htmlFor}
        className="mb-1.5 block text-[11px] font-semibold uppercase tracking-wide text-muted-foreground"
      >
        {label}
        {required && <span className="ml-0.5 text-destructive">*</span>}
      </label>
      {children}
      {error && (
        <p className="mt-1 text-[11.5px] font-medium text-destructive">{error}</p>
      )}
    </div>
  );
}
