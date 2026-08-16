"use client";

import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MSIcon } from "@/components/ui/ms-icon";

type KPIBlock = {
  title: string;
  value: string;
  impact: string;
  tone: "blue" | "green" | "violet";
};

type ModuleBlock = {
  title: string;
  icon: string;
  whatItChanges: string;
  wow: string;
  result: string;
};

const kpis: KPIBlock[] = [
  {
    title: "Topshiriq nazorati",
    value: "24/7",
    impact:
      "Yangi topshiriq, kechikish va muddat bo‘yicha real vaqtda kuzatuv.",
    tone: "blue",
  },
  {
    title: "Xodim vaqt samaradorligi",
    value: "≈ 43%",
    impact:
      "Tasdiqlash jarayoni, topilgan muammo va eskalatsiyalar avtomatlashtiriladi.",
    tone: "green",
  },
  {
    title: "Rahbar qarori tezligi",
    value: "3-7 daqiqa",
    impact:
      "Ko‘p vaziyatlarda muhokamadan oldin aniq tavsiya bilan qaror tayyor.",
    tone: "violet",
  },
];

const modules: ModuleBlock[] = [
  {
    title: "Masalalar va topshiriqlar",
    icon: "task_alt",
    whatItChanges:
      "Masala qo‘shishdan boshlab ijroga o‘tilguncha AI status va muvofiqlikni kuzatadi.",
    wow: "Avtomatik tekshiruvlar orqali muammo manbaini topish va taklif etish.",
    result:
      "Topshiriqni qabul qilishdan to bajarilishgacha bo‘lgan siklning aniqqaror hisobi.",
  },
  {
    title: "Topshiriqni AI bilan tahlil qilish",
    icon: "insights",
    whatItChanges:
      "Matn, fayl va faoliyat tarixiga qarab topshiriqdagi ehtimoliy kamchilikni ochadi.",
    wow: "Muhim qismni “avvalgi holatga nisbatan” taqqoslab, ogohlantiradi.",
    result: "Vaqtini bo‘shatadi va sifatni oshiradi: xatoliklar oldindan kamayadi.",
  },
  {
    title: "AI Assistant (ovoz / matn)",
    icon: "mic",
    whatItChanges:
      "Vazifani ovoz bilan yozdirish, savol berish, natijani fayllar bilan birga topshiriqqa qo‘shish.",
    wow: "Rahbar uchun “qisqa xulosa + amal uchun taklif” formatida javob.",
    result: "Ma’lumot olish va javob topish vaqti sezilarli qisqaradi.",
  },
  {
    title: "Dashboard va hisobot AI",
    icon: "monitoring",
    whatItChanges:
      "Yuklangan hisobot fayllaridan LLM asosida trend va og‘ish bo‘yicha yengil tushuntirish.",
    wow: "Har kuni yangilanadigan “qaror uchun tayyor” indikatorlar pleylisti.",
    result: "Ko‘rsatkichlar bilan ishni rejalash tezligi oshadi.",
  },
  {
    title: "Muhim xabarlar (Telegram)",
    icon: "campaign",
    whatItChanges:
      "Xodimlar, mas’ul yoki rahbarga maxsus holatlar uchun aniq sharoit bilan bildiradi.",
    wow: "Alohida guruh/fakultativ spam emas — faqat aniq masalaga oid xabar.",
    result: "Rasmiylik saqlangan holda real vaqtda javobni tezlashtirish.",
  },
  {
    title: "Muammolar + AI Kengash",
    icon: "neurology",
    whatItChanges:
      "Yangi muammo kiritilgach, 5 Whys orqali dalil bilan chuqurlashadi; yetishmasa so‘rov yuboradi.",
    wow: "Kengash a’zolari natijani o‘zaro bahs yuritmasdan: dalil, xavf, variant, tavsiya bilan beradi.",
    result:
      "Qaror oldidan noto‘g‘ri taxminni kamaytiradigan dalillashgan muhokama.",
  },
  {
    title: "5 yillik tahlil",
    icon: "insights",
    whatItChanges:
      "Tarixiy ko‘rsatkichlar asosida prognoz, riskli yo‘nalish va samaradorlik istiqbolini ko‘rsatadi.",
    wow: "“Qaysi ish bugun qimmatga tushadi”dan “kelgusi yillar uchun og‘riq nuqtalari”ga o‘tish.",
    result: "Strategik qarorlar faktlar bilan: taxmin emas, dalillangan yo‘nalish.",
  },
  {
    title: "Virtual ofis",
    icon: "groups",
    whatItChanges:
      "Masofaviy hamkorlik, yig‘ilish, hujjat almashinuvi va tezkor murojaat uchun markaz.",
    wow: "Hamma ish jarayonini bir ekranda: topshiriq, muammo, xabar, yig‘ilish izlari.",
    result: "Muloqot bo‘shlig‘i qisqaradi, uzilishsiz operatsion tezlik saqlanadi.",
  },
];

const valueProjections = [
  {
    title: "Yil bo‘yicha vaqtdan tejalish",
    text: "300 xodimga ega tashkilotda o‘rtacha 2.5 soat/kun xodim o‘z navbatida hisobot, status filtr, izoh yig‘ish va uzatishga sarflasa: yiliga 273,750 soat bo‘ladi. 40% avtomatlashtirish bilan 109,500 soat tejaydi.",
  },
  {
    title: "Kechikishning kamayishi",
    text: "Topshiriq va muammo oqimida “ovozli so‘rov + avtomatik eskalatsiya + muhim xabar” oqimi bilan birinchi filtrlash vaqti tushadi. Natijada “qayerga yetib bormagan” muammolar 30–45% kamayish istiqboli.",
  },
  {
    title: "Rahbar uchun qaror quvvati",
    text: "AI Kengash xulosasidan oldingi har bir vakillik: dalil, risk va alternativlar bilan keladi. Bu esa “hamma joydan bittadan xabar yig‘ib qaror chiqarish” usulini “bitta yakkahol qaror qobilyati + nazorat”ga o‘tkazadi.",
  },
];

const tabs = [
  {
    id: "pitch",
    label: "Taqdimot",
    icon: "auto_awesome",
  },
  {
    id: "demo",
    label: "Xolati oqimi",
    icon: "flowchart",
  },
  {
    id: "roi",
    label: "Qiymat modeli",
    icon: "trending_up",
  },
];

function toneClass(tone: KPIBlock["tone"]) {
  if (tone === "green") return "border-emerald-300/60 bg-emerald-50 text-emerald-900 dark:border-emerald-500/25 dark:bg-emerald-500/10 dark:text-emerald-200";
  if (tone === "violet") return "border-violet-300/60 bg-violet-50 text-violet-900 dark:border-violet-500/25 dark:bg-violet-500/10 dark:text-violet-200";
  return "border-sky-300/60 bg-sky-50 text-sky-900 dark:border-sky-500/25 dark:bg-sky-500/10 dark:text-sky-200";
}

export default function PresentationPage() {
  return (
    <div className="relative space-y-8 pb-12">
      <div className="relative overflow-hidden rounded-3xl border border-border/70 bg-gradient-to-br from-slate-50 via-white to-indigo-50 p-8 dark:from-slate-950 dark:via-slate-900 dark:to-slate-950">
        <div className="pointer-events-none absolute inset-0">
          <span className="absolute left-10 top-5 h-28 w-28 rounded-full bg-cyan-400/20 blur-3xl" />
          <span className="absolute right-10 top-16 h-20 w-20 rounded-full bg-violet-400/20 blur-3xl" />
          <span className="absolute bottom-5 left-1/2 h-24 w-24 -translate-x-1/2 rounded-full bg-amber-300/15 blur-3xl" />
        </div>
        <div className="relative flex flex-wrap items-end gap-6">
          <div className="min-w-0 max-w-3xl">
            <p className="mb-3 inline-flex items-center rounded-full border border-foreground/15 bg-white/55 px-3 py-1 text-xs font-semibold uppercase tracking-wide dark:bg-white/10">
              Hokimlik uchun strategik AI platforma pitchi
            </p>
            <h1 className="text-3xl font-black leading-tight tracking-tight sm:text-4xl">
              Samardorlikni oshiradigan <span className="text-primary">AI boshqaruv ekotizimi</span>
            </h1>
            <p className="mt-5 max-w-3xl text-base leading-7 text-muted-foreground">
              Taqdimot bu yerga kirish uchun emas, balki rahbar uchun <strong>qaror tezligini</strong> va
              <strong> amaliy natijani</strong> ko‘rsatuvchi tezkor boshqaruv modelidir.  
              Barcha modulalar real vaziyatga ulangan: masalalar, ijro, dalil, AI xulosasi va rahbar qarori.
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Button asChild>
                <Link href="/dashboard">Dashboardga kirish</Link>
              </Button>
              <Button asChild variant="outline">
                <Link href="/ai-hokimlik">AI Kengashni ko‘rish</Link>
              </Button>
              <Button asChild variant="ghost">
                <Link href="/problems/new">Muammo kiriting</Link>
              </Button>
            </div>
          </div>
          <div className="grid flex-1 gap-3 min-w-64 sm:max-w-sm">
            {kpis.map((item) => (
              <Card key={item.title} className={`border ${toneClass(item.tone)} shadow-sm`}>
                <CardContent className="p-4">
                  <div className="text-xs font-semibold uppercase tracking-wider text-foreground/70">
                    {item.title}
                  </div>
                  <div className="mt-2 text-2xl font-black">{item.value}</div>
                  <p className="mt-2 text-sm leading-6 text-foreground/80">{item.impact}</p>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      </div>

      <Tabs defaultValue="pitch" className="w-full">
        <TabsList className="grid h-auto w-full grid-cols-3 gap-2 bg-card/70 p-1 text-xs">
          {tabs.map((tab) => (
            <TabsTrigger
              key={tab.id}
              value={tab.id}
              className="flex h-12 items-center gap-2 text-xs font-semibold sm:text-sm"
            >
              <MSIcon className="h-4 w-4">{tab.icon}</MSIcon>
              {tab.label}
            </TabsTrigger>
          ))}
        </TabsList>

        <TabsContent value="pitch" className="mt-6">
          <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {modules.map((m) => (
              <Card key={m.title} className="group border-border/80 bg-card/85">
                <CardHeader className="pb-3">
                  <CardTitle className="text-base leading-6">
                    <span className="mr-2 inline-flex h-8 w-8 items-center justify-center rounded-full bg-primary/10 text-primary">
                      <MSIcon className="h-4 w-4">{m.icon}</MSIcon>
                    </span>
                    {m.title}
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3 text-sm text-muted-foreground">
                  <p className="leading-6"><strong className="text-foreground">Nima o‘zgaradi:</strong> {m.whatItChanges}</p>
                  <p className="leading-6"><strong className="text-foreground">WOW xususiyati:</strong> {m.wow}</p>
                  <p className="leading-6"><strong className="text-foreground">Natija:</strong> {m.result}</p>
                </CardContent>
              </Card>
            ))}
          </section>
        </TabsContent>

        <TabsContent value="demo" className="mt-6">
          <section className="grid gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-2 border-emerald-300/50 bg-emerald-50/55 dark:border-emerald-500/25 dark:bg-emerald-500/10">
              <CardHeader>
                <CardTitle className="text-lg">AI bilan muammo hal etish oqimi (5 Whys)</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4 text-sm leading-7">
                <ol className="space-y-2">
                  <li>1. Xodim muammo yuboradi (izoh + asos fayl bilan).</li>
                  <li>2. AI zudlik bilan 5 Whys asosida “ma’lumot yetadimi?” tekshiradi.</li>
                  <li>3. Ma’lumot yetishmasa, maxsus savol to‘plami bilan AI ko‘proq dalil yig‘adi.</li>
                  <li>4. Zarur bo‘lsa 2–3 muassasadan aniq axborot so‘raydi.</li>
                  <li>5. Yetarli bo‘lgach, AI Kengashga “dalilga asoslangan” xulosa yuboradi.</li>
                  <li>6. AI Kengash 3 ta tavsiya variantini, xavfni va amalni ko‘rsatadi.</li>
                </ol>
                <p className="font-medium text-foreground">
                  Bu oqimda rahbarga chiqadigan holat faqat “yetarli dalil va tavsiyalar bilan tayyor” bo‘lgan holatga aylanadi.
                </p>
              </CardContent>
            </Card>

            <Card className="border-violet-300/50 bg-violet-50/55 dark:border-violet-500/25 dark:bg-violet-500/10">
              <CardHeader>
                <CardTitle className="text-lg">Topshiriq jarayonida AI audit</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm leading-7">
                <p>Har bir topshiriqda AI quyidagini kuzatadi:</p>
                <ul className="list-disc space-y-1 pl-5">
                  <li>Qaysi o‘zgartirish qayta bajarilish xavfini oshiradi.</li>
                  <li>Muddat, toifalar, mas’ul, fayl ko‘rsatkichlariga asoslangan og‘ish.</li>
                  <li>Yakuniy hisobotda “xulosa – xavf – tavsiya” formatida ko‘rinadi.</li>
                </ul>
                <p className="text-foreground">Maqsad — “kimdir noto‘g‘ri qildi” emas, “qanday tuzatish kerak” modelini kuchaytirish.</p>
              </CardContent>
            </Card>

            <Card className="border-blue-300/50 bg-blue-50/50 dark:border-blue-500/25 dark:bg-blue-500/10">
              <CardHeader>
                <CardTitle className="text-lg">Hisobotdan AI bilan yangilanish</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm leading-7">
                <p>Yuklangan fayl kirishida AI keyingi narsalarni chiqaradi:</p>
                <ul className="list-disc space-y-1 pl-5">
                  <li>Asosiy ko‘rsatkichlar trendi.</li>
                  <li>Qaysi bo‘limda og‘ish borligi.</li>
                  <li>Qaysi qadam bilan rahbarqaror “qaror xulosasi” olinishi.</li>
                </ul>
                <p>Shu bilan dashboard “raqam ombori” emas, <strong>qaror paneli</strong>ga aylanadi.</p>
              </CardContent>
            </Card>
          </section>
        </TabsContent>

        <TabsContent value="roi" className="mt-6">
          <section className="grid gap-4 md:grid-cols-2">
            {valueProjections.map((item) => (
              <Card key={item.title} className="border-border bg-card/80">
                <CardHeader>
                  <CardTitle className="text-base">{item.title}</CardTitle>
                </CardHeader>
                <CardContent className="text-sm leading-7 text-muted-foreground">
                  {item.text}
                </CardContent>
              </Card>
            ))}
          </section>
        </TabsContent>
      </Tabs>

      <Card className="border-primary/40 bg-primary/4">
        <CardHeader>
          <CardTitle className="text-xl">Yakuniy qiymat bayoni</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4 text-sm leading-7 text-muted-foreground">
          <p>
            Bu platforma hokimlik miqyosida “fakt to‘planmay qolgan tizimli xatolarni” kamaytiradi, xabarlar va topshiriqlarni tarqoq boshqarishdan
            <strong> birlashtirilgan qaror markaziga</strong> o‘tkazadi.  
            Natijada resurs sarfi kamayib, javob berish vaqti qisqaradi, nazorat kuchayadi va hamkorlik shaffoflashadi.
          </p>
          <p className="text-foreground font-semibold">
            “Qaysi ish qimmatga tushyapti, qaysi ish tezroq hal bo‘lyapti, qaysi qaror qaysi natija berdi?” — shu savollarga endi bir ekran orqali javob olinadi.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}

