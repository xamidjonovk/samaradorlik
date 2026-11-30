"use client";

/**
 * `Tarix` — yopilgan majlislar: tugaganlari va bekor qilinganlari.
 *
 * Ular kalendar kunidan olib tashlangan, chunki kun ro'yxati «bugun nima
 * qilish kerak» degan savolga javob beradi. Tugagan majlis unga javob emas,
 * lekin yo'qolib ketmasligi kerak — shu sababli bu sahifa.
 *
 * Ko'rinish doirasi kalendar bilan bir xil: ishtirokchi, yaratuvchi yoki
 * `majlis:view_all`.
 */

import { MajlisListView } from "@/components/majlis/MajlisListView";
import { M } from "@/components/majlis/strings";
import { listHistory } from "@/lib/majlisApi";

export default function MajlisHistoryPage() {
  return (
    <MajlisListView
      title={M.historyTitle}
      subtitle={M.historySubtitle}
      emptyText={M.historyEmpty}
      queryKey={["majlis", "history"]}
      fetchPage={(page, size) => listHistory(page, size)}
    />
  );
}
