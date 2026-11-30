/**
 * `Ko'rib chiqish` sahifasidagi tablarning ko'rinish bayroqlari.
 *
 * `Topshiriq tarixi` tabi so'rov bo'yicha interfeysdan olib tashlandi —
 * LEKIN kod ham, ma'lumot ham o'chirilmadi:
 *
 *   • `HistoryPanel.tsx` o'z joyida turibdi
 *   • `GET /api/v1/assistant/submissions` endpointi o'z joyida turibdi
 *   • `assistant_submissions` jadvali va MinIO dagi asl fayllar tegilmadi
 *   • asl murojaat har bir qoralama ichida `ASL MUROJAAT` blokida ko'rinadi
 *
 * Bu hukumat tizimining audit izi. Tabni qaytarish uchun quyidagi qiymatni
 * `true` qilish kifoya — bir qatorlik o'zgarish.
 */
export const SHOW_HISTORY_TAB = false;
