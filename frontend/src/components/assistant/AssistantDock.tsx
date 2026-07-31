"use client";

/**
 * AssistantDock — qat'iy joylashgan ＋ tugmasi.
 *
 * BU AVVALGI "AssistiveTouch" QARORINI BEKOR QILADI. Tugma endi:
 *   • surilmaydi, chetga tortilmaydi, xiralashmaydi
 *   • joylashuvi saqlanmaydi — o'ng pastda, 24px chetdan, safe-area hisobga
 *     olingan holda turadi va o'sha yerda qoladi
 *   • BIR bosishda oynani ochadi — oradagi uch ikonkali klaster yo'q, chunki
 *     ovoz / matn / fayl allaqachon oynaning ICHIDAGI bo'limlar
 *
 * `useDraggableDock.ts` fayli diskda o'z holicha turibdi va O'CHIRILMADI —
 * boshqa shoxchalar uni merge qilsa konflikt chiqmasin. Bu yerdan u
 * CHAQIRILMAYDI, ya'ni hech qanday pointer listeneri, `rAF` sikli yoki
 * `resize` obunasi ishlamaydi: hook chaqirilmasa uning effektlari ham
 * o'rnatilmaydi. "O'lik kod listener bilan" holati yuzaga kelmaydi.
 *
 * Eski saqlangan joylashuv yuklanishda tozalanadi — aks holda tugmani
 * ilgari surib qo'ygan xodimda u eskirgan joyda qotib qolardi va faqat
 * o'shaning ekranida buzuq ko'rinardi.
 *
 * Yopiq holatda narxi nol: ochilmaguncha oyna chunki yuklanmaydi.
 */

import { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { MSIcon } from "@/components/ui/ms-icon";

import styles from "./assistant.module.css";
import { S } from "./strings";

const AssistantOverlay = lazy(() => import("./AssistantOverlay"));

export type AssistantMode = "voice" | "text" | "file";

/**
 * Barqaror bo'sh funksiya.
 *
 * Ilgari bu yerda inline strelka funksiya (`() => {}`) yozilgan edi — u har
 * renderda YANGI qiymat bo'ladi. Oyna uni bog'liqlik sifatida ishlatgani
 * uchun mikrofonni bo'shatuvchi effekt har renderda qayta ishga tushar va
 * endigina yaratilgan yozuvchini darhol `destroy()` qilardi: "Yozib olish"
 * bosilsa hech narsa bo'lmasdi. Oyna tomonida ham himoya qo'yildi, lekin
 * manbani ham to'g'rilash kerak — modul darajasidagi bitta funksiya hech
 * qachon o'zgarmaydi.
 */
const NOOP = () => {};

/** Suriladigan davrdan qolgan joylashuv kaliti — faqat tozalash uchun. */
const LEGACY_POS_KEY = "assistant.dock.pos";

/**
 * Bir sahifada faqat BITTA tugma chiziladi.
 *
 * Komponent ikki joyda ulangan: `(app)/layout.tsx` da (barcha sahifalar uchun)
 * va `VoiceTaskButton` ichida (eskisi, o'chirilmadi — boshqa shoxchalar uni
 * merge qilsa buzilmasin). Ikkalasi bir vaqtda ko'rinsa ikkita bir xil doira
 * ustma-ust tushardi, shuning uchun birinchi ulangani egalik qiladi, qolgani
 * hech narsa chizmaydi.
 */
let dockClaimed = false;

/**
 * `floating` — o'ng pastdagi qat'iy doira (barcha sahifalar uchun).
 * `inline`   — sahifa sarlavhasi yonidagi tugma. Dashboardda "Boshqaruv
 *              paneli" yozuvining yonida shu variant ishlatiladi, o'sha
 *              sahifada suzuvchisi esa chizilmaydi — ikkita ＋ bo'lmasin.
 *
 * Ikkala variant ham AYNAN bir xil oynani ochadi va bir xil kodni yuritadi:
 * farq faqat tugmaning qayerda va qanday chizilishida.
 */
export type DockVariant = "floating" | "inline";

export function AssistantDock({ variant = "floating" }: { variant?: DockVariant } = {}) {
  const inline = variant === "inline";
  const [mounted, setMounted] = useState(false);
  const [overlayMounted, setOverlayMounted] = useState(false);
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<AssistantMode>("voice");
  const ownsDock = useRef(false);

  useEffect(() => {
    // Bitta nusxa qoidasi faqat suzuvchi variantga tegishli: inline tugma
    // sahifa oqimida turadi va hech narsa bilan ustma-ust tushmaydi.
    //
    // Inline uchun bu yerda umuman ish yo'q — tugma darhol chiziladi
    // (pastdagi `if (!mounted)` ni ham chetlab o'tadi), chunki u portal
    // ishlatmaydi va `document.body` ni kutishi shart emas.
    if (inline) return;
    if (dockClaimed) return;
    dockClaimed = true;
    ownsDock.current = true;
    setMounted(true);
    try {
      window.localStorage.removeItem(LEGACY_POS_KEY);
    } catch {
      // Xotira yopiq — tugma baribir qat'iy joyda, muammo yo'q.
    }
    return () => {
      dockClaimed = false;
      ownsDock.current = false;
    };
  }, [inline]);

  const preload = useCallback(() => {
    void import("./AssistantOverlay");
  }, []);

  const openOverlay = useCallback(() => {
    // Oyna uchala bo'limni ham ko'rsatadi; `mode` faqat qaysi maydonga fokus
    // berilishini belgilaydi.
    setMode("voice");
    setOverlayMounted(true);
    setOpen(true);
  }, []);

  // Faqat suzuvchi variant `document.body` ga portal orqali chiziladi,
  // shuning uchun faqat u mijozda ulanishini kutadi. Inline tugma sahifa
  // oqimida, birinchi renderdayoq chiziladi — effekt kechiksa ham u yerda
  // turadi va bosilishi bilan ishlaydi.
  if (!inline && !mounted) return null;

  const trigger = (
    <button
      type="button"
      aria-label={S.addLabel}
      title={S.addLabel}
      onClick={openOverlay}
      onPointerEnter={preload}
      onFocus={preload}
      className={`${styles.dockBtn} ${inline ? styles.dockBtnInline : styles.dockBtnPrimary}`}
    >
      <MSIcon name="add" aria-hidden="true" className="h-5 w-5" />
    </button>
  );

  // Inline variant sahifa oqimida turadi — portal ham, qat'iy joylashuv ham
  // kerak emas, va oyna ochiqligida ham yashirinmaydi (u hech nimani
  // to'smaydi).
  if (inline) {
    return (
      <>
        {trigger}
        {overlayMounted &&
          createPortal(
            <Suspense fallback={null}>
              <AssistantOverlay
                open={open}
                mode={mode}
                onModeChange={setMode}
                onRecordingChange={NOOP}
                onClose={() => setOpen(false)}
                onClosed={() => setOverlayMounted(false)}
              />
            </Suspense>,
            document.body,
          )}
      </>
    );
  }

  // Oyna ochiq turganda suzuvchi tugma yashiriladi: u panel ustida
  // (z-120 > z-119) chizilib, pastdagi "Chiqish" tugmasini to'sib qo'yardi.
  // Oyna allaqachon ochiq bo'lsa, uni ochadigan tugmaning keragi ham yo'q.
  const body = open ? null : (
    <div className={styles.dock} role="group" aria-label={S.dockLabel}>
      {trigger}
    </div>
  );

  return (
    <>
      {body && createPortal(body, document.body)}
      {overlayMounted &&
        createPortal(
          <Suspense fallback={null}>
            <AssistantOverlay
              open={open}
              mode={mode}
              onModeChange={setMode}
              onRecordingChange={NOOP}
              onClose={() => setOpen(false)}
              onClosed={() => setOverlayMounted(false)}
            />
          </Suspense>,
          document.body,
        )}
    </>
  );
}
