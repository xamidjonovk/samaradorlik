"use client";
/** Xodim profilini faqat o'qish rejimida zamonaviy popupda ko'rsatadi. */
import { useQuery } from "@tanstack/react-query";
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { MSIcon } from "@/components/ui/ms-icon";
import { fetchUserProfile, type UserProfile } from "@/lib/orgTreeApi";

const ROLE_LABEL: Record<string, string> = {
  super_admin: "Administrator",
  rahbar: "Rahbar",
  bolim_boshlighi: "Bo'lim boshlig'i",
  reviewer: "Ko'rib chiquvchi",
  xodim: "Xodim",
  kuzatuvchi: "Kuzatuvchi",
};
const GENDER_LABEL: Record<string, string> = { male: "Erkak", female: "Ayol" };

function initials(name: string): string {
  const p = name.trim().split(/\s+/);
  return ((p[0]?.[0] ?? "") + (p[1]?.[0] ?? "")).toUpperCase() || "?";
}
function fmtDate(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return isNaN(d.getTime()) ? "—" : d.toLocaleDateString("uz-UZ");
}

export function ProfileDialog({
  userId,
  onClose,
}: {
  userId: string | null;
  onClose: () => void;
}) {
  const open = !!userId;
  const { data, isLoading, isError } = useQuery({
    queryKey: ["user-profile", userId ?? ""],
    queryFn: () => {
      if (!userId) throw new Error("no user id");
      return fetchUserProfile(userId);
    },
    enabled: !!userId,
    staleTime: 30_000,
  });

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="z-[60] overflow-hidden p-0 sm:max-w-md">
        <DialogTitle className="sr-only">Profil</DialogTitle>
        <DialogDescription className="sr-only">
          Xodim profili (faqat o&apos;qish rejimi)
        </DialogDescription>

        <div className="max-h-[88vh] overflow-auto">
          {isLoading && <div className="py-16 text-center text-slate-400">Yuklanmoqda…</div>}
          {isError && (
            <div className="py-16 text-center text-red-500">Profilni yuklab bo&apos;lmadi.</div>
          )}
          {data && <ProfileBody p={data} />}
        </div>
      </DialogContent>
    </Dialog>
  );
}

function ProfileBody({ p }: { p: UserProfile }) {
  return (
    <div>
      {/* Banner — "faqat o'qish" chap tomonda (yopish tugmasi o'ng yuqorida) */}
      <div className="relative h-20 bg-gradient-to-r from-emerald-500 via-teal-500 to-blue-600">
        <span className="absolute left-3 top-3 rounded-full bg-white/20 px-2 py-0.5 text-[10px] font-medium text-white backdrop-blur">
          faqat o&apos;qish
        </span>
      </div>
      {/* Avatar bannerdan ustun (z-10) — gradient ustiga chiqmaydi */}
      <div className="relative z-10 -mt-12 flex flex-col items-center px-5 text-center">
        {p.avatar_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={p.avatar_url}
            alt={p.full_name}
            className="h-20 w-20 rounded-full object-cover ring-4 ring-white shadow-md"
          />
        ) : (
          <span className="flex h-20 w-20 items-center justify-center rounded-full bg-slate-200 text-2xl font-semibold text-slate-600 ring-4 ring-white shadow-md">
            {initials(p.full_name)}
          </span>
        )}
        <h2 className="mt-2 text-lg font-semibold text-slate-800">{p.full_name}</h2>
        <div className="mt-1 flex items-center gap-2">
          <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
            {ROLE_LABEL[p.role] ?? p.role}
          </span>
          {!p.is_active && (
            <span className="rounded-full bg-red-50 px-2.5 py-0.5 text-xs text-red-600">
              Faol emas
            </span>
          )}
        </div>
      </div>

      <div className="space-y-5 p-5">
        {/* KPI kartalar */}
        <div className="grid grid-cols-2 gap-2.5">
          <Stat icon="military_tech" label="Ball" value={p.score} tone="emerald" />
          <Stat icon="stairs" label="Daraja" value={p.level} tone="blue" />
          <Stat icon="task_alt" label="Bajarilgan" value={p.total_tasks_done} tone="green" />
          <Stat icon="running_with_errors" label="Muddati o'tgan" value={p.total_tasks_overdue} tone="red" />
        </div>

        {/* Qo'shimcha ko'rsatkichlar */}
        <div className="flex gap-2.5">
          <MiniStat icon="block" label="Bloklar" value={`${p.total_blockers_created}`} />
          <MiniStat
            icon="timer"
            label="O'rtacha vaqt"
            value={p.avg_completion_hours ? `${p.avg_completion_hours.toFixed(1)} soat` : "—"}
          />
        </div>

        {/* Aloqa */}
        <div className="space-y-1.5">
          <SectionLabel>Aloqa</SectionLabel>
          <Contact icon="mail" value={p.email} />
          <Contact icon="call" value={p.phone ?? "—"} />
          <Contact icon="send" value={p.telegram ?? "—"} />
        </div>

        {/* Shaxsiy + tizim */}
        <div className="flex flex-wrap gap-2">
          <Chip icon="cake" text={p.age != null ? `${p.age} yosh` : "Yosh —"} />
          <Chip icon="person" text={p.gender ? GENDER_LABEL[p.gender] ?? p.gender : "Jins —"} />
          <Chip icon="event" text={`Qo'shilgan: ${fmtDate(p.created_at)}`} />
        </div>
      </div>
    </div>
  );
}

const TONES: Record<string, string> = {
  emerald: "bg-emerald-50 text-emerald-600",
  blue: "bg-blue-50 text-blue-600",
  green: "bg-green-50 text-green-600",
  red: "bg-red-50 text-red-600",
};

function Stat({
  icon, label, value, tone,
}: { icon: string; label: string; value: number; tone: string }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border bg-white p-3">
      <span className={`flex h-9 w-9 items-center justify-center rounded-lg ${TONES[tone]}`}>
        <MSIcon name={icon} className="text-lg" />
      </span>
      <div>
        <div className="text-lg font-semibold leading-none text-slate-800">{value}</div>
        <div className="mt-1 text-xs text-slate-500">{label}</div>
      </div>
    </div>
  );
}

function MiniStat({ icon, label, value }: { icon: string; label: string; value: string }) {
  return (
    <div className="flex flex-1 items-center gap-2 rounded-lg bg-slate-50 px-3 py-2">
      <MSIcon name={icon} className="text-base text-slate-400" />
      <div className="min-w-0">
        <div className="truncate text-sm font-medium text-slate-700">{value}</div>
        <div className="text-[11px] text-slate-400">{label}</div>
      </div>
    </div>
  );
}

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
      {children}
    </div>
  );
}

function Contact({ icon, value }: { icon: string; value: string }) {
  return (
    <div className="flex items-center gap-2.5 text-sm text-slate-700">
      <span className="flex h-7 w-7 items-center justify-center rounded-full bg-slate-100 text-slate-500">
        <MSIcon name={icon} className="text-base" />
      </span>
      <span className="truncate">{value}</span>
    </div>
  );
}

function Chip({ icon, text }: { icon: string; text: string }) {
  return (
    <span className="flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600">
      <MSIcon name={icon} className="text-sm" />
      {text}
    </span>
  );
}
