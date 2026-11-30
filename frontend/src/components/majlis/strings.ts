/**
 * Majlislar bo'limining BARCHA ko'rinadigan matni.
 *
 * Bitta joyda turadi, chunki tarqoq matn bir kun kelib ikki xil atama bilan
 * yozib qo'yiladi — «ishtirokchi» va «qatnashuvchi» bir ekranda uchrasa,
 * bu tarjima xatosi emas, mahsulot xatosi.
 *
 * `aria-label` lar ham shu yerda: ular ham foydalanuvchiga yetadigan matn.
 */

export const M = {
  // ── Bo'lim ────────────────────────────────────────────────────────────
  section: "Majlislar",
  sectionSubtitle: "Rejalashtirilgan majlislar va ularning ishtirokchilari",

  // ── Bo'lim ichidagi sahifalar ─────────────────────────────────────────
  tabCalendar: "Kalendar",
  tabMine: "Mening majlislarim",
  tabHistory: "Tarix",
  mineTitle: "Mening majlislarim",
  mineSubtitle: "O'zingiz belgilagan majlislar",
  mineEmpty: "Siz hali majlis belgilamagansiz",
  mineClosedEmpty: "Yopilgan majlisingiz yo'q",
  historyTitle: "Tarix",
  historySubtitle: "Tugagan va bekor qilingan majlislar",
  historyEmpty: "Tarix hozircha bo'sh",
  showUpcoming: "Kutilayotgan",
  showClosed: "Yopilgan",
  finishedTag: "Tugagan",
  totalCount: (n: number) => `Jami ${n} ta`,
  prevPage: "Oldingi",
  nextPage: "Keyingi",
  pageOf: (p: number, total: number) => `${p} / ${total}`,

  // ── Kalendar ──────────────────────────────────────────────────────────
  prevMonth: "Oldingi oy",
  nextMonth: "Keyingi oy",
  today: "Bugun",
  jumpToDate: "Sanaga o'tish",
  weekdays: ["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"],
  months: [
    "Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun",
    "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr",
  ],
  monthEmpty: "Bu oyda majlis belgilanmagan",
  dayEmpty: "Bu kunda majlis yo'q",
  dayCountAria: (day: string, open: number, closed: number) => {
    const parts: string[] = [];
    if (open > 0) parts.push(`${open} ta majlis bo'ladi`);
    if (closed > 0) parts.push(`${closed} ta majlis o'tgan`);
    return `${day} — ${parts.join(", ")}`;
  },
  legendUpcoming: "Bo'ladigan majlis",
  legendClosed: "O'tgan majlis",
  loading: "Yuklanmoqda...",
  loadError: "Ma'lumotni yuklab bo'lmadi",

  // ── Kun ro'yxati ──────────────────────────────────────────────────────
  daySelected: (day: string) => `${day} kuni majlislari`,
  dayGroupUpcoming: "Bo'ladigan majlislar",
  dayGroupClosed: "O'tgan majlislar",
  participantsShort: (n: number) => `${n} ta ishtirokchi`,
  filesShort: (n: number) => `${n} ta fayl`,
  cancelledTag: "Bekor qilingan",

  // ── Batafsil ──────────────────────────────────────────────────────────
  detailTitle: "Majlis tafsilotlari",
  fieldName: "Nomi",
  fieldDescription: "Izohi",
  fieldWhen: "Sana va vaqt",
  fieldLocation: "Majlis joyi",
  fieldCreator: "Tashkilotchi",
  fieldParticipants: "Ishtirokchilar",
  fieldFiles: "Fayllar",
  noDescription: "Izoh kiritilmagan",
  noFiles: "Fayl biriktirilmagan",
  noParticipants: "Ishtirokchi tanlanmagan",
  back: "Orqaga",
  download: "Yuklab olish",
  downloadAria: (name: string) => `${name} faylini yuklab olish`,

  // ── Yetkazish holati ──────────────────────────────────────────────────
  deliveryTitle: "Telegram xabarnomasi",
  deliverySent: "Yuborildi",
  deliveryNotLinked: "Telegram ulanmagan",
  deliveryQuietHours: "Tinch soatlar tufayli yuborilmadi",
  deliveryMuted: "Foydalanuvchi o'chirib qo'ygan",
  deliveryDisabled: "Bildirishnoma o'chirilgan",
  deliveryNotConfigured: "Telegram bot sozlanmagan",
  deliveryFailed: "Yuborilmadi",
  deliveryPending: "Kutilmoqda",
  reminderSkipped:
    "Majlisgacha 2 soatdan kam qolgani uchun alohida eslatma yuborilmaydi — ishtirokchilar yaratilish xabarini oldi.",
  reminderSentAt: "Eslatma yuborildi",

  // ── Yaratish formasi ──────────────────────────────────────────────────
  createTitle: "Yangi majlis",
  editTitle: "Majlisni tahrirlash",
  labelName: "Nomi",
  labelDescription: "Izohi",
  labelFiles: "Fayllar",
  labelWhen: "Sana va vaqt",
  labelLocation: "Majlis joyi",
  placeholderLocation: "Xona, manzil yoki onlayn havola (majburiy emas)",
  locationHint:
    "Masalan: «Katta majlislar zali», «2-qavat, 214-xona» yoki Zoom havolasi.",
  noLocation: "Joyi ko'rsatilmagan",
  openLink: "Havolani ochish",
  errLocationTooLong: "Majlis joyi 500 belgidan oshmasligi kerak",
  labelParticipants: "Ishtirokchilar",
  placeholderName: "Majlis nomini kiriting",
  placeholderDescription: "Majlis mavzusi, kun tartibi (majburiy emas)",
  placeholderParticipants: "Ism yoki bo'lim bo'yicha qidirish",
  hourAria: "Soat (00-23)",
  minuteAria: "Daqiqa (00-59)",
  timeHint:
    "Vaqt Toshkent bo'yicha, 24 soatlik. Soat va daqiqani yozing yoki ↑ ↓ tugmalari bilan o'zgartiring.",
  participantsEmptyHint: "Ishtirokchi tanlanmagan — ro'yxatdan tanlang",
  addFiles: "Fayl biriktirish",
  removeFile: "Faylni olib tashlash",
  removeFileAria: (name: string) => `${name} faylini olib tashlash`,
  uploadPercent: "Yuklanmoqda",
  submit: "Majlis belgilash",
  submitting: "Saqlanmoqda...",
  saveChanges: "O'zgarishlarni saqlash",
  cancel: "Bekor qilish",
  createNew: "Majlis belgilash",
  cancelMeeting: "Majlisni bekor qilish",
  cancelMeetingConfirm:
    "Majlis bekor qilinsinmi? Ishtirokchilarga eslatma yuborilmaydi.",
  edit: "Tahrirlash",

  // ── Xatolar (maydon yonida chiqadi) ───────────────────────────────────
  errNameRequired: "Majlis nomini kiriting",
  errNameTooLong: "Nomi 255 belgidan oshmasligi kerak",
  errDescriptionTooLong: "Izoh 5000 belgidan oshmasligi kerak",
  errWhenRequired: "Sana va vaqtni tanlang",
  errWhenPast: "O'tgan vaqtga majlis belgilab bo'lmaydi",
  errFileTooBig: (name: string, mb: number) =>
    `«${name}» hajmi ${mb} MB dan oshdi`,
  errTooManyFiles: (max: number) =>
    `Ko'pi bilan ${max} ta fayl biriktirish mumkin`,
  errTotalTooBig: (mb: number) =>
    `Fayllar umumiy hajmi ${mb} MB dan oshmasligi kerak`,
  errSubmit: "Saqlab bo'lmadi. Qaytadan urinib ko'ring",

  // ── Telegram qamrovi ──────────────────────────────────────────────────
  reachSummary: (linked: number, total: number) =>
    `${total} tadan ${linked} tasiga Telegram xabari yetadi`,
  reachNone: "Tanlangan ishtirokchilarning hech biriga Telegram ulanmagan",
  reachWarning: (n: number) => `${n} ta ishtirokchiga Telegram ulanmagan`,

  // ── Sidebar belgisi ───────────────────────────────────────────────────
  badgeAria: (n: number) =>
    `Majlislar — bugun ${n} ta majlis qoldi`,
} as const;
