"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { MSIcon } from "@/components/ui/ms-icon";

type SlideCard = {
  title: string;
  body: string;
};

type Slide = {
  id: string;
  title: string;
  kicker: string;
  statement: string;
  points?: string[];
  metrics?: string[];
  cards?: SlideCard[];
  cta?: string;
  theme: string;
  visual: "command" | "case" | "voice" | "review" | "council" | "future" | "trust" | "value" | "pilot";
};

const DECK: Slide[] = [
  {
    id: "cover",
    title: "Hokimlik Boshqaruvi uchun AI Platformasi",
    kicker: "Samardorlikni oshiradigan strategik yechim",
    statement:
      "Bugun qaror tezligini oshiradigan, muammolarni oldindan aniqlaydigan va rahbar uchun aniq natija beradigan AI boshqaruv tizimini taqdim etamiz.",
    points: [
      "Topshiriq, muammo, hisobot va xabar oqimlarining birlashgan boshqaruvi",
      "5 Whys orqali dalillangan tahlil",
      "AI Kengashdan keladigan tavsiya + xavf variantlari",
    ],
    cta: "Maqsad: reaktiv boshqaruvdan proaktiv boshqaruvga o‘tish",
    visual: "command",
    theme:
      "bg-[radial-gradient(1250px_500px_at_10%_-20%,#d9f4ff_0%,transparent_45%),radial-gradient(900px_420px_at_90%_10%,#ece9ff_0%,transparent_50%),linear-gradient(120deg,#f8fbff_0%,#edf8ff_35%,#f4f0ff_100%)]",
  },
  {
    id: "case",
    title: "Bir muammo. Ikki soatda dalillangan qaror.",
    kicker: "Real ssenariy: attestatsiyadan o‘ta olmagan maslahatchilar",
    statement:
      "Xodim holatni biriktirma bilan qayd etadi. AI taxmin qilmaydi: avval 5 Whys savollari, keyin o‘quv bo‘limi va HRdan aniq ma’lumot yig‘adi. Rahbarga faqat ildiz sabab va tayyor variantlar chiqadi.",
    points: [
      "09:08 — muammo, izoh va asos fayli tizimga kiritildi",
      "09:27 — AI 3 ta aniqlashtiruvchi savol va 2 mas’ulga so‘rov yubordi",
      "11:06 — rahbar uchun ildiz sabab, dalillar va 2 yechim varianti tayyor",
    ],
    metrics: [
      "Muammo → dalil",
      "Dalil → ildiz sabab",
      "Ildiz sabab → qaror",
    ],
    visual: "case",
    theme:
      "bg-[linear-gradient(130deg,#fff7ed_0%,#ffe4e6_34%,#fef3c7_100%)]",
  },
  {
    id: "voice",
    title: "Rahbarning ovozi — boshqaruv buyruqlariga aylanadi",
    kicker: "AI assistent: savol, qidiruv va topshiriq bitta muloqotda",
    statement:
      "Rahbar ovozda yoki matnda so‘raydi: “14-avgust muddatli viloyat hokimidan kelgan topshiriqlarni ko‘rsat”. AI aynan tegishli ro‘yxatni ochadi va natijani tushuntiradi.",
    points: [
      "Murakkab filtrlar va sahifalar o‘rniga tabiiy o‘zbek tilidagi so‘rov",
      "Natijadan bir bosishda kerakli sahifaga yoki topshiriq kartasiga o‘tish",
      "Xabar faqat tanlangan shaxsga yuboriladi — umumiy tarqatish taklif qilinmaydi",
    ],
    metrics: [
      "Ovozda so‘rov",
      "Aniq filtr",
      "Xavfsiz amal",
    ],
    visual: "voice",
    theme:
      "bg-[radial-gradient(700px_260px_at_20%_10%,#dbeafe_0%,transparent_65%),linear-gradient(130deg,#eef2ff_0%,#dbeafe_38%,#ede9fe_100%)]",
  },
  {
    id: "review",
    title: "AI topshiriq ijrosini faqat qabul qilmaydi — tekshiradi",
    kicker: "Natija sifati: muddat, mazmun, dalil va kamchilik tahlili",
    statement:
      "Ijrochi “bajarildi” desa, AI javobdagi dalil, muddat va topshiriq maqsadini solishtiradi. Yetishmayotgan qismni aniqlab, qayta so‘rash yoki rahbar ko‘rigiga yuborishni taklif qiladi.",
    cards: [
      {
        title: "Aniq dalil",
        body: "“Bajarildi” degan javobga ilova, natija va o‘lchov bog‘lanadi.",
      },
      {
        title: "Sifat signali",
        body: "AI muddatdan ham muhimroq savolni beradi: “Natija maqsadga mosmi?”",
      },
      {
        title: "Rahbar nazorati",
        body: "Noaniq yoki xavfli ijro darhol rahbar e’tiboriga chiqadi.",
      },
      {
        title: "O‘rganadigan tizim",
        body: "Takrorlanadigan kamchiliklar bo‘yicha oldingi choralarni eslatadi.",
      },
    ],
    visual: "review",
    theme:
      "bg-[linear-gradient(130deg,#f8fafc_0%,#ecfeff_50%,#eff6ff_100%)]",
  },
  {
    id: "governance",
    title: "AI Kengash ish tartibi",
    kicker: "Yig‘ilish o‘rnini oldindan to‘ldiradigan raqamli konsensus",
    statement:
      "AI Kengash o‘z-o‘zidan “buyruq” bermaydi. Birinchi navbatda dalil yig‘iladi, keyin qaror uchun 2–3 variant bilan xulosa tayyorlanadi.",
    points: [
      "Dalil: topshiriq, fayl, izoh, tarixiy kontekst",
      "Savol: yetishmayotgan ma’lumot uchun avtomatik izlanish",
      "Tayyor xulosa: dalilga bog‘langan variant va tavsiya darajasi",
    ],
    cards: [
      { title: "Foyda", body: "Noto‘g‘ri qaror xavfini sezilarli kamaytiradi" },
      { title: "Nazorat", body: "Tasdiqsiz hech narsa ijro etilmaydi" },
      { title: "Shaffoflik", body: "Har qaror uchun hujjatli “nima uchun?” izi bor" },
      { title: "Skalalash", body: "Har xil bo‘limlar va darajalarga tez moslashadi" },
    ],
    visual: "council",
    theme:
      "bg-[radial-gradient(700px_300px_at_20%_5%,#ffe4a7_0%,transparent_52%),linear-gradient(130deg,#f0fdf4_0%,#ecfeff_50%,#ecfccb_100%)]",
  },
  {
    id: "future",
    title: "Bugunni boshqarish va 5 yilni oldindan ko‘rish",
    kicker: "Boshqaruvning keyingi darajasi: tahlil, prognoz, virtual hamkorlik",
    statement:
      "Platforma hozirgi ijro holatidan tashqari, 5 yillik ko‘rsatkichlar dinamikasi, hududlar taqqoslanishi va virtual ofisdagi tezkor hamkorlikni yagona boshqaruv tajribasiga birlashtiradi.",
    points: [
      "5 yillik trend va ehtimoliy xavflar bo‘yicha ssenariylar",
      "Hudud, bo‘lim va ijrochi kesimida xolis taqqoslash",
      "Virtual ofisda tezkor muhokama, majlis va kelishilgan natija",
    ],
    metrics: ["Trend", "Ssenariy", "Hamkorlik"],
    cta: "Natija faqat tezlik emas — boshqaruvdagi xolis dalil darajasi oshadi.",
    visual: "future",
    theme:
      "bg-[linear-gradient(130deg,#ecfeff_0%,#dcfce7_45%,#f0fdf4_100%)]",
  },
  {
    id: "trust",
    title: "AI tavsiya beradi. Rahbar qaror qiladi.",
    kicker: "Shaffoflik, nazorat va ma’lumotlar xavfsizligi",
    statement:
      "Har AI xulosasida qaysi dalildan foydalangani ko‘rinadi. Tashqi xabar, topshiriq yoki majlis faqat rahbarning tasdiqidan keyin amalga oshadi.",
    points: [
      "Rol va vakolat doirasida ko‘rinadigan ma’lumotlar",
      "Har amal uchun tekshiruv, tasdiq va o‘zgarmas audit izi",
      "Noaniq holatda AI taxminni fakt sifatida ko‘rsatmaydi",
    ],
    cta: "Ishonchli AI — rahbarning vakolatini kuchaytiradi, uning o‘rnini egallamaydi.",
    visual: "trust",
    theme:
      "bg-[radial-gradient(700px_300px_at_50%_10%,#fde68a_0%,transparent_55%),linear-gradient(130deg,#dcfce7_0%,#f0fdf4_50%,#ccfbf1_100%)]",
  },
  {
    id: "roi",
    title: "Vaqt tejalishi — boshqaruv quvvatiga aylanadi",
    kicker: "Qiymat modeli: vaqt, tezlik va ijro sifati",
    statement:
      "300 xodimli tashkilotda har bir xodimning haftasiga 2.5 soat takroriy ma’lumot yig‘ish va izoh berishga sarflansa, yiliga 39 000 soat vaqt ketadi. Shu jarayonning 40%ini avtomatlashtirish 15 600 soatni mazmunli ishga qaytaradi.",
    points: [
      "Kechikishlarni erta aniqlash va tizimli to‘siqlarni tez bartaraf etish",
      "Rahbarning qaror uchun to‘liq manzaraga erishish vaqtini qisqartirish",
      "Hisobot, ijro va mas’uliyat zanjirining sifatini oshirish",
    ],
    metrics: ["15 600 soat/yil", "40% avtomatlashtirish", "300 xodimlik model"],
    cta: "Bu prognoz, kafolat emas: pilot davomida aniq bazaviy ko‘rsatkichlar bilan o‘lchanadi.",
    visual: "value",
    theme:
      "bg-[linear-gradient(130deg,#ecfeff_0%,#dcfce7_45%,#f0fdf4_100%)]",
  },
  {
    id: "cta",
    title: "Pilotni hozir ishga tushiramiz",
    kicker: "Rahbarga mos, tezkor va o‘lchovli yo‘l xaritasi",
    statement:
      "3 bosqichda joriy etamiz: mavjud oqimlarni ulash, rahbar va xodimlar uchun amaliy ssenariylarni sozlash, natijani ochiq ko‘rsatkichlar bilan o‘lchash.",
    points: [
      "1-bosqich: muammo va topshiriq oqimlarini AI bilan ulash",
      "2-bosqich: 5 Whys + AI Kengashni rahbar uchun optimallashtirish",
      "3-bosqich: hisobot, prognoz va virtual ofisni bitta tajribaga birlashtirish",
    ],
    cta: "Ochiq demo rejimida kirib, boshqaruvchi jamoa bilan natijani sinovdan o‘tkazamiz.",
    visual: "pilot",
    theme:
      "bg-[radial-gradient(700px_300px_at_50%_10%,#fde68a_0%,transparent_55%),linear-gradient(130deg,#dcfce7_0%,#f0fdf4_50%,#ccfbf1_100%)]",
  },
];

function SlideVisual({ visual }: { visual: Slide["visual"] }) {
  const frame = "relative overflow-hidden rounded-[28px] border border-[#2d6288] bg-[#0b2949] p-5 text-white shadow-xl shadow-black/25 backdrop-blur";
  const icon = (name: string, className = "") => <MSIcon name={name} className={`h-5 w-5 ${className}`} />;

  if (visual === "command") {
    return (
      <div className={`${frame} min-h-[300px] !bg-[#103b67] !text-white border-white/20`}>
        <div className="absolute -right-14 -top-14 h-48 w-48 rounded-full bg-cyan-300/20 blur-2xl" />
        <p className="relative text-xs font-semibold uppercase tracking-[0.16em] text-cyan-100">Boshqaruv paneli</p>
        <div className="relative mt-6 rounded-2xl border border-white/20 bg-white/[0.14] p-4">
          <div className="flex items-center justify-between"><span className="text-sm font-semibold">Bugungi ish holati</span><span className="rounded-full bg-emerald-300/20 px-2 py-1 text-[11px] font-bold text-emerald-100">YANGILANDI</span></div>
          <div className="mt-5 grid grid-cols-3 gap-2">
            {[['12','Muddati yaqin'],['03','AI signal'],['86%','Ijro']].map(([value, label]) => <div key={label} className="rounded-xl border border-white/15 bg-[#06192d]/45 p-2.5"><strong className="block text-lg text-white">{value}</strong><span className="text-[11px] font-semibold leading-tight text-white/90">{label}</span></div>)}
          </div>
        </div>
        <div className="relative mt-4 flex items-center gap-3 rounded-2xl bg-white px-4 py-3 text-[#103b67] shadow-lg"><span className="grid h-9 w-9 place-items-center rounded-xl bg-cyan-100">{icon("auto_awesome", "text-cyan-700")}</span><span className="text-sm font-bold">AI nazorat markazi</span></div>
      </div>
    );
  }

  if (visual === "case") {
    return <div className={`${frame} min-h-[330px] !bg-[#0b2949] !text-white border-white/15`}>
      <div className="flex items-start justify-between gap-3"><div><p className="text-[11px] font-bold uppercase tracking-[0.16em] text-cyan-100">Jonli muammo kartasi</p><p className="mt-1 text-sm font-bold">Attestatsiya natijasi past</p></div><span className="rounded-full bg-amber-300 px-2.5 py-1 text-[10px] font-black text-[#422006]">TAHLILDA</span></div>
      <div className="mt-5 space-y-2.5 border-l border-white/20 pl-4">{[["09:08","Xodim muammoni va faylni biriktirdi"],["09:15","AI: “Qaysi mavzular bo‘yicha natija past?”"],["09:27","HR va O‘quv bo‘limiga aniq savol yuborildi"],["11:06","Ildiz sabab: o‘quv mazmuni test talabiga mos emas"]].map(([time, event], n) => <div key={time} className="relative text-xs leading-5 text-white/85"><span className={`absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full ${n === 3 ? "bg-[#94c11f] ring-4 ring-[#94c11f]/20" : "bg-cyan-300"}`} /><span className="mr-2 font-black text-cyan-200">{time}</span>{event}</div>)}</div>
      <div className="mt-5 grid grid-cols-2 gap-2"><div className="rounded-xl bg-white/10 p-3"><p className="text-[10px] text-white/60">Yechim 1</p><p className="mt-1 text-xs font-bold">Modulni yangilash</p></div><div className="rounded-xl bg-[#94c11f] p-3 text-[#103b67]"><p className="text-[10px] font-bold opacity-70">Yechim 2</p><p className="mt-1 text-xs font-black">Qayta attestatsiya</p></div></div>
    </div>;
  }

  if (visual === "voice") {
    return <div className={`${frame} min-h-[300px] !bg-gradient-to-br from-[#113b68] to-[#29679e] !text-white border-white/20`}>
      <p className="text-xs font-semibold uppercase tracking-[0.16em] text-cyan-100">Ovozli so‘rov</p>
      <div className="mt-5 flex items-center gap-3"><span className="grid h-14 w-14 place-items-center rounded-2xl bg-cyan-300 text-[#113b68] shadow-lg">{icon("mic", "h-7 w-7")}</span><div className="flex gap-1 items-center">{[15,28,42,22,50,30,16].map((h, n) => <span key={n} className="w-1.5 rounded-full bg-cyan-200" style={{height:h}} />)}</div></div>
      <div className="mt-7 rounded-2xl bg-white/12 p-4 text-sm leading-6 text-white/90">“14-avgust muddatli viloyat hokimidan kelgan topshiriqlarni ko‘rsat.”</div>
      <div className="mt-3 flex items-center gap-2 text-xs font-semibold text-cyan-100">{icon("verified", "h-4 w-4")} Aniq filtrlandi · 7 ta topshiriq</div>
    </div>;
  }

  if (visual === "review") {
    return <div className={`${frame} min-h-[300px] !bg-[#f8fcff] !text-[#153c5d] !border-[#b9d7ea]`}>
      <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#154273]">AI ijro tekshiruvi</p>
      <div className="mt-5 rounded-2xl border border-[#b9d7ea] bg-[#dceef6] p-4"><div className="flex items-center justify-between"><span className="text-sm font-bold text-[#153c5d]">“Bajarildi” hisoboti</span><span className="text-xs font-black text-[#8a4b08]">72% moslik</span></div><div className="mt-4 space-y-2.5">{([ ["check_circle","Muddat talabi bajarilgan",true], ["attach_file","Dalil fayli biriktirilgan",true], ["warning","Ko‘rsatkich bo‘yicha natija yo‘q",false] ] as Array<[string, string, boolean]>).map(([i, text, ok]) => <div key={text} className="flex items-center gap-2.5 text-xs font-semibold text-[#244a67]"><span className={ok ? "text-[#087f5b]" : "text-[#a35b00]"}>{icon(i, "h-4 w-4")}</span>{text}</div>)}</div></div>
      <div className="mt-3 rounded-xl bg-[#154273] p-3 text-xs font-semibold leading-5 text-white">AI tavsiyasi: natija ko‘rsatkichini va dalilni to‘ldirish uchun ijrochiga qaytarilsin.</div>
    </div>;
  }

  if (visual === "council") {
    const agents = [["account_balance","Strateg"],["analytics","Tahlilchi"],["gavel","Huquqshunos"],["groups","Ijrochi"]];
    return <div className={`${frame} min-h-[300px] !bg-[#102f54] !text-white border-white/10`}>
      <p className="text-xs font-semibold uppercase tracking-[0.16em] text-cyan-100">AI Kengash</p>
      <div className="mt-5 grid grid-cols-2 gap-3">{agents.map(([i, title], n) => <div key={title} className="rounded-2xl border border-white/10 bg-white/10 p-3"><span className={`grid h-9 w-9 place-items-center rounded-xl ${n % 2 ? "bg-cyan-200 text-cyan-900" : "bg-[#94c11f] text-[#103b67]"}`}>{icon(i)}</span><p className="mt-3 text-sm font-bold">{title}</p><p className="mt-1 text-[11px] text-white/65">dalilni baholaydi</p></div>)}</div>
      <div className="mt-4 rounded-2xl bg-white p-3 text-[#103b67]"><div className="flex gap-2">{icon("auto_awesome", "text-[#2784c6]")}<span className="text-sm font-bold">Yakuniy sintez</span></div><p className="mt-1 text-xs leading-5 text-slate-600">2 qaror varianti va xavf bahosi tayyor.</p></div>
    </div>;
  }

  if (visual === "future") {
    return <div className={`${frame} min-h-[300px] !bg-[#f8fcff] !text-[#153c5d] !border-[#b9d7ea]`}>
      <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#154273]">2026 — 2030</p>
      <div className="mt-8 flex h-28 items-end gap-2">{[42,55,48,76,92].map((h, n) => <div key={h} className="flex flex-1 flex-col items-center gap-2"><div className="w-full rounded-t-xl bg-gradient-to-t from-[#154273] to-[#46a4dd]" style={{height:h}} /><span className="text-[10px] font-bold text-slate-500">{2026+n}</span></div>)}</div>
      <div className="mt-6 grid grid-cols-2 gap-3"><div className="rounded-2xl bg-cyan-50 p-3 text-sm font-bold text-cyan-900">{icon("query_stats", "mb-2 text-cyan-700")}<br/>Trend va prognoz</div><div className="rounded-2xl bg-lime-50 p-3 text-sm font-bold text-lime-900">{icon("groups", "mb-2 text-lime-700")}<br/>Virtual ofis</div></div>
    </div>;
  }

  if (visual === "trust") {
    return <div className={`${frame} min-h-[300px] !bg-gradient-to-br from-slate-900 to-[#154273] !text-white border-white/10`}>
      <span className="grid h-14 w-14 place-items-center rounded-2xl bg-[#94c11f] text-[#103b67]">{icon("shield_lock", "h-7 w-7")}</span>
      <h2 className="mt-5 text-xl font-black">Tasdiqlangan harakat</h2>
      <div className="mt-4 space-y-3">{["Dalil tekshirildi", "Vakolat tekshirildi", "Rahbar tasdiqladi"].map((label, n) => <div key={label} className="flex items-center gap-3 text-sm"><span className="grid h-7 w-7 place-items-center rounded-full bg-white/10 text-[#b6df5f]">{icon(n === 2 ? "check" : "lock", "h-4 w-4")}</span>{label}</div>)}</div>
      <p className="mt-6 rounded-xl bg-white/10 p-3 text-xs leading-5 text-white/75">Hech bir tashqi xabar yoki buyruq tasdiqsiz yuborilmaydi.</p>
    </div>;
  }

  if (visual === "value") {
    return <div className={`${frame} min-h-[300px] !bg-gradient-to-br from-[#effbff] to-[#f3fbe5] !text-[#153c5d] !border-[#b9d7ea]`}>
      <p className="text-xs font-bold uppercase tracking-[0.16em] text-emerald-800">Yillik salohiyat</p>
      <div className="mt-5 rounded-3xl bg-[#103b67] p-5 text-white"><span className="text-4xl font-black tabular-nums">15 600</span><span className="ml-2 text-sm font-semibold text-cyan-100">soat/yil</span><p className="mt-2 text-xs leading-5 text-white/70">Takroriy axborot yig‘ish jarayonining 40% avtomatlashtirilgandagi ehtimoliy natija.</p></div>
      <div className="mt-4 grid grid-cols-3 gap-2">{[["schedule","Vaqt"],["speed","Tezlik"],["verified","Sifat"]].map(([i, label]) => <div key={label} className="rounded-xl border border-emerald-100 bg-white p-2 text-center text-xs font-bold text-slate-700">{icon(i, "mx-auto mb-1 text-emerald-700")}<br/>{label}</div>)}</div>
    </div>;
  }

  return <div className={`${frame} min-h-[300px] !bg-[#103b67] !text-white border-white/15`}>
    <p className="text-xs font-semibold uppercase tracking-[0.16em] text-cyan-100">Pilot yo‘l xaritasi</p>
    <div className="mt-7 space-y-4">{[["1", "Oqimlarni ulash"],["2", "AI ssenariylarini sozlash"],["3", "Natijani o‘lchash"]].map(([n, label]) => <div key={n} className="flex items-center gap-4"><span className="grid h-10 w-10 place-items-center rounded-2xl bg-[#94c11f] font-black text-[#103b67]">{n}</span><span className="text-sm font-bold">{label}</span></div>)}</div>
    <div className="mt-7 rounded-2xl bg-white/10 p-4"><p className="text-sm font-bold">Yakuniy maqsad</p><p className="mt-1 text-xs leading-5 text-white/70">Tezroq, dalillangan va izchil boshqaruv qarori.</p></div>
  </div>;
}

export default function PresentationPage() {
  const [index, setIndex] = useState(0);
  const [isTransitioning, setIsTransitioning] = useState(false);
  const touchStart = useRef({ x: 0, y: 0 });
  const total = DECK.length;
  const current = DECK[index];

  const goToSlide = useCallback(
    (next: number) => {
      if (next < 0 || next >= total || next === index) return;
      setIsTransitioning(true);
      window.setTimeout(() => {
        setIndex(next);
        setIsTransitioning(false);
      }, 120);
    },
    [index, total],
  );

  const goPrev = useCallback(() => goToSlide(index - 1), [goToSlide, index]);
  const goNext = useCallback(() => goToSlide(index + 1), [goToSlide, index]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (
        event.key === "ArrowRight" ||
        event.key === "ArrowDown" ||
        event.key === "PageDown" ||
        event.key === " "
      ) {
        event.preventDefault();
        goNext();
        return;
      }
      if (
        event.key === "ArrowLeft" ||
        event.key === "ArrowUp" ||
        event.key === "PageUp"
      ) {
        event.preventDefault();
        goPrev();
        return;
      }
      if (event.key === "Home") {
        event.preventDefault();
        goToSlide(0);
        return;
      }
      if (event.key === "End") {
        event.preventDefault();
        goToSlide(total - 1);
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [goNext, goPrev, goToSlide, total]);

  useEffect(() => {
    const onTouchStart = (event: TouchEvent) => {
      const touch = event.touches[0];
      if (!touch) return;
      touchStart.current = { x: touch.clientX, y: touch.clientY };
    };

    const onTouchEnd = (event: TouchEvent) => {
      const touch = event.changedTouches[0];
      if (!touch) return;
      const dx = touch.clientX - touchStart.current.x;
      const dy = touch.clientY - touchStart.current.y;
      if (Math.abs(dx) < 60 && Math.abs(dy) < 60) return;
      if (Math.abs(dx) > Math.abs(dy)) {
        if (dx < 0) goNext();
        else goPrev();
      } else if (dy < 0) {
        goNext();
      } else {
        goPrev();
      }
    };

    window.addEventListener("touchstart", onTouchStart, { passive: true });
    window.addEventListener("touchend", onTouchEnd, { passive: true });
    return () => {
      window.removeEventListener("touchstart", onTouchStart);
      window.removeEventListener("touchend", onTouchEnd);
    };
  }, [goNext, goPrev]);

  const progress = useMemo(() => Math.round(((index + 1) / total) * 100), [index, total]);

  return (
    <main className="min-h-dvh overflow-hidden bg-[#06192d] text-white">
      <section
        className="relative min-h-dvh w-full overflow-hidden bg-[radial-gradient(circle_at_12%_8%,rgba(39,132,198,.32),transparent_28%),radial-gradient(circle_at_85%_88%,rgba(148,193,31,.17),transparent_24%),linear-gradient(140deg,#06192d_0%,#0a3157_54%,#071d33_100%)] px-5 py-6 md:px-8 md:py-10"
        aria-label="Hokimlik AI taqdimoti"
      >
        <div aria-hidden className="absolute left-[12%] top-[18%] h-72 w-72 rounded-full border border-cyan-200/10" />
        <div aria-hidden className="absolute bottom-[-12rem] right-[8%] h-[30rem] w-[30rem] rounded-full border border-lime-200/10" />
        <div className="mx-auto max-w-6xl h-full flex flex-col">
          <div className="mb-5 flex items-center justify-between gap-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-cyan-100/20 bg-white/10 px-3 py-1.5 text-xs font-semibold text-cyan-50 shadow-sm backdrop-blur">
              <MSIcon name="auto_awesome" className="h-4 w-4 text-[#b6df5f]" />
              Hokimlik AI Boshqaruv Taqdimoti
            </div>
            <div className="inline-flex gap-2">
              <Link href="/dashboard">
                <Button size="sm" variant="outline" className="border-white/20 bg-white/10 text-white hover:bg-white/20 hover:text-white">
                  Dashboard
                </Button>
              </Link>
              <Button size="sm" variant="outline" className="border-white/20 bg-white/10 text-white hover:bg-white/20 hover:text-white" onClick={() => window.print()}>
                <MSIcon name="print" className="h-4 w-4" />
                PDF/Print
              </Button>
            </div>
          </div>

          <article
            className={`relative flex-1 rounded-[32px] border border-white/15 bg-[#082540]/90 p-6 md:p-10 shadow-2xl shadow-black/35 backdrop-blur-xl transition-all duration-300 ${
              isTransitioning ? "opacity-0 translate-y-2" : "opacity-100 translate-y-0"
            }`}
          >
            <div className="flex h-full flex-col">
              <div className="mb-6 flex items-start justify-between gap-3">
                <p className="text-xs font-bold uppercase tracking-[0.2em] text-cyan-100">
                  {current.kicker}
                </p>
                <p className="text-xs font-semibold text-white/70">
                  Slayd {index + 1} / {total}
                </p>
              </div>

              <div className="grid flex-1 items-start gap-6 lg:grid-cols-[minmax(0,1.28fr)_minmax(290px,.72fr)] lg:gap-10">
              <div className="min-w-0">
              <h1 className="text-3xl md:text-5xl font-black leading-[1.06] tracking-tight text-white">
                {current.title}
              </h1>

              <p className="mt-5 max-w-4xl text-base md:text-xl leading-8 text-slate-200">
                {current.statement}
              </p>

              {!!current.points?.length && (
                <ul className="mt-7 grid gap-4 md:grid-cols-2">
                  {current.points.map((item) => (
                    <li
                      key={item}
                      className="rounded-2xl border border-white/10 bg-white/[0.06] px-5 py-4 text-sm font-medium text-slate-100 md:text-base leading-relaxed"
                    >
                      <span className="inline-flex items-start gap-3">
                        <MSIcon name="check_circle" className="h-5 w-5 text-[#b6df5f] mt-0.5 shrink-0" />
                        <span>{item}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              )}

              {!!current.metrics?.length && (
                <div className="mt-7 grid gap-3 sm:grid-cols-3">
                  {current.metrics.map((metric) => (
                    <div
                      key={metric}
                      className="rounded-2xl border border-cyan-200/20 bg-cyan-100/10 px-4 py-3 text-sm font-bold text-cyan-50"
                    >
                      {metric}
                    </div>
                  ))}
                </div>
              )}

              {!!current.cards?.length && (
                <div className="mt-8 grid gap-3 md:grid-cols-2">
                  {current.cards.map((item) => (
                    <div
                      key={item.title}
                      className="rounded-2xl border border-white/10 bg-white/[0.06] p-4"
                    >
                      <div className="text-base font-bold text-white">{item.title}</div>
                      <p className="mt-2 text-sm leading-7 text-slate-200">{item.body}</p>
                    </div>
                  ))}
                </div>
              )}

              {current.cta ? (
                <p className="mt-7 rounded-2xl bg-[#94c11f] px-4 py-3 text-sm font-bold text-[#06213b] shadow-lg shadow-lime-300/10 max-w-3xl">
                  {current.cta}
                </p>
              ) : null}
              </div>

              <SlideVisual visual={current.visual} />
              </div>

              <div className="mt-auto pt-8">
                <div className="h-2 w-full overflow-hidden rounded-full bg-white/15">
                  <div
                    className="h-full rounded-full bg-[#94c11f] transition-all duration-300"
                    style={{ width: `${progress}%` }}
                  />
                </div>
                <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                  <div className="text-xs font-semibold text-white/70">
                    Navigatsiya: <span className="font-mono text-white">← → / ↑ ↓ / Space</span> yoki mobilda suring
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {DECK.map((slide, slideIndex) => (
                      <button
                        key={slide.id}
                        type="button"
                        onClick={() => goToSlide(slideIndex)}
                        className={`h-8 min-w-8 rounded-full border px-2.5 text-xs font-semibold transition ${
                          slideIndex === index
                            ? "bg-[#94c11f] text-[#06213b] border-[#94c11f]"
                            : "bg-white/10 text-white border-white/15 hover:bg-white/20"
                        }`}
                        aria-label={`${slideIndex + 1}-slaydga o‘tish`}
                      >
                        {slideIndex + 1}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </article>

          <div className="mt-5 flex flex-wrap justify-between gap-3">
            <Button size="lg" variant="outline" className="border-white/20 bg-white/10 text-white hover:bg-white/20 hover:text-white disabled:opacity-30" onClick={goPrev} disabled={index === 0}>
              <MSIcon name="navigate_before" className="h-4 w-4" />
              Oldingi
            </Button>
            <Button size="lg" className="bg-[#94c11f] text-[#06213b] hover:bg-[#b6df5f] disabled:opacity-30" onClick={goNext} disabled={index === total - 1}>
              Keyingi
              <MSIcon name="navigate_next" className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </section>
    </main>
  );
}
