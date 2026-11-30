"use client";

/**
 * AssigneePicker — ijrochini tanlash.
 *
 * NIMA O'ZGARDI: ilgari quti ochilganda BO'SH turardi va xodim ism yozmaguncha
 * hech kim ko'rinmasdi. Bu ishlatib bo'lmaydigan holat edi — xodim ko'pincha
 * ismning aniq yozilishini bilmaydi yoki avval bo'limda kim borligini ko'rmoqchi
 * bo'ladi. Endi ochilishi bilan ro'yxat chiqadi, yozish esa uni TORAYTIRADI.
 *
 * Ma'lumot manbai: `taskFlowApi.assignableUsers()`. Shu sababli qidiruvda
 * ko'ringan xodimlar backend ruxsat beradigan ijrochilar bilan bir xil.
 *
 * Katalog SESSIYA davomida BIR MARTA yuklanadi va modul darajasida keshlanadi,
 * shuning uchun:
 *   • har bosishda serverga so'rov ketmaydi — filtrlash mijozda
 *   • bir sahifada o'nlab qator bo'lsa ham so'rov bitta
 *
 * Qidiruv o'zbek lotin variantlariga bardoshli: `o'/oʻ/o`, `g'/gʻ/g`, katta-kichik
 * harf, va `-ga/-ni/-dan` qo'shimchalari.
 *
 * Klaviatura: ↑ ↓ harakat, Enter tanlash, Esc yopish.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { taskFlowApi } from "@hokimiyat/shared/api";
import type { User } from "@hokimiyat/shared/types";

import { MSIcon } from "@/components/ui/ms-icon";
import { useAuthStore } from "@/store/authStore";

import { S } from "./strings";

export interface PickedUser {
  id: string;
  full_name: string;
  department_name?: string | null;
  /**
   * `GET /v1/users` (UserOut) returns `department_id` but NOT `department_name`,
   * so `department_name` above is undefined in practice and grouping falls back
   * to the role label. A caller that already holds the department catalogue can
   * pass `departmentNames` to this component and get real department grouping
   * without a backend schema change — see the prop of the same name.
   */
  department_id?: string | null;
  role?: string | null;
  job_title?: string | null;
}

/** id → bo'lim nomi. Berilmasa, avvalgidek rol bo'yicha guruhlanadi. */
export type DepartmentNameMap = Record<string, string>;

function deptNameOf(
  u: PickedUser,
  names?: DepartmentNameMap,
): string | null | undefined {
  if (u.department_name) return u.department_name;
  if (names && u.department_id) return names[u.department_id];
  return null;
}

/** Bir vaqtda ko'rsatiladigan eng ko'p natija — uzun ro'yxat foydasiz. */
const MAX_VISIBLE = 50;

const ROLE_LABEL: Record<string, string> = {
  super_admin: "Administrator",
  rahbar: "Rahbar",
  bolim_boshlighi: "Bo'lim boshlig'i",
  reviewer: "Ko'rib chiquvchi",
  xodim: "Xodim",
  kuzatuvchi: "Kuzatuvchi",
};

/**
 * Katalog keshi — modul darajasida, ya'ni barcha qatorlar uchun bitta.
 * `Promise` saqlanadi: bir vaqtda ochilgan bir necha tanlagich ham bitta
 * so'rovni kutadi, takrorlanmaydi.
 */
const directoryPromises = new Map<string, Promise<PickedUser[]>>();

function loadDirectory(userId: string): Promise<PickedUser[]> {
  let promise = directoryPromises.get(userId);
  if (!promise) {
    promise = taskFlowApi
      .assignableUsers()
      .then((r) =>
        ((r.data as User[]) ?? []).map((u) => ({
          id: u.id,
          full_name: u.full_name,
          department_name: (u as unknown as { department_name?: string })
            .department_name,
          department_id: (u as unknown as { department_id?: string | null })
            .department_id,
          role: (u as unknown as { role?: string }).role,
          job_title: (u as unknown as { job_title?: string | null }).job_title,
        })),
      )
      .catch((err) => {
        // Xato keshlanmasin — keyingi ochilishda qayta urinilsin.
        directoryPromises.delete(userId);
        throw err;
      });
    directoryPromises.set(userId, promise);
  }
  return promise;
}

// O'zbek tutuq belgisi klaviatura, Word va Telegramdan turlicha keladi.
// Ularning barchasi qidiruvda bitta belgi hisoblanadi.
const APOSTROPHES = /[ʻʼ‘’‛`´'′＇﹐]/g;

/** Solishtirishdan oldin normallashtirish — tutuq belgisi va registr yo'qoladi. */
function normalise(text: string | null | undefined): string {
  if (!text) return "";
  return text
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(APOSTROPHES, "")
    .replace(/[^\p{L}\p{N}\s]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

const SUFFIXES = ["larga", "lardan", "larning", "larni", "ning", "dan", "ga", "ni", "da", "qa", "ka"];

/** «Alisherga» → «alisher». */
function stem(word: string): string {
  for (const suffix of SUFFIXES) {
    if (word.length > suffix.length + 2 && word.endsWith(suffix)) {
      return word.slice(0, -suffix.length);
    }
  }
  return word;
}

/** Birgina klaviatura xatosida ham mos xodimni yashirmaslik uchun. */
function isNear(word: string, term: string): boolean {
  if (word === term || Math.abs(word.length - term.length) > 1) return false;
  let changes = 0;
  let i = 0;
  let j = 0;
  while (i < word.length && j < term.length) {
    if (word[i] === term[j]) {
      i += 1;
      j += 1;
    } else if (++changes > 1) {
      return false;
    } else if (word.length > term.length) {
      i += 1;
    } else if (term.length > word.length) {
      j += 1;
    } else {
      i += 1;
      j += 1;
    }
  }
  return changes + (word.length - i) + (term.length - j) <= 1;
}

function matches(
  u: PickedUser,
  terms: string[],
  deptNames?: DepartmentNameMap,
): boolean {
  if (terms.length === 0) return true;
  const hay = `${normalise(u.full_name)} ${normalise(
    deptNameOf(u, deptNames),
  )} ${normalise(u.job_title)} ${normalise(
    ROLE_LABEL[u.role ?? ""] ?? u.role ?? "",
  )}`;
  const words = hay.split(" ");
  return terms.every((t) => {
    const query = stem(t);
    return (
      hay.includes(t) ||
      hay.includes(query) ||
      (query.length >= 4 && words.some((word) => isNear(word, query)))
    );
  });
}

function groupLabel(u: PickedUser, deptNames?: DepartmentNameMap): string {
  return (
    deptNameOf(u, deptNames) || ROLE_LABEL[u.role ?? ""] || S.executorNoDept
  );
}

export function AssigneePicker({
  value,
  known,
  disabled = false,
  departmentNames,
  placeholder,
  emptyHint,
  onChange,
}: {
  /** Tanlangan xodim id lari. */
  value: string[];
  /** Nomi allaqachon ma'lum xodimlar (serverdan kelgan) — qidirmasdan chizish uchun. */
  known: PickedUser[];
  disabled?: boolean;
  /**
   * Ixtiyoriy: bo'lim id → nomi. Berilsa ro'yxat bo'lim bo'yicha guruhlanadi va
   * qidiruv bo'lim nomini ham qamrab oladi. Berilmasa — avvalgi xatti-harakat,
   * ya'ni rol bo'yicha guruhlash.
   */
  departmentNames?: DepartmentNameMap;
  /** Ixtiyoriy: qidiruv maydonining o'rin egallovchi matni. */
  placeholder?: string;
  /**
   * Ixtiyoriy: hech kim tanlanmaganda chiqadigan ogohlantirish matni.
   * Berilmasa — avvalgi «Ijrochi aniqlanmadi — tanlang». Tanlagich ijrochidan
   * boshqa rol uchun ishlatilganda (masalan majlis ishtirokchilari) o'sha
   * matn noto'g'ri bo'lardi.
   */
  emptyHint?: string;
  onChange: (ids: string[], picked: PickedUser[]) => void;
}) {
  const directoryOwnerId = useAuthStore((state) => state.user?.id ?? "anonymous");
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [directory, setDirectory] = useState<PickedUser[] | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [cursor, setCursor] = useState(0);
  const boxRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  const [cache, setCache] = useState<Record<string, PickedUser>>(() =>
    Object.fromEntries(known.map((k) => [k.id, k])),
  );
  useEffect(() => {
    setCache((prev) => {
      const next = { ...prev };
      for (const k of known) next[k.id] = k;
      return next;
    });
  }, [known]);

  const chosen = useMemo(
    () => value.map((id) => cache[id] ?? { id, full_name: id.slice(0, 8) }),
    [value, cache],
  );

  // ── Ochilganda katalogni yuklash (bir marta, keshdan) ──────────────────
  useEffect(() => {
    if (!open || directory) return;
    let cancelled = false;
    setLoadError(false);
    void loadDirectory(directoryOwnerId)
      .then((list) => {
        if (!cancelled) setDirectory(list);
      })
      .catch(() => {
        if (!cancelled) setLoadError(true);
      });
    return () => {
      cancelled = true;
    };
  }, [open, directory, directoryOwnerId]);

  // Shu SPA ichida boshqa account login qilsa eski account katalogi ekranda
  // qolmasin. Promise keshi ham user id bo'yicha ajratilgan.
  useEffect(() => {
    setDirectory(null);
    setLoadError(false);
  }, [directoryOwnerId]);

  // ── Filtrlash — mijozda, serverga qayta so'rov yo'q ────────────────────
  const visible = useMemo(() => {
    if (!directory) return [];
    const terms = normalise(query).split(" ").filter(Boolean);
    return directory
      .filter((u) => matches(u, terms, departmentNames))
      .slice(0, MAX_VISIBLE);
  }, [directory, query, departmentNames]);

  const truncated = useMemo(() => {
    if (!directory) return 0;
    const terms = normalise(query).split(" ").filter(Boolean);
    const total = directory.filter((u) =>
      matches(u, terms, departmentNames),
    ).length;
    return Math.max(0, total - MAX_VISIBLE);
  }, [directory, query, departmentNames]);

  useEffect(() => setCursor(0), [query]);

  useEffect(() => {
    if (!open) return;
    const onDocDown = (e: MouseEvent) => {
      const node = boxRef.current;
      if (node && e.target instanceof Node && node.contains(e.target)) return;
      setOpen(false);
    };
    document.addEventListener("mousedown", onDocDown);
    return () => document.removeEventListener("mousedown", onDocDown);
  }, [open]);

  // Kursor ko'rinish maydonidan chiqib ketmasin.
  useEffect(() => {
    if (!open) return;
    listRef.current
      ?.querySelector<HTMLElement>(`[data-idx="${cursor}"]`)
      ?.scrollIntoView({ block: "nearest" });
  }, [cursor, open]);

  const pick = useCallback(
    (u: PickedUser) => {
      setCache((c) => ({ ...c, [u.id]: u }));
      if (value.includes(u.id)) return;
      const ids = [...value, u.id];
      onChange(
        ids,
        ids.map((id) => (id === u.id ? u : cache[id] ?? { id, full_name: id })),
      );
      setQuery("");
      inputRef.current?.focus();
    },
    [value, onChange, cache],
  );

  const drop = useCallback(
    (id: string) => {
      const ids = value.filter((x) => x !== id);
      onChange(ids, ids.map((i) => cache[i] ?? { id: i, full_name: i }));
    },
    [value, onChange, cache],
  );

  return (
    <div ref={boxRef} className="relative">
      {/* Tanlanganlar */}
      {chosen.length > 0 && (
        <ul className="mb-1.5 flex flex-wrap gap-1.5">
          {chosen.map((u) => (
            <li
              key={u.id}
              className="inline-flex items-center gap-1 rounded-full bg-primary/10 py-0.5 pl-2.5 pr-1 text-xs font-medium text-primary"
            >
              <span className="max-w-[14rem] truncate">{u.full_name}</span>
              {!disabled && (
                <button
                  type="button"
                  onClick={() => drop(u.id)}
                  aria-label={`${S.executorRemove}: ${u.full_name}`}
                  className="rounded-full p-0.5 hover:bg-primary/20"
                >
                  <MSIcon name="close" className="h-3 w-3" aria-hidden="true" />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      {chosen.length === 0 && !disabled && (
        <p className="mb-1.5 inline-flex items-center gap-1.5 rounded-md bg-amber-50 px-2 py-1 text-[11px] font-medium text-amber-800">
          <MSIcon name="person_alert" className="h-3.5 w-3.5" aria-hidden="true" />
          {emptyHint ?? S.executorUnknown}
        </p>
      )}

      {!disabled && (
        <>
          <div className="relative">
            <MSIcon
              name="search"
              className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden="true"
            />
            <input
              ref={inputRef}
              value={query}
              role="combobox"
              aria-expanded={open}
              aria-controls="ijrochi-royxati"
              aria-autocomplete="list"
              onFocus={() => setOpen(true)}
              onClick={() => setOpen(true)}
              onChange={(e) => {
                setQuery(e.target.value);
                setOpen(true);
              }}
              onKeyDown={(e) => {
                if (e.key === "Escape") {
                  setOpen(false);
                  return;
                }
                if (e.key === "ArrowDown" && !open) {
                  setOpen(true);
                  return;
                }
                if (!visible.length) return;
                if (e.key === "ArrowDown") {
                  e.preventDefault();
                  setCursor((c) => (c + 1) % visible.length);
                } else if (e.key === "ArrowUp") {
                  e.preventDefault();
                  setCursor((c) => (c - 1 + visible.length) % visible.length);
                } else if (e.key === "Enter") {
                  e.preventDefault();
                  pick(visible[cursor]);
                }
              }}
              placeholder={placeholder ?? S.executorSearch}
              aria-label={S.executorLabel}
              className="w-full rounded-md border py-2 pl-8 pr-3 text-sm focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
            />
          </div>

          {open && (
            <div
              id="ijrochi-royxati"
              ref={listRef}
              role="listbox"
              aria-label={S.executorLabel}
              className="absolute z-20 mt-1 max-h-64 w-full overflow-y-auto rounded-md border bg-popover shadow-lg"
            >
              {/* Yuklanmoqda — bo'sh quti "xodim yo'q" degandek ko'rinmasin. */}
              {!directory && !loadError && <DirectorySkeleton />}

              {loadError && (
                <p className="px-3 py-2 text-xs text-destructive">{S.executorLoadError}</p>
              )}

              {directory && visible.length === 0 && (
                <p className="px-3 py-3 text-center text-xs text-muted-foreground">
                  {S.executorNoMatch}
                </p>
              )}

              {directory &&
                visible.map((u, i) => {
                  const prev = i > 0 ? visible[i - 1] : null;
                  const label = groupLabel(u, departmentNames);
                  const newGroup =
                    !prev || groupLabel(prev, departmentNames) !== label;
                  const picked = value.includes(u.id);
                  return (
                    <div key={u.id}>
                      {newGroup && (
                        <p className="sticky top-0 bg-popover/95 px-3 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground backdrop-blur">
                          {label}
                        </p>
                      )}
                      <button
                        type="button"
                        data-idx={i}
                        role="option"
                        aria-selected={picked}
                        onMouseEnter={() => setCursor(i)}
                        onClick={() => pick(u)}
                        className={`flex w-full items-center gap-2 px-3 py-2 text-left text-sm ${
                          i === cursor ? "bg-muted" : ""
                        } ${picked ? "opacity-50" : ""}`}
                      >
                        <MSIcon
                          name={picked ? "check" : "person"}
                          className="h-4 w-4 shrink-0 text-muted-foreground"
                          aria-hidden="true"
                        />
                        <span className="min-w-0 flex-1 truncate">{u.full_name}</span>
                        {(u.job_title || u.role) && (
                          <span className="shrink-0 text-[11px] text-muted-foreground">
                            {u.job_title || ROLE_LABEL[u.role ?? ""] || u.role}
                          </span>
                        )}
                      </button>
                    </div>
                  );
                })}

              {truncated > 0 && (
                <p className="border-t px-3 py-2 text-[11px] text-muted-foreground">
                  {S.executorMore(truncated)}
                </p>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}

function DirectorySkeleton() {
  return (
    <div className="space-y-1.5 p-2" aria-label={S.executorSearching} role="status">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="flex items-center gap-2 px-1 py-1">
          <span className="h-4 w-4 shrink-0 animate-pulse rounded-full bg-muted" />
          <span
            className="h-3 animate-pulse rounded bg-muted"
            style={{ width: `${60 - i * 8}%` }}
          />
        </div>
      ))}
    </div>
  );
}
