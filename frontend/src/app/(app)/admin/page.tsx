"use client";
import Link from "next/link";
import { Card } from "@/components/ui/card";
import { MSIcon } from "@/components/ui/ms-icon";

const SECTIONS = [
  {
    href: "/admin/users",
    title: "Foydalanuvchilar",
    description:
      "Foydalanuvchilarni yaratish, faolsizlantirish va o'chirish (sessiyalar darhol bekor qilinadi)",
    icon: "group",
  },
  {
    href: "/admin/departments",
    title: "Bo'limlar",
    description:
      "Bo'lim va ichki bo'limlar (sub-departments) ierarxiyasini boshqarish — CRUD",
    icon: "family_group",
  },
  {
    href: "/admin/task-sources",
    title: "Topshiriq manbalari",
    description:
      "Topshiriq yaratishda tanlanadigan manba nomlari — CRUD",
    icon: "source",
  },
  {
    href: "/admin/recurrences",
    title: "Takrorlanuvchi topshiriqlar",
    description:
      "Cron jadval bo'yicha avtomatik yaratiladigan topshiriqlar (TZ §4)",
    icon: "repeat",
  },
  {
    href: "/calendar",
    title: "Kalendar va bayramlar",
    description:
      "Dam olish kunlari va bayramlarni belgilash — deadline hisobidan chiqariladi",
    icon: "calendar_month",
  },
  {
    href: "/admin/calendar",
    title: "Bo'lim kalendari",
    description:
      "Har bir bo'lim uchun ish jadvali va bayram override — parent bo'limdan meros olinadi",
    icon: "calendar_today",
  },
  {
    href: "/admin/notifications",
    title: "Push bildirishnoma siyosati",
    description:
      "Har bir hodisa uchun prioritet, TTL, iOS darajasi va kanal sozlamalari (TZ §6)",
    icon: "notifications",
  },
  {
    href: "/admin/manual-fcm-users",
    title: "Manual FCM ruxsati",
    description:
      "Manual push paneliga kira oladigan foydalanuvchilarni belgilash",
    icon: "send",
  },
  {
    href: "/admin/notification-log",
    title: "Bildirishnomalar jurnali",
    description:
      "Tizim bo'yicha yuborilgan barcha bildirishnomalar + o'qilish holati",
    icon: "inbox",
  },
  {
    href: "/admin/notification-monitoring",
    title: "Push monitoringi",
    description:
      "FCM yuborish jurnali, xatoliklar, tinch soatlar va bekor qilingan tokenlar statistikasi",
    icon: "monitor_heart",
  },
  {
    href: "/admin/assignment-locks",
    title: "Topshiriq qulflari",
    description:
      "Eskalatsiya tufayli yangi topshiriq qabul qila olmaydigan xodimlar (TASK_FLOW §10) — qulfni qo'lda yechish",
    icon: "lock",
  },
  {
    href: "/admin/removal-requests",
    title: "Olib tashlash so'rovlari",
    description:
      "Ijrochilarning topshiriqdan olib tashlash so'rovlari — yaratuvchi tomonidan tasdiqlash/rad etish (TASK_FLOW §8)",
    icon: "person_remove",
  },
  {
    href: "/admin/audit",
    title: "Audit jurnali",
    description:
      "Tizim hodisalari jurnali: parol almashtirish, status o'zgarishi, deadline yangilanishi va boshqalar",
    icon: "receipt_long",
  },
  {
    href: "/admin/task-history-grants",
    title: "Topshiriq tarixiga ruxsat",
    description:
      "Topshiriq tarixini ko'rishga berilgan ruxsatlarni boshqarish — foydalanuvchi yoki rol bo'yicha bekor qilish",
    icon: "verified_user",
  },
  {
    href: "/admin/task-flow",
    title: "Topshiriq oqimi",
    description:
      "Topshiriq tayinlash qoidalari — kim kimga vazifa bera oladi (rol/daraja/bo'lim bo'yicha). Bo'lim boshlig'i faqat o'z bo'limiga, yaratuvchi ro'yxatdan chiqariladi",
    icon: "account_tree",
  },
  {
    href: "/admin/permissions",
    title: "Ruxsatlarni boshqarish",
    description:
      "Rol matritsasi va foydalanuvchi ruxsatlarini dinamik boshqarish — DB orqali admin tomonidan o'zgartiriladi",
    icon: "verified_user",
  },
  {
    href: "/admin/token-policy",
    title: "Token muddatlari (TTL)",
    description:
      "Sessiya tokenlari amal qilish muddati — access va refresh (web/mobil). O'zgarishlar yangi login/refresh'da kuchga kiradi",
    icon: "schedule",
  },
  {
    href: "/admin/recording-monitor",
    title: "Jonli yozish monitori",
    description:
      "Tashkilot bo'ylab barcha faol yozish sessiyalari — ishtirokchilar, davomiylik, vazifa soni va jonli transkripsiya",
    icon: "radio_button_checked",
  },
];

export default function AdminIndexPage() {
  return (
    <div className="p-4 sm:p-6 space-y-4">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold">Administratsiya</h1>
        <p className="text-xs text-muted-foreground">
          Tizim sozlamalari va boshqaruv
        </p>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        {SECTIONS.map((s) => {
          return (
            <Link key={s.href} href={s.href} className="block">
              <Card className="p-4 hover:bg-muted/40 transition-colors h-full">
                <div className="flex items-start gap-3">
                  <div className="p-2 rounded-md bg-primary/10 text-primary">
                    <MSIcon name={s.icon} className="h-5 w-5" />
                  </div>
                  <div>
                    <p className="font-semibold text-sm">{s.title}</p>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      {s.description}
                    </p>
                  </div>
                </div>
              </Card>
            </Link>
          );
        })}
      </div>
    </div>
  );
}
