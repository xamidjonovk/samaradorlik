/**
 * AI topshiriq assistenti — barcha ko'rinadigan matnlar.
 *
 * Loyihada i18n kutubxonasi yo'q (repo konvensiyasi: inline o'zbekcha), shu
 * sababli bitta lokal konstantalar moduli. Global i18n tizimi yaratilmaydi.
 *
 * Qoida: ichki holat nomi, model nomi yoki xom xato satri hech qachon
 * ko'rsatilmaydi — faqat foydalanuvchi tilidagi natija.
 */

export const S = {
  // ── Suriladigan panel ────────────────────────────────────────────────
  dockLabel: "Topshiriq assistenti",
  dockDrag: "Ushlab surib joyini o'zgartiring",
  // Suzuvchi tugma endi uchala kiritish usulini ochadi, faqat ovozni emas.
  // Shu sababli mikrofon emas, "qo'shish" glifi va shunga mos matn.
  addLabel: "Topshiriq qo'shish",
  micLabel: "Ovoz bilan topshiriq berish",
  textLabel: "Matn yozish",
  fileLabel: "Fayl biriktirish",
  expandLabel: "Assistent tugmalarini ochish",
  collapseLabel: "Assistent tugmalarini yig'ish",

  // ── Oyna karkasi ─────────────────────────────────────────────────────
  panelTitle: "Topshiriq assistenti",
  panelSubtitle: "Ovoz, matn va fayl — bitta yuborishda",
  closeAria: "Assistent oynasini yopish",

  // ── Kirish bo'limlari ────────────────────────────────────────────────
  voiceSection: "Ovoz",
  textSection: "Matn",
  fileSection: "Fayllar",
  recordStart: "Yozib olish",
  recordStop: "Yozishni to'xtatish",
  recordAgain: "Qayta yozish",
  recording: "Yozilmoqda",
  recorded: "Ovoz yozib olindi",
  textPlaceholder: "Topshiriqni yozing…",
  fileAdd: "Fayl biriktirish",
  fileRemove: "Faylni olib tashlash",
  fileHint: (maxMb: number, maxCount: number) =>
    `Har bir fayl ${maxMb} MB gacha, ko'pi bilan ${maxCount} ta`,

  // ── Amallar ──────────────────────────────────────────────────────────
  send: "Jo'natish",
  reset: "Qayta yozish",
  clear: "Tozalash",
  exit: "Chiqish",
  retry: "Qayta urinish",

  // ── Tasdiqlash so'rovlari ────────────────────────────────────────────
  confirmResetTitle: "Yozuvni o'chirib, qaytadan boshlaymizmi?",
  confirmResetBody: "Yozib olingan ovoz va kiritilgan matn o'chiriladi.",
  confirmExitTitle: "Yuborilmagan mazmun bor",
  confirmExitBody:
    "Oynani yopsangiz, kiritilgan matn saqlanadi, biriktirilgan fayllar esa qaytadan tanlanishi kerak bo'ladi.",
  confirmYes: "Ha, davom etish",
  confirmNo: "Bekor qilish",

  // ── Holatlar ─────────────────────────────────────────────────────────
  idleTitle: "Topshiriqni qanday berasiz?",
  idleBody:
    "Gapiring, yozing yoki hujjat biriktiring. Uchalasini birga yuborsangiz ham bo'ladi.",
  sending: "Yuborilmoqda…",
  processing: "Tahlil qilinmoqda…",
  processingBody:
    "Tizim yuborilgan mazmunni o'qib, topshiriq qoralamasini tayyorlamoqda.",
  successTitle: "Yuborildi",
  successBody:
    "Qoralama “Ko'rib chiqish → Topshiriq tahlili” bo'limiga tushdi. Mas'ul xodim uni tekshirib, ijrochilarga yo'naltiradi.",
  successCta: "Ko'rib chiqishga o'tish",
  emptyTitle: "Mazmun yo'q",
  emptyBody: "Yuborish uchun avval gapiring, matn yozing yoki fayl biriktiring.",
  errorTitle: "Yuborilmadi",
  errorKeep: "Kiritilgan mazmun saqlanib qoldi — qaytadan urinib ko'ring.",
  micDenied: "Mikrofonga ruxsat berilmadi yoki qurilma topilmadi.",
  micInsecure:
    "Mikrofon faqat xavfsiz ulanishda (HTTPS) ishlaydi. Sahifani https:// manzili orqali oching.",
  micNoSound:
    "Ovoz eshitilmayapti. Mikrofonga yaqinroq va balandroq gapiring, yoki qurilma sozlamalarini tekshiring.",
  offline: "Internet aloqasi yo'q. Mazmun saqlandi, aloqa tiklangach yuboring.",
  fileTooBig: (name: string) => `“${name}” hajmi juda katta`,
  fileTooMany: (max: number) => `Ko'pi bilan ${max} ta fayl biriktirish mumkin`,
  totalTooBig: (maxMb: number) =>
    `Umumiy hajm ${maxMb} MB dan oshmasligi kerak. Ba'zi fayllarni olib tashlang.`,

  // ── Ko'rib chiqish tablari ───────────────────────────────────────────
  tabDrafts: "Topshiriq tahlili",
  tabHistory: "Topshiriq tarixi",

  // ── Qoralama holati ──────────────────────────────────────────────────
  stateNew: "Yangi",
  stateAnalyzing: "Tahlil qilinmoqda",
  stateEditing: "Tahrirda",
  stateRouted: "Yo'naltirildi",
  stateFailed: "Xatolik",

  // ── Qoralama paneli ──────────────────────────────────────────────────
  draftsEmpty: "Ko'rib chiqiladigan qoralama yo'q",
  draftTitle: "Sarlavha",
  draftDescription: "Tavsif",
  draftAssignees: "Ijrochilar",
  draftDeadline: "Muddat",
  draftPriority: "Muhimlik",
  priorityHigh: "Yuqori",
  priorityMedium: "O'rta",
  priorityLow: "Past",
  aiInferred: "AI aniqladi",
  statedLiterally: "Hokim aytgan",
  originalTitle: "Asl murojaat",
  originalTranscript: "Ovoz matni",
  originalText: "Yozilgan matn",
  originalFiles: "Biriktirilgan fayllar",
  originalAudio: "Ovoz yozuvi",
  route: "Yo'naltirish",
  save: "Saqlash",
  sendToError: "Xatolikka yuborish",
  retryAnalysis: "Qayta tahlil qilish",
  saved: "Saqlandi",
  routed: "Ijrochilarga yo'naltirildi",
  conflict: "Boshqa xodim o'zgartirgan. Sahifani yangilang.",
  routedTask: "Yaratilgan topshiriq",
  failNotePrompt: "Muammo sababini yozing",

  // ── Tarix paneli ─────────────────────────────────────────────────────
  historyEmpty: "Hali murojaat yuborilmagan",
  historyNote: "Bu bo'lim faqat o'qish uchun — yozuvlar o'zgartirilmaydi.",
  historyFrom: "Yuboruvchi",
  historyWhen: "Vaqti",
  historyModality: "Turi",
  modalityVoice: "Ovoz",
  modalityText: "Matn",
  modalityFile: "Fayl",
  modalityMixed: "Aralash",
  openDraft: "Qoralamani ochish",
  events: "Harakatlar tarixi",

  // ── Kun bo'yicha ko'rinish ───────────────────────────────────────────
  dayToday: "Bugun",
  dayYesterday: "Kecha",
  dayPrev: "Oldingi kun",
  dayNext: "Keyingi kun",
  dayPick: "Kunni tanlash",
  dayPickClose: "Kalendarni yopish",
  dayGoToday: "Bugunga qaytish",
  dayEmpty: "Bu kunda ko'rib chiqiladigan murojaat yo'q",
  dayEmptyHint: "Boshqa kunni tanlang yoki bugunga qayting.",
  dayPendingSuffix: "ta kutmoqda",
  dayLoading: "Yuklanmoqda…",
  dayTruncated: (shown: number) =>
    `Bu kunda ${shown} tadan ko'p murojaat bor — eng yangilari ko'rsatildi.`,

  // ── Bir murojaat, bir nechta topshiriq ───────────────────────────────
  groupTasks: "Ajratilgan topshiriqlar",
  groupTaskCount: (n: number) => `${n} ta topshiriq`,
  taskRowTitle: (n: number) => `${n}-topshiriq`,
  taskDelete: "Topshiriqni o'chirish",
  taskDeleteConfirm:
    "Bu topshiriq ro'yxatdan o'chiriladi. Asl murojaat va qolgan topshiriqlar saqlanadi.",
  taskDeleted: "Topshiriq o'chirildi",
  taskRouted: "Ijrochiga yo'naltirildi",
  taskAlreadyRouted: "Yo'naltirilgan",
  routeAll: "Hammasini yo'naltirish",
  routeAllHint: "Har bir topshiriqqa kamida bitta ijrochi tanlang.",
  routeAllPartial: (ok: number, fail: number) =>
    `${ok} ta yo'naltirildi, ${fail} tasi yo'naltirilmadi.`,
  needAssignee: "Ijrochi tanlanmagan",

  // ── Topshiriq aniqlanmagan holat (§10) ───────────────────────────────
  noTasksTitle: "Topshiriq aniqlanmadi",
  noTasksBody:
    "Yuborilgan murojaatdan aniq topshiriq ajratib olinmadi. Asl murojaat quyida turibdi — qayta tahlil qildiring yoki topshiriqni o'zingiz yozing.",
  noTasksAddManual: "Topshiriqni qo'lda qo'shish",
  allDeletedTitle: "Barcha topshiriqlar o'chirildi",
  allDeletedBody:
    "Bu murojaatdan ajratilgan topshiriqlarni siz o'chirgansiz. Asl murojaat saqlanib qoldi — kerak bo'lsa topshiriqni qo'lda qo'shing yoki qayta tahlil qildiring.",
  manualTitle: "Yangi topshiriq",
  manualTitlePlaceholder: "Topshiriq sarlavhasi",
  manualCancel: "Bekor qilish",
  manualSave: "Qo'shish",

  // ── Sidebar belgisi ──────────────────────────────────────────────────
  badgeAria: (n: number) => `Ko'rib chiqish — ${n} ta kutayotgan topshiriq`,
  tabBadgeAria: (n: number) => `${n} ta topshiriq kutmoqda`,

  // ── Yo'naltirilgan tabi ──────────────────────────────────────────────
  tabRouted: "Yo'naltirilgan",
  routedEmpty: "Bu kunda yo'naltirilgan topshiriq yo'q",
  routedEmptyHint: "Yo'naltirilgan topshiriqlar shu yerda saqlanadi.",
  routedWhen: "Yo'naltirildi",
  routedByWhom: "Yo'naltirgan",
  routedExecutor: "Ijrochi",
  routedTaskLink: "Topshiriq",
  routedStillPending: (n: number) => `Bu murojaatda yana ${n} ta topshiriq navbatda`,
  routedReadOnly: "Bu bo'lim faqat ko'rish uchun.",

  // ── Ijrochi tanlash ──────────────────────────────────────────────────
  executorLabel: "Ijrochi",
  executorUnknown: "Ijrochi aniqlanmadi — tanlang",
  executorSaid: (mention: string) => `Rahbar aytgani: «${mention}»`,
  executorByAi: "AI aniqladi",
  executorByHuman: "Xodim tanladi",
  executorSearch: "Ism yoki bo'lim bo'yicha qidiring…",
  executorNoMatch: "Bunday xodim topilmadi",
  executorSearching: "Xodimlar ro'yxati yuklanmoqda…",
  executorLoadError: "Xodimlar ro'yxatini yuklab bo'lmadi. Qaytadan urinib ko'ring.",
  executorNoDept: "Bo'lim ko'rsatilmagan",
  executorMore: (n: number) => `Yana ${n} ta xodim — qidiruvni aniqlashtiring`,
  executorRemove: "Ijrochini olib tashlash",
  executorRequired: "Ijrochi tanlanmagan — topshiriqni yo'naltirib bo'lmaydi",

  // ── Qator amallari ───────────────────────────────────────────────────
  rowUnsaved: "Saqlanmagan",
  unsavedWarn: "Saqlanmagan tahrirlar bor. Sahifadan chiqsangiz ular yo'qoladi.",
  rowEdit: "Tahrirlash",
  rowEditDone: "Tahrirni yakunlash",
  rowDelete: "O'chirish",

  // ── Fayllar (oynada) ─────────────────────────────────────────────────
  fileUploading: "Yuklanmoqda…",
  fileUploadPercent: (p: number) => `Yuklanmoqda — ${p}%`,
  fileOpen: "Faylni ochish",
  fileDownload: "Yuklab olish",
  filePreview: "Ko'rib chiqish",
} as const;

export function formatElapsed(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const mm = String(Math.floor(s / 60)).padStart(2, "0");
  const ss = String(s % 60).padStart(2, "0");
  return `${mm}:${ss}`;
}
