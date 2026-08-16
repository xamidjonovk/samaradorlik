# “AI Hokimlik” yagona qaror va ijro markazi

## Batafsil texnik topshiriq (TZ)

| Atribut | Qiymat |
|---|---|
| Hujjat versiyasi | 1.2 |
| Sana | 2026-08-16 |
| Holat | Tasdiqlash uchun tayyor |
| Mahsulot | Hokimlik topshiriqlari va samaradorlik platformasi |
| Ishchi nom | AI Hokimlik |
| Boshlang‘ich auditoriya | `super_admin` va alohida ruxsat berilgan `rahbar` |
| Asosiy kirish nuqtasi | Bitta sidebar menyusi va bitta `/ai-hokimlik` workspace |

---

## 1. Hujjat maqsadi

Ushbu TZ platformadagi topshiriqlar, majlislar, audio transkriptlar, hisobotlar,
fayllar, tashkilot tuzilmasi, ijro tarixi, audit va kommunikatsiya imkoniyatlarini
bitta uzluksiz AI boshqaruv tajribasiga birlashtirish talablarini belgilaydi.

Mahsulot oddiy chatbot, statistik dashboard, xarita yoki dekorativ “AI tavsiya”
bo‘lmasligi kerak. U rahbarga quyidagi yangi boshqaruv qobiliyatlarini beradi:

1. murakkab muammoni turli vakolatli AI nuqtai nazarlarida tekshirtirish;
2. har bir xulosaning dalilini ko‘rish va manbaga o‘tish;
3. qarama-qarshi ma’lumotlar va yashirilgan sabablarni aniqlash;
4. bir nechta qaror variantining real operatsion oqibatini hisoblash;
5. tanlangan qarorni nazorat qilinadigan missiyaga aylantirish;
6. rahbar tasdig‘idan keyin topshiriq, xabar yoki majlisni xavfsiz ijro etish;
7. natijani real vaqtda kuzatish va zarur bo‘lsa rejani qayta ko‘rib chiqish.

## 2. Mahsulotning asosiy va’dasi

> AI Hokimlik ma’lumot ko‘rsatmaydi — muammoni tekshiradi, dalillarni ochadi,
> qarorlarni solishtiradi va tasdiqlangan qarorning ijrosini boshqaradi.

Tizimning markaziy birligi “chat xabari” yoki “dashboard kartasi” emas,
**Qaror ishi (`Decision Case`)** bo‘ladi. Har bir savol, kengash muhokamasi,
dalil, ssenariy, tasdiq va ijro natijasi shu ish doirasida saqlanadi.

## 3. Qat’iy mahsulot tamoyillari

### 3.1. Dalilsiz qat’iy xulosa yo‘q

- Har bir faktik da’vo kamida bitta `EvidenceRef` bilan bog‘lanadi.
- Dalil mavjud bo‘lmasa, matn “Taxmin” yoki “Ma’lumot yetarli emas” sifatida
  ko‘rsatiladi.
- AI ishonch foizini o‘zi uydirmaydi. Ishonchlilik deterministik omillar:
  manba soni, yangiligi, qarama-qarshilik va qamrov asosida hisoblanadi.
- Manbada yo‘q raqam, sana, ism yoki sabab yaratish taqiqlanadi.

### 3.2. AI tavsiya qiladi, vakolatli inson tasdiqlaydi

- AI hech qachon o‘z tashabbusi bilan topshiriq yaratmaydi, ijrochini
  almashtirmaydi, majlis belgilamaydi yoki erkin shakldagi boshqaruv xabarini
  yubormaydi.
- Istisno: xodim 5 Whys tahlilini explicit boshlagach, faqat policy bilan
  cheklangan, individual va audit qilinadigan `INFORMATION_REQUEST` savollari
  14.6-bo‘lim qoidalari asosida avtomatik yuborilishi mumkin.
- Har bir yozuvchi/tashqi amal oldindan ko‘riladigan typed taklifga aylanadi.
- Tasdiqlash ekranida oluvchi, matn, muddat, ijrochi, o‘zgaradigan maydonlar va
  kutilayotgan ta’sir ochiq ko‘rsatiladi.
- Tasdiq faqat tegishli permissionga ega foydalanuvchidan qabul qilinadi.

### 3.3. Bir tajriba, bir kontekst

- AI Kengash, Haqiqat grafigi, Qarorlar laboratoriyasi va Mission Control
  alohida menyu yoki alohida mahsulot bo‘lmaydi.
- Foydalanuvchi bir `Decision Case` ichida savoldan ijrogacha uzluksiz o‘tadi.
- Kichik ekranda bosqichlar ketma-ket ochiladi; desktopda bir workspace ichida
  panel va drawerlar orqali ishlaydi.

### 3.4. Mavjud biznes qoidalari chetlab o‘tilmaydi

- TaskFlow, assignment lock, status state machine, approval chain, notification
  policy, quiet hours, RBAC va history grantlar qayta ishlatiladi.
- AI uchun “maxsus aylanma yo‘l” yaratilmaydi.
- Mavjud domainlar bir-birini bevosita import qilmaydi; yangi integratsiyalar
  `app.shared` kontraktlari yoki domain servis interfeyslari orqali ishlaydi.

### 3.5. Prognoz fakt sifatida ko‘rsatilmaydi

- Kuzatilgan fakt, hisoblangan ko‘rsatkich, AI talqini va ssenariy natijasi
  vizual va API darajasida alohida turlarga ega bo‘ladi.
- Qarorlar laboratoriyasi causal “bashorat” bermaydi; mavjud yuklama,
  bog‘liqlik va tarixiy tezlik asosidagi cheklangan simulyatsiya beradi.

## 4. Scope va non-goals

### 4.1. Scope ichida

- matn, ovoz va fayl orqali savol/maqsad qabul qilish;
- entity va intentni aniq rezolyutsiya qilish;
- tizim bo‘ylab ruxsatga mos dalillarni izlash;
- AI Kengashning strukturali muhokamasi;
- da’vo–dalil–qarama-qarshilik grafigi;
- 2–3 ta ssenariyni deterministik solishtirish;
- typed action proposal va explicit confirmation;
- topshiriq yaratish/qayta taqsimlash/status taklifi;
- aniq shaxsga notification/Telegram xabari;
- majlis yaratish taklifi;
- maqsadli Mission Control va real-time timeline;
- jonli majlisdan qarorlar va va’dalarni draftga olish;
- xodim kiritgan muammoli vaziyatni adaptiv 5 Whys orqali chuqurlashtirish;
- dalil yetishmasa tegishli mas’ullarga individual axborot so‘rovi yuborish;
- ildiz sabab yetarlicha ochilgach muammoni rahbar dashboardiga chiqarish;
- xodimga qabul qiluvchi rahbarni tanlash yoki bevosita bir pog‘ona yuqori
  rahbarni default qo‘llash;
- muammo ichida reporter–rahbar yozishmasi, dalilli hal qilish va boshqaruv
  zanjiri bo‘ylab latest-summary bilan eskalatsiya;
- immutable audit, model/prompt versiyasi va execution receipt.

### 4.2. Scope tashqarisida

- AI’ga mustaqil ma’muriy vakolat berish;
- tashqi yopiq davlat tizimlariga majburiy integratsiya;
- inson haqida maxfiy psixologik profil yoki manipulyativ reyting;
- dalilsiz “kim aybdor” hukmi;
- yuridik kuchga ega qarorni avtomatik chiqarish;
- real dunyo natijasini kafolatlovchi causal prognoz;
- umumiy xodimlar bazasiga noaniq buyruq bilan ommaviy xabar yuborish;
- xodimni ayblash, bosim o‘tkazish yoki 5 Whys javobini samaradorlik jazosi
  sifatida avtomatik ishlatish;
- kritik xavfsizlik yoki korrupsiya signalini “tahlil tugamadi” deb rahbardan
  yashirish;
- yangi dekorativ 3D xarita yoki qiymatsiz “futuristic” animatsiyalar.

## 5. Asosiy foydalanuvchi ssenariysi

```mermaid
flowchart LR
    A["Savol yoki maqsad"] --> B["Tushunish va aniqlashtirish"]
    B --> C["Dalillarni yig‘ish"]
    C --> D["AI Kengash muhokamasi"]
    D --> E["Haqiqat grafigi"]
    E --> F["Qaror variantlari"]
    F --> G["Rahbar tanlovi"]
    G --> H["Action preview va tasdiq"]
    H --> I["Mission Control ijrosi"]
    I --> J["Natija va qayta rejalash"]
```

### 5.1. Misol

Rahbar ovozda aytadi:

> “Avgust oyida viloyat hokimidan tushgan kechikkan topshiriqlarning asl
> sababini top. Eng katta muammoni hal qilish uchun variant ber.”

Tizim:

1. “viloyat hokimi”, “avgust”, “kechikkan” va “sabab”ni typed intentga ajratadi;
2. qo‘llangan filtrlarni chip ko‘rinishida ko‘rsatadi;
3. natijaga kirmagan obyektlar va sababini sanaydi;
4. topshiriq, tarix, ijrochi yuklamasi, izoh, blocker, hisobot va majlis
   ma’lumotlarini permission doirasida oladi;
5. AI Kengashda Ijro, Resurs, Nazorat, Tanqidchi va Strateg agentlarini ishlatadi;
6. har bir da’voni dalil bilan beradi;
7. uchta variantning yuklama va muddat oqibatini hisoblaydi;
8. rahbar tanlagan variantni aniq topshiriq/xabar/majlis draftlariga aylantiradi;
9. tasdiqdan so‘ng Mission Control ishini boshlaydi;
10. real natijani baseline bilan solishtirib boradi.

## 6. Yagona workspace UX

### 6.1. Kirish va navigatsiya

- Sidebar’da bitta `AI Hokimlik` bandi.
- Route: `/ai-hokimlik`.
- Ichki bosqichlar alohida sidebar menyusi bo‘lmaydi.
- URL case holatini saqlaydi: `/ai-hokimlik/cases/{caseId}`.
- To‘g‘ridan-to‘g‘ri link ochilganda foydalanuvchi aynan o‘sha case va tanlangan
  evidence/action holatiga qaytadi.

### 6.2. Desktop kompozitsiyasi

1. **Chap rels — Ishlar:** yangi ish, faol missiyalar, tasdiq kutayotganlar,
   yaqindagi ishlar.
2. **Markaz — Mission Thread:** savol, AI kengash javoblari, qaror kartalari,
   action previewlar va execution hodisalari bitta vaqt oqimida.
3. **O‘ng kontekst paneli:** tanlangan holatga qarab Evidence, Graph, Scenario
   yoki Mission holati. Bu alohida sahifa emas.
4. **Pastki Command Composer:** matn, mikrofon, fayl, “Stop”, “Qayta urinish”.

### 6.3. Mobil 390×844

- Markaziy thread asosiy ekran bo‘ladi.
- Ishlar ro‘yxati chap drawer orqali ochiladi.
- Evidence/Graph/Scenario/Mission pastdan ochiladigan full-height sheet bo‘ladi.
- Tasdiqlash primary tugmasi sticky footer’da, lekin action tafsilotlari
  ko‘rilmaguncha disabled.
- Barcha grafiklarning jadval ko‘rinishidagi accessible alternativasi bo‘ladi.

### 6.4. Vizual til

- Futuristic effekt dekoratsiya bilan emas, jonli agent muhokamasi, yoritilayotgan
  dalil bog‘lanishlari, real-time execution timeline va aniq state transition
  orqali yaratiladi.
- Rang semantikasi qat’iy:
  - ko‘k — tasdiqlangan fakt;
  - binafsha — AI talqini;
  - sariq — taxmin/noaniqlik;
  - qizil — qarama-qarshilik/xavf;
  - yashil — tasdiqlangan yoki muvaffaqiyatli ijro.
- Animatsiyalar `prefers-reduced-motion`ni hurmat qiladi.
- “Typing” effekti manba tayyor bo‘lmasdan yolg‘on progress ko‘rsatmaydi.

### 6.5. Majburiy UI holatlari

Har bir modul quyidagi holatlarga ega bo‘lishi shart:

- initial/empty;
- resolving;
- clarification required;
- retrieving evidence;
- partial data;
- council running;
- ready;
- awaiting approval;
- executing;
- partially succeeded;
- failed and retryable;
- failed and non-retryable;
- permission denied;
- source changed/stale;
- cancelled.

## 7. Command Composer va intent rezolyutsiyasi

### 7.1. Inputlar

- matn;
- ovoz;
- PDF/DOCX/XLSX/image kabi mavjud upload policy ruxsat bergan fayllar;
- mavjud task, majlis, hisobot yoki xodimni `@mention` qilish;
- avvalgi case ichidagi follow-up savol.

### 7.2. Typed intentlar

Kamida quyidagi intentlar qo‘llanadi:

- `ANSWER_WITH_EVIDENCE`;
- `FILTER_AND_NAVIGATE`;
- `INVESTIGATE_CAUSE`;
- `COMPARE_OPTIONS`;
- `CREATE_MISSION`;
- `PROPOSE_TASK`;
- `PROPOSE_REASSIGNMENT`;
- `PROPOSE_MESSAGE`;
- `PROPOSE_MEETING`;
- `CHECK_CLAIM`;
- `SUMMARIZE_CASE`.

LLM natijasi Pydantic/JSON Schema bilan validatsiya qilinadi. Schema’dan o‘tmagan
natija hech qachon action yoki navigatsiyaga aylantirilmaydi.

### 7.3. Entity resolution

Entity turlari:

- user;
- department;
- territory/district;
- task source;
- task;
- majlis;
- report/submission;
- date range;
- status/priority;
- mission/case.

Rezolyutsiya qoidalari:

1. exact ID yoki `@mention` eng yuqori ustuvorlikda;
2. exact normalized ism;
3. ism + lavozim/bo‘lim kombinatsiyasi;
4. fuzzy match faqat tanlash uchun nomzod beradi;
5. bir nechta nomzod bo‘lsa, tizim savol beradi;
6. noaniq shaxs hech qachon department yoki `all`ga kengaytirilmaydi;
7. “barcha”, “hamma xodim”, “butun bo‘lim” explicit yozilmasa broadcast yo‘q.

### 7.4. Filter va navigatsiya kontrakti

`TaskFilterIntent` quyidagi maydonlarni qo‘llaydi:

```json
{
  "status": ["assigned", "in_progress"],
  "priority": [],
  "deadline_from": "2026-08-14T00:00:00+05:00",
  "deadline_to": "2026-08-14T23:59:59+05:00",
  "source_ids": [],
  "creator_ids": [],
  "assignee_ids": [],
  "department_ids": [],
  "scope": "visible",
  "timezone": "Asia/Tashkent"
}
```

Natijada UI quyidagilarni ko‘rsatadi:

- AI qanday savolni tushungani;
- qo‘llangan filtrlar;
- topilgan natija soni;
- ruxsat yoki ma’lumot yetishmasligi sabab chiqarib tashlanganlar soni;
- `/tasks?...` typed deep-link;
- “Filtrni ochish” va “Shu natija bo‘yicha tergov boshlash” amallari.

## 8. Decision Case modeli

### 8.1. Lifecycle

```text
DRAFT
  → RESOLVING
  → NEEDS_CLARIFICATION | RETRIEVING
  → COUNCIL_RUNNING
  → READY_FOR_DECISION
  → DECIDED
  → ACTIONS_PENDING_APPROVAL
  → MISSION_ACTIVE
  → COMPLETED | CANCELLED | FAILED
```

### 8.2. Case tarkibi

- original input va modality;
- normalized question/goal;
- resolved entities va qo‘llangan filterlar;
- data scope va data cutoff;
- council runlar;
- claims, evidence va contradictions;
- scenario variants;
- selected decision;
- action proposals va approvals;
- mission va milestone’lar;
- immutable event timeline;
- model/prompt/tool versiyalari;
- yakuniy outcome va lessons learned.

### 8.3. Case yangiligi

- Har evidence `source_updated_at` va `snapshot_hash`ga ega.
- Manba o‘zgarsa case’da “Dalil yangilangan” banneri chiqadi.
- Qaror tasdiqlashdan avval write-actionga ta’sir qiladigan manbalar qayta
  validatsiya qilinadi.
- Eski council javobi avtomatik qayta yozilmaydi; yangi run sifatida saqlanadi.

## 9. AI Kengash

### 9.1. Agentlar

| Agent | Vazifasi | Gapirishga ruxsat berilgan asos |
|---|---|---|
| Ijro agenti | muddat, status, bog‘liqlik, task oqimi | Task, TaskHistory, TaskFlag, Blocker |
| Tashkilot agenti | vakolat, ijrochi, bo‘lim, yuklama | User, Department, TaskAssignee, TaskFlow |
| Majlis agenti | qaror, va’da, speaker va kontekst | Majlis, transcript span, candidate, minutes |
| Nazorat agenti | da’volarni tekshirish, zid ma’lumot | AuditLog, response, file, history |
| Resurs agenti | yuklama va operatsion cheklov | active tasks, deadlines, dependencies |
| Tanqidchi agent | zaif dalil, alternativ izoh, bias | boshqa agent claimlari va evidence coverage |
| Strateg agent | variantlarni sintez qilish | faqat yuqoridagi tasdiqlangan claimlar |

Agentlar real xodimning “raqamli nusxasi” deb ko‘rsatilmaydi. Ular vakolatli
analitik nuqtai nazar bo‘lib, inson nomidan gapirmaydi.

### 9.2. Orchestration

1. Planner savolni subquestionlarga bo‘ladi.
2. Policy engine har subquestion uchun ko‘rish mumkin bo‘lgan manbalarni beradi.
3. Retriever evidence paketlarini yig‘adi.
4. Agentlar parallel ravishda strukturali claimlar chiqaradi.
5. Critic qarama-qarshilik va evidence gaplarni topadi.
6. Synthesizer faqat valid claimlardan executive brief yaratadi.
7. Validator har faktik gapda citation borligini tekshiradi.
8. Citation yo‘q gap fakt bo‘lsa natija bloklanadi yoki “taxmin”ga tushiriladi.

### 9.3. Agent javob kontrakti

```json
{
  "position": "Kechikishning asosiy operatsion omili — kech taqsimlash.",
  "claims": [
    {
      "text": "31 topshiriq ijrochiga muddatdan 48 soat oldin berilgan.",
      "kind": "observed",
      "evidence_ids": ["ev_1", "ev_2"],
      "counter_evidence_ids": [],
      "confidence": 0.91
    }
  ],
  "unknowns": ["Topshiriqlar nega kech taqsimlangani tizimda qayd etilmagan."],
  "recommendation": null
}
```

### 9.4. Kengash chiqishi

- “Bir jumlada vaziyat”;
- tasdiqlangan 3–7 muhim fakt;
- asosiy qarama-qarshiliklar;
- noma’lum qolgan savollar;
- agentlar kelishgan va kelishmagan nuqtalar;
- qaror variantlariga o‘tish uchun yetarlilik bahosi.

## 10. Haqiqat grafigi va evidence tizimi

### 10.1. Graph vazifasi

Graph chiroyli tarmoq ko‘rsatish uchun emas. U quyidagi savollarga izchil javob
berishi kerak:

- bu xulosa qaysi obyektlardan kelib chiqdi;
- qaror qaysi topshiriqlarga aylangan;
- kimga qachon yetkazilgan;
- qaysi hisobot uni “bajarildi” deb da’vo qilgan;
- qaysi keyingi dalil da’voga zid;
- qaysi bog‘liqlik kechikishni kuchaytirgan.

### 10.2. Node turlari

- `TASK`;
- `TASK_RESPONSE`;
- `TASK_FILE`;
- `TASK_EVENT`;
- `USER`;
- `DEPARTMENT`;
- `MAJLIS`;
- `TRANSCRIPT_SPAN`;
- `REPORT`;
- `AUDIT_EVENT`;
- `CLAIM`;
- `DECISION`;
- `ACTION`;
- `MISSION`;
- `METRIC_SNAPSHOT`.
- `PROBLEM`;
- `PROBLEM_ROUTE`;
- `PROBLEM_MESSAGE`.

### 10.3. Edge turlari

- `ASSIGNED_TO`;
- `CREATED_BY`;
- `BELONGS_TO`;
- `DERIVED_FROM`;
- `RESPONDS_TO`;
- `DECIDED_IN`;
- `DEPENDS_ON`;
- `BLOCKED_BY`;
- `SUPPORTS`;
- `CONTRADICTS`;
- `LED_TO`;
- `PROPOSES`;
- `EXECUTES`;
- `MEASURES`.
- `REPORTED_BY`;
- `ROUTED_TO`;
- `ESCALATED_TO`;
- `RESOLVED_BY`.

`LED_TO` causal edge faqat explicit hujjat yoki qoidaviy deterministik aloqa
bo‘lsa ishlatiladi. Statistik birga sodir bo‘lish `CORRELATED_WITH` sifatida
alohida yoziladi; causal deb ko‘rsatilmaydi.

### 10.4. EvidenceRef

Har dalil quyidagilarni saqlaydi:

- source type va source ID;
- source version/updated_at;
- snapshot hash;
- ko‘rsatiladigan excerpt;
- fayl/transkript uchun offset yoki timestamp;
- author/actor;
- event time;
- freshness;
- access scope;
- extractor va extractor version;
- exact deep-link;
- revoked/stale holati.

Evidence ochilganda server foydalanuvchining joriy ruxsatini qayta tekshiradi.
Case’da avval ko‘rilgan bo‘lishi keyingi kirish uchun doimiy ruxsat bermaydi.

### 10.5. Search/RAG

- PostgreSQL structured filterlar uchun asosiy manba bo‘lib qoladi.
- Full-text/semantic index faqat matnli dalil topish uchun ishlatiladi.
- Birinchi relizda `pgvector` yoki mavjud infratuzilmaga mos indeks qo‘llanadi;
  alohida tashqi vector SaaS talab qilinmaydi.
- Chunklar source ID, permission scope, checksum va offsetsiz indeksga kiritilmaydi.
- Retrieval avval RBAC scope’ni toraytiradi, keyin semantic ranking qiladi.
- LLM butun DB yoki foydalanuvchi ko‘rishga haqli bo‘lmagan matnni olmaydi.

### 10.6. Mavjud tizim manbalari

| Manba | Mavjud implementatsiya | AI Hokimlikda ishlatilishi |
|---|---|---|
| Topshiriq va ijro tarixi | `domains/tasks` | status, muddat, ijrochi, dependency, response, comment, file, approval va tarix |
| Qoidaviy AI signallar | `domains/ai` | risk, hidden blocker, overload va priority uchun deterministik signal |
| Rahbar AI draftlari | `domains/assistant` | immutable submission va human-review action patterni |
| Ovozli virtual ofis | `domains/virtual_office` | audio/chat/file intake va assignable member konteksti |
| Majlis rejalari | `domains/majlis` | qatnashchi, vaqt, fayl, reminder va delivery holati |
| Majlis audio/transkript | `domains/audio` | utterance, timestamp, speaker, candidate va meeting analytics |
| Hisobotlar | `domains/reports`, `domains/data_reports`, `domains/dashboard_files` | KPI, Excel faktlari, AI summary va source fayllar |
| Tashkilot tuzilmasi | `domains/users`, `domains/departments`, `domains/org_tree` | ism/lavozim/bo‘lim, hierarchy, manager va workload scope |
| Audit | `domains/audit` | old/new state, actor, vaqt va contradiction tekshiruvi |
| Kommunikatsiya | `domains/notifications`, `domains/telegram` | direct recipient, kanal policy, quiet hours va delivery receipt |
| Natural-language filter | `domains/voice` | mavjud intent, task query va recipient resolverni mustahkamlab reuse qilish |

Bir xil fakt bir nechta manbada bo‘lsa canonical source belgilanadi. Masalan task
statusi uchun `tasks` canonical, notification matni yoki AI summary canonical emas.

## 11. Qarorlar laboratoriyasi

### 11.1. Maqsad

Kengash aniqlagan muammo uchun 2–3 real bajariladigan variantni bir xil baseline
bo‘yicha solishtirish.

### 11.2. Qo‘llab-quvvatlanadigan interventionlar

- topshiriqni qayta taqsimlash;
- topshiriqni bir nechta child taskga ajratish;
- prioritetni oshirish;
- nazoratchi qo‘shish;
- qo‘shimcha majlis belgilash;
- individual reminder/escalation;
- muddat o‘zgartirishni taklif qilish;
- dependent tasklar ketma-ketligini o‘zgartirish.

### 11.3. Simulyatsiya yadrosi

LLM hisob-kitob qilmaydi. U faqat intervention variantlarini strukturali taklif
qiladi. Hisoblash alohida deterministik engine’da bajariladi:

- joriy active task count;
- yaqin deadline’lar;
- historical completion duration median/P75;
- ayni ijrochining kechikish darajasi;
- task effort estimate mavjud bo‘lsa;
- task dependency DAG;
- assignment lock va TaskFlow qoidalari;
- parallel task capacity konfiguratsiyasi.

### 11.4. Har variant chiqishi

- o‘zgaradigan obyektlar;
- kutilayotgan tugash intervali, bitta aniq sana emas;
- overloadga tushadigan foydalanuvchilar;
- xavfga tushadigan boshqa topshiriqlar;
- policy violationlar;
- qaytarish mumkin bo‘lgan va qaytarib bo‘lmaydigan amallar;
- data sufficiency;
- confidence band;
- “hech narsa qilmaslik” baseline bilan farq.

### 11.5. Taqiqlar

- yetarli tarix bo‘lmasa sun’iy aniqlik berilmaydi;
- insonning “samaradorligi” himoyalangan atribut yoki subyektiv matn asosida
  taxmin qilinmaydi;
- simulyatsiya natijasi real outcome deb ko‘rsatilmaydi;
- LLM bergan raqam engine qayta hisoblamasa UI’ga chiqmaydi.

## 12. Action proposal va xavfsiz ijro

### 12.1. Umumiy state machine

```text
DRAFT
  → VALIDATING
  → NEEDS_CLARIFICATION | READY
  → CONFIRMED | REJECTED | EXPIRED
  → EXECUTING
  → SUCCEEDED | PARTIALLY_SUCCEEDED | FAILED | CANCELLED
```

### 12.2. Action turlari

- `CREATE_TASK`;
- `UPDATE_TASK`;
- `REASSIGN_TASK`;
- `ADD_SUPERVISOR`;
- `PROPOSE_DEADLINE_CHANGE`;
- `CREATE_MAJLIS`;
- `SEND_DIRECT_MESSAGE`;
- `SEND_DEPARTMENT_BROADCAST`;
- `CREATE_SAVED_VIEW`;
- `START_MISSION`.

Direct message va broadcast alohida action turlari bo‘ladi. Birini ikkinchisiga
fallback qilish taqiqlanadi.

### 12.3. Dry-run

Tasdiqlashdan oldin server:

- actor permissionini;
- target visibilityni;
- TaskFlow assignment policy’ni;
- assignment lockni;
- task current version/statusni;
- notification preference va quiet hoursni;
- duplicate/idempotency holatini;
- recipient snapshotni;
- expected side effectlarni tekshiradi.

Dry-run natijasi UI’da `allowed`, `blocked`, `warning` sifatida ko‘rsatiladi.

### 12.4. Tasdiqlash

- Foydalanuvchi action kartasini ochib tafsilotlarni ko‘rishi shart.
- Bir nechta action batch bo‘lsa, har biri alohida tanlanadi; “hammasini tasdiqlash”
  faqat barcha action tafsilotlari ochilgach aktivlashadi.
- Tasdiq `action_id`, `version`, `payload_hash` va optional comment bilan yuboriladi.
- Tasdiqlangan payload keyin jim o‘zgartirilmaydi. O‘zgarish yangi version va yangi
  tasdiq talab qiladi.

### 12.5. Idempotent ijro

- Har actionda UUID `idempotency_key` UNIQUE bo‘ladi.
- Transactional outbox action va eventni bir transactionda yozadi.
- Worker bir actionni qayta olsa avval receiptni tekshiradi.
- Tarmoq uzilganda frontend polling orqali yakuniy receiptni oladi.
- `SUCCEEDED` action ikkinchi marta bajarilmaydi.

### 12.6. Komiljon acceptance qoidasi

Buyruq:

> “Telegramdan sun’iy intellekt bo‘yicha maslahatchi Komiljonga xabar jo‘nat.”

Kutiladigan oqim:

1. user directory’dan ism + role_description/department bo‘yicha nomzod topiladi;
2. bitta exact match bo‘lsa UI’da UUID emas, ism, lavozim va bo‘lim ko‘rsatiladi;
3. bir nechta match bo‘lsa tanlash so‘raladi;
4. match bo‘lmasa “topilmadi” deyiladi;
5. hech bir holatda barcha xodim yoki butun bo‘lim taklif qilinmaydi;
6. xabar matni va qabul qiluvchi tasdiqlanmaguncha yuborilmaydi;
7. send receipt Telegram delivery natijasini saqlaydi.

## 13. Mission Control

### 13.1. Mission ta’rifi

Mission — aniq baseline, target, deadline, metric formula, interventionlar va
egasi mavjud bo‘lgan boshqaruv kampaniyasi.

Noto‘g‘ri maqsad:

> “Ijroni yaxshila.”

To‘g‘ri maqsad:

> “Viloyat hokimi manbasidagi overdue topshiriqlar ulushini 2026-09-15 gacha
> 38% dan 25% ga tushirish.”

### 13.2. Mission yaratish

1. goal parser metric, scope, baseline va deadline’ni ajratadi;
2. metric engine baseline’ni qayta hisoblaydi;
3. foydalanuvchi targetni tasdiqlaydi;
4. kengash intervention rejasini beradi;
5. qaror laboratoriyasi variantlarni solishtiradi;
6. tanlangan actionlar tasdiqlanadi;
7. mission `ACTIVE`ga o‘tadi.

### 13.3. Mission tarkibi

- metric definition va SQL/engine version;
- immutable baseline snapshot;
- target va deadline;
- owner va watchers;
- milestones;
- linked tasks/majlis/actions;
- risk register;
- update cadence;
- intervention history;
- actual outcome;
- final retrospective.

### 13.4. Monitoring

- Task/Kafka hodisasi kelganda affected missionlar qayta hisoblanadi.
- Celery Beat fallback sifatida davriy reconciliation qiladi.
- UI WebSocket orqali metric, milestone va action state yangilanishini oladi.
- Realtime event yo‘qolsa `GET mission` authoritative holatni qaytaradi.
- Metric yomonlashsa AI yangi actionni avtomatik bajarmaydi; “replan proposal”
  yaratadi va tasdiq kutadi.

### 13.5. Mission yopilishi

- targetga erishilgan;
- deadline tugagan;
- rahbar bekor qilgan;
- metric/data source yaroqsiz bo‘lib qolgan.

Yopilishda baseline, actual, bajarilgan interventionlar, xarajat/proxy effort,
muvaffaqiyatli va samarasiz qarorlar ko‘rsatiladi.

## 14. Muammoli vaziyat va adaptiv 5 Whys tahlili

### 14.1. Maqsad

Xodim bildirgan xom muammoni darhol rahbar dashboardiga chiqarish o‘rniga,
uning faktlari, ta’siri, sabablar zanjiri va asoslovchi dalillarini tartibli
yig‘ish. Yetarli ma’lumot shakllangach rahbarga qisqa, lekin tekshiriladigan
root-cause case ko‘rsatiladi.

Bu funksiya mavjud `Blocker`ni almashtirmaydi:

- `Blocker` — aniq topshiriq ijrosini to‘xtatgan operatsion to‘siq;
- `ProblemCase` — mustaqil yoki task bilan bog‘liq, bir nechta shaxs va sababni
  qamrab olishi mumkin bo‘lgan tekshirilayotgan muammoli vaziyat.

Taskga bog‘langan muammo ijroni real to‘xtatsa, foydalanuvchi mavjud Blocker’ni
ham yaratishi mumkin. Ikki obyekt ID bilan bog‘lanadi, ammo statuslari mustaqil.

### 14.2. Muammo yaratish yo‘llari

#### A. Mustaqil muammo

Xodim `+ Muammoli vaziyat` tugmasini bosib quyidagilarni kiritadi:

- qisqa sarlavha;
- nima sodir bo‘lgani;
- qachon va qayerda sodir bo‘lgani;
- hozirgi ta’sir;
- zarar/xavf ko‘lami;
- ma’lum bo‘lgan ishtirokchi bo‘lim yoki xodimlar;
- foto, PDF, DOCX, XLSX, audio yoki boshqa ruxsat etilgan asos fayllar;
- maxfiylik darajasi;
- zarur bo‘lsa “kritik” belgisi.
- optional `Qaysi rahbarga yuboriladi` tanlovi; tanlanmasa bevosita bir pog‘ona
  yuqori rahbar draftga default qo‘yiladi.

#### B. Topshiriq ijrosini kiritish vaqtida

Task response formasida `+ Muammoli vaziyat qo‘shish` checkbox/tugmasi bo‘ladi.
Tanlanganda problem formasi response ichida ochiladi, lekin saqlashda:

- frontend avval `/problems` orqali idempotent `DRAFT` yaratadi;
- TaskResponse normal tartibda yaratiladi;
- TaskResponse mutationga opaque `problem_draft_id` correlation sifatida beriladi;
- task transaction outbox hodisasida `problem_draft_id`, task va response IDni yozadi;
- `problem_cases` consumer `linked_task_id` va `linked_response_id`ni idempotent bog‘laydi;
- response fayllaridan qaysilari muammo dalili ekani xodim tomonidan tanlanadi;
- muammo tahlilidagi xato TaskResponse’ning saqlanishini bekor qilmaydi;
- bir xil submit/retry duplicate ProblemCase yaratmaydi.

Bu event-based link domainlararo bevosita importni oldini oladi. Consumer vaqtincha
ishlamasa draft va outbox saqlanadi; reconciliation linkni keyin yakunlaydi.

### 14.3. Dastlabki consent va tushuntirish

Xodim `Tahlilni boshlash`dan oldin quyidagilarni ko‘radi:

- AI 3–5 bosqichli adaptiv savollar berishi;
- javoblar auditda saqlanishi;
- zarur bo‘lsa tegishli mas’ullarga individual savol yuborilishi;
- savol oluvchilar muammo matnining faqat ularga zarur qismini ko‘rishi;
- ildiz sabab tayyor bo‘lgach xodim qabul qiluvchi rahbarni tanlab yuborishi;
- rahbar tanlanmasa tizim bir pog‘ona yuqoridagi rahbarni default qo‘yishi;
- kritik holatlarda rahbar darhol ogohlantirilishi.

Xodim consentni tasdiqlagach AI intervyu boshlanadi. Draft holatida hali hech
kimga notification yuborilmaydi.

### 14.4. Lifecycle

```text
DRAFT
  → INTAKE
  → INTERVIEWING_REPORTER
  → COLLECTING_RESPONSES
  → ANALYZING
  → NEEDS_MORE_INFO | ROOT_CAUSE_READY
  → REPORTER_REVIEW
  → READY_TO_SEND | READY_TO_SEND_WITH_PENDING | INCOMPLETE_ESCALATED
  → SENT_TO_LEADER
  → LEADER_REVIEWING
  → ESCALATED_TO_NEXT_LEADER | COUNCIL_CASE_CREATED | ACTIONED | RESOLVED | CLOSED
```

Qo‘shimcha holatlar:

- `CRITICAL_EARLY_ALERT` — rahbar dastlabki signalni ko‘radi, tahlil davom etadi;
- `PAUSED_BY_REPORTER` — xodim keyin davom ettiradi;
- `AWAITING_RECIPIENT_SELECTION` — bir nechta mos mas’ul topilgan;
- `AWAITING_LEADER_SELECTION` — default rahbar topilmagan yoki xodim boshqa
  ruxsat etilgan rahbarni tanlamoqda;
- `CANCELLED` — faqat xato/dublikat bo‘lsa, sabab bilan;
- `RESTRICTED_REVIEW` — maxfiy/korrupsiya holati maxsus permissionli shaxsga yo‘naladi.

### 14.5. Adaptiv 5 Whys engine

“5 Whys” qat’iy beshta bir xil “Nega?” savoli emas. Engine har bosqichda oldingi
javob, dalil, task tarixi va qarama-qarshilikka qarab aniq savol yaratadi.

#### Savol yaratish qoidalari

- savol bitta fakt yoki sababni aniqlashtiradi;
- savol neutral va ayblovsiz yoziladi;
- “Kim aybdor?” emas, “Qaysi jarayon yoki shart bunga olib keldi?” shakli;
- javobda sana, hodisa, qaror yoki dalil so‘ralishi mumkin;
- oldingi javobni takroran so‘ramaydi;
- tizimda javobi mavjud bo‘lsa xodimdan qayta so‘ramaydi, dalilni taklif qiladi;
- AI topgan fakt xodimga “Tasdiqlang / Noto‘g‘ri / Izoh qo‘shing” ko‘rinishida beriladi;
- har bosqich uchun `why_level`, `question_goal` va `based_on_evidence_ids` saqlanadi.

#### Qachon to‘xtaydi

Engine odatda kamida 3, ko‘pi bilan 5 asosiy why bosqichini bajaradi. Quyidagi
shartlarning barchasi bajarilsa 3 yoki 4 bosqichda to‘xtashi mumkin:

1. kuzatilgan muammo aniq;
2. ta’sir va scope aniq;
3. bevosita sabab evidence bilan tasdiqlangan;
4. bevosita sababni yaratgan tizimli/jarayon sababi aniqlangan;
5. sabab xodim nazorat qiladigan va qilmaydigan qismlarga ajratilgan;
6. muhim qarama-qarshilik qolmagan yoki ochiq ko‘rsatilgan;
7. kamida bitta tekshiriladigan corrective-action yo‘nalishi mavjud.

Beshinchi bosqichdan keyin ham sabab ochilmasa AI “root cause topildi” demaydi.
Case `NEEDS_MORE_INFO` yoki SLA tugaganda `INCOMPLETE_ESCALATED` bo‘ladi.

#### Root cause klassifikatsiyasi

- jarayon;
- vakolat/qaror;
- ma’lumot yetishmasligi;
- boshqa bo‘limga bog‘liqlik;
- resurs;
- texnik;
- kompetensiya/trening;
- rejalashtirish;
- tashqi omil;
- aralash;
- aniqlanmagan.

“Xodim xatosi” o‘zi yakuniy root cause hisoblanmaydi. AI xatoga imkon bergan
jarayon, nazorat, axborot yoki resurs shartini ham tekshirishi shart.

### 14.6. Boshqa mas’ullardan ma’lumot yig‘ish

AI reporter javoblari yetarli bo‘lmasa `InformationRequest` yaratadi. Mas’ul
nomzodlar quyidagi ishonchli bog‘lanishlardan olinadi:

- bog‘langan task ijrochisi, yaratuvchisi yoki supervisor’i;
- task dependency egasi;
- ko‘rsatilgan bo‘lim boshlig‘i;
- audit/history’da tegishli actionni bajargan xodim;
- majlis qatnashchisi yoki tasdiqlangan speaker mapping;
- xodimning explicit `@mention`i;
- org-tree’dagi aniq vakolat/lavozim mosligi.

AI erkin ism o‘ylab topmaydi. Har recipient exact user IDga rezolyutsiya qilinadi.
Bir nechta mos xodim bo‘lsa reporter yoki case triager tanlaydi.

#### Avtomatik yuborish chegarasi

Reporter `Tahlilni boshlash` bilan casega bevosita bog‘langan xodimlarga axborot
so‘rovi yuborilishiga rozilik beradi. AI quyidagi shartlarda alohida tasdiqsiz
internal `INFORMATION_REQUEST` yuborishi mumkin:

- recipient yuqoridagi deterministik bog‘lanishlardan topilgan;
- recipient case ma’lumotini ko‘rishga haqli;
- bitta case bo‘yicha avtomatik recipientlar soni 5 tadan oshmaydi;
- har recipientga faqat uning vakolatiga oid savol yuboriladi;
- savol ommaviy emas;
- maxfiy/korrupsiya case emas;
- rate limit va quiet-hours policy buzilmaydi.

Yangi yoki noaniq recipient, boshqa tashkiliy tarmoq, 5 tadan ortiq recipient va
maxfiy case reporter/triager tasdig‘ini talab qiladi.

#### Yetkazish kanallari

1. qabul qiluvchining asosiy dashboardida `Sizdan ma’lumot kutilmoqda` kartasi;
2. in-app notification;
3. akkaunt bog‘langan va policy ruxsat etsa Telegram notification;
4. Telegram xabarida maxfiy tafsilot emas, tizimdagi himoyalangan deep-link.

Savol oluvchi quyidagilardan birini tanlaydi:

- javob berish;
- fayl biriktirish;
- “Bu mening vakolatim emas” va sabab;
- boshqa aniq mas’ulni tavsiya qilish;
- qo‘shimcha vaqt so‘rash.

Tavsiya qilingan boshqa mas’ul avtomatik recipient bo‘lmaydi; resolver va policy
tekshiruvidan qayta o‘tadi.

### 14.7. InformationRequest SLA va reminderlar

Har savolda:

- exact recipient;
- savol matni;
- nima uchun shu shaxsdan so‘ralayotgani;
- due time;
- status;
- delivery outcome;
- javob/fayl;
- reminder count;
- decline yoki reassignment sababi saqlanadi.

Default SLA severity bo‘yicha konfiguratsiya qilinadi:

- critical — rahbarga darhol, javob uchun 1 soat;
- high — 4 soat;
- medium — 24 soat;
- low — 72 soat.

Reminderlar notification policy’ga rioya qiladi. Bir savol uchun ko‘pi bilan ikki
avtomatik reminder. Javob bo‘lmasa case yashirin qolmaydi: SLA tugagach tegishli
severity routing bo‘yicha `INCOMPLETE_ESCALATED` bo‘ladi yoki
`READY_TO_SEND_WITH_PENDING` holatida reporterga yuborish taklif qilinadi.

Reporterning o‘zi intervyuni tashlab qo‘ysa ham severity hisobga olinadi:

- critical — early alert allaqachon yuborilgan bo‘ladi;
- high — 4 soatlik reminder va intake deadline’dan keyin triagerga incomplete signal;
- medium/low — reporterga reminder, keyin “tugallanmagan” shaxsiy draft;
- tizim tugallanmagan draftni “root cause” yoki rahbar uchun tayyor case deb ko‘rsatmaydi.

Leader eligibility va avtomatik favqulodda routing deterministik policy bilan belgilanadi:

- task-linked case — pickerga task creator/supervisor va ularning vakolat zanjiri qo‘shiladi;
- standalone case — picker reporterning manager/department hierarchy’sidan tuziladi;
- oddiy case’ning yakuniy recipientini reporter 14.9 bo‘yicha tanlaydi;
- high/critical — policy hududiy/viloyat rahbariga avtomatik severity escalation qilishi mumkin;
- restricted — oddiy hierarchy emas, maxsus restricted route.

Har routing qarori `selected_leader_id/current_leader_id`, policy version va sabab
bilan audit qilinadi.

### 14.8. Root-cause yetarlilik gate’i

AI `ROOT_CAUSE_READY` berishdan oldin deterministik validator quyidagilarni
tekshiradi:

- muammo bayoni;
- hodisa vaqti/scope;
- biznes yoki ijroga ta’sir;
- causal chainning 3–5 bosqichi;
- root-cause candidate;
- kamida bitta supporting evidence yoki “evidence unavailable” izohi;
- qarama-qarshi dalillar;
- pending information requests;
- severity va leader routing;
- mumkin bo‘lgan corrective-action yo‘nalishi;
- citation coverage.

AI xulosasi quyidagi to‘rt blokdan iborat bo‘ladi:

1. **Nima sodir bo‘ldi** — faqat tasdiqlangan faktlar;
2. **Nega sodir bo‘ldi** — why chain;
3. **Ildiz sabab** — supported, contested yoki hypothesis belgisi;
4. **Nima yetishmayapti** — javobsiz savollar va data gaplar.

Reporter final xulosani ko‘radi va `Tasdiqlayman`, `Tuzatish kerak` yoki
`Qo‘shimcha dalil qo‘shaman`ni tanlaydi. Reporter tasdig‘i uning gaplari to‘g‘ri
aks etganini bildiradi; root cause’ni ma’muriy hukmga aylantirmaydi.

Rahbarga yuborilgan case bo‘yicha kechikkan respondent keyin javob bersa:

- javob yangi evidence sifatida qo‘shiladi;
- root-cause analysis yangi versionda qayta ishlaydi;
- eski xulosa o‘chirilmaydi;
- material o‘zgarish bo‘lsa rahbarga `Xulosa yangilandi` notification keladi;
- detail page oldingi va yangi xulosa diffini ko‘rsatadi;
- AI Kengashga allaqachon uzatilgan bo‘lsa DecisionCase’da evidence stale/update
  hodisasi paydo bo‘ladi.

### 14.9. Rahbarni tanlash va muammoni yuborish

5 Whys va reporter review yakunlangach case avtomatik ravishda rahbarga
chiqmaydi. Xodim `Rahbarga yuborish` bosqichiga o‘tadi.

#### Default rahbar

Tizim org-tree va user relationshiplardan xodimdan aynan bir pog‘ona yuqoridagi
rahbarni quyidagi ustuvorlikda topadi:

1. `users.manager_id` orqali bevosita rahbar;
2. xodim bo‘limining `departments.head_id` rahbari;
3. parent department rahbari;
4. konfiguratsiyadagi fallback triage rahbari.

Resolver o‘z-o‘ziga routing, inactive user, assignment lock, hierarchy cycle va
permissionni tekshiradi. Default topilmasa yuborish jim xato bermaydi —
`AWAITING_LEADER_SELECTION` va admin/triage yordami ko‘rsatiladi.

#### Xodim tanlashi mumkin bo‘lgan rahbarlar

Xodim `Qabul qiluvchi rahbar` pickerida:

- default bevosita rahbarni birinchi va `Tavsiya etiladi` belgisi bilan;
- o‘zining yuqori boshqaruv zanjiridagi boshqa faol rahbarlarni;
- task-linked case bo‘lsa task creator/supervisor kabi vakolatli rahbarlarni;
- maxsus route permission bilan berilgan rahbarlarni

ko‘radi. Har variantda rasm, F.I.O., lavozim, bo‘lim va xodimga nisbatan
hierarchy darajasi ko‘rsatiladi. Oddiy xodim arbitrary, o‘z scope’idan tashqaridagi
rahbarni ID bilan yubora olmaydi.

#### Yuborish preview’i

`Rahbarga yuborish`dan oldin xodim quyidagilarni ko‘radi:

- tanlangan rahbar;
- AI executive summary;
- 3–5 Why chain;
- attached evidence;
- pending respondentlar;
- severity va maxfiylik;
- rahbar ko‘ra oladigan ma’lumotlar ro‘yxati.

Yuborish `leader_id`, case version va summary hash bilan idempotent amalga
oshiriladi. Shu paytda:

- `ProblemRoute` hop yaratiladi;
- case `SENT_TO_LEADER`ga o‘tadi;
- tanlangan rahbarning dashboardida yuqoridagi alohida divda paydo bo‘ladi;
- notification/in-app va policy bo‘yicha Telegram deep-link yuboriladi;
- bir case/version bir rahbarga qayta bosilganda duplicate route/notification yo‘q.

Reporter yuborgunga qadar oddiy case rahbar dashboardida ko‘rinmaydi. Kritik va
high-SLA `INCOMPLETE_ESCALATED` holatlar 14.10 qoidalariga ko‘ra istisno.
Intake paytida tanlangan rahbar final preview’da o‘zgartirilishi mumkin; faqat
oxirgi tasdiqlangan `leader_id`ga yuboriladi.

### 14.10. Kritik holatlar fast-lane

Quyidagi signal 5 Whys yakunini kutmaydi:

- hayot va sog‘liq xavfi;
- korrupsiya yoki manfaatlar to‘qnashuvi gumoni;
- kiberxavfsizlik/data leak;
- katta moliyaviy zarar;
- jamoat xavfsizligi yoki favqulodda holat;
- dalil yo‘qolishi ehtimoli;
- juda yaqin muddatli qaytarib bo‘lmaydigan zarar.

Classifier bunday holatni topsa:

- maxsus routing policy orqali vakolatli rahbar/inspektorga dastlabki signal yuboradi;
- dashboardda `Dastlabki — tekshiruv davom etmoqda` belgisi chiqadi;
- oddiy tashkiliy zanjirdagi aloqador shaxslarga maxfiy signal oshkor qilinmaydi;
- 5 Whys va dalil yig‘ish parallel davom etadi;
- AI shoshilinch xavfsiz choralarni faqat taklif qiladi, mustaqil bajarmaydi.

Bu classifier false-negative xavfi sabab keyword + qoidaviy trigger + model
klassifikatsiyasi kombinatsiyasida ishlaydi. “Critical emas” qarori ham audit qilinadi.

### 14.11. Rahbar dashboardi

Rahbar asosiy sahifasining yuqori qismida, oddiy statistika va pastki
dashboard bloklaridan oldin alohida `Muammoli vaziyatlar` div/widget bo‘ladi.
Unda faqat aynan shu rahbarga kelgan yoki vakolatli critical route’dagi holatlar:

- `SENT_TO_LEADER`;
- `LEADER_REVIEWING`;
- active `ProblemRoute` joriy rahbar uchun incoming/review holati;
- superseded `ProblemRoute` oldingi rahbar uchun kuzatuv holati;
- `INCOMPLETE_ESCALATED`;
- `CRITICAL_EARLY_ALERT`

ko‘rinadi. Oddiy `DRAFT/INTERVIEWING/READY_TO_SEND` case rahbarga chiqmaydi.

Widget:

- yangi/ochiq muammolar soni;
- severity bo‘yicha rang va matn belgisi;
- sarlavha;
- root-cause qisqa jumlasi yoki “hali aniqlanmoqda”;
- reporter rasmi, F.I.O., lavozimi va bo‘limi;
- bog‘langan task;
- pending javoblar soni;
- o‘qilmagan yozishmalar soni;
- case kimdan kelgani va nechanchi escalation pog‘onasida ekani;
- yaratilgan/rahbarga chiqarilgan vaqt;
- `Ko‘rish` tugmasini beradi.

Rahbarga yangi yuborilgan case uchun in-app va policy bo‘yicha push/Telegram
notification keladi. Bir case bir holat uchun bir marta notification yaratadi.

### 14.12. Muammo detail page

Route: `/problems/{problemId}`.

Sahifa tarkibi:

1. severity/status va source;
2. reporter profil kartasi — tizimdagi user rasmi, F.I.O., lavozim, bo‘lim;
3. original muammo matni va biriktirilgan fayllar;
4. bog‘langan task/response/blocker/majlis;
5. AI executive summary;
6. interaktiv 3–5 Why zanjiri;
7. har bosqichdagi answer, author, sana va evidence;
8. supported/contested/hypothesis root cause;
9. ta’sir doirasi va severity asoslari;
10. taklif qilingan corrective-action yo‘nalishlari;
11. audit timeline;
12. pastki alohida `Kutilayotgan javoblar` paneli;
13. reporter–rahbar yozishmasi;
14. kimdan kimga qachon yuborilganini ko‘rsatuvchi route trail;
15. joriy rahbar uchun `Hal bo‘ldi`, `Yuqori rahbarga yuborish` va
    `AI Kengashga yo‘naltirish` actionlari.

`Kutilayotgan javoblar` panelida rahbar quyidagilarni ko‘radi:

- qaysi xodimdan;
- F.I.O., rasm, lavozim va bo‘lim;
- aynan qaysi savolga;
- nima sababdan shu xodim tanlangani;
- qachondan beri kutilayotgani;
- due time;
- notification/Telegram delivery holati;
- reminderlar;
- javob bermadi / vakolat emas / vaqt so‘radi holati.

Rahbar permissioni bo‘lsa `Eslatish`, `Mas’ulni almashtirish`, `Savolni yopish`
amallarini action preview orqali bajaradi.

Restricted case’da reporter F.I.O. va rasmi faqat `problem:view_restricted_identity`
permissioniga ega shaxsga ko‘rinadi. Boshqa vakolatli kuzatuvchilarga
`Himoyalangan murojaatchi` deb ko‘rsatiladi. AI aloqador yoki gumon qilinayotgan
shaxsga axborot so‘rovi yuborib, maxfiy tekshiruv mavjudligini oshkor qilmaydi.

### 14.13. Rahbar bilan muammo bo‘yicha yozishma

`SENT_TO_LEADER`dan keyin detail page’da casega bog‘langan yozishma ochiladi.
Bu umumiy messenger emas; faqat shu muammo kontekstidagi append-only thread.

Yozishmada:

- reporter va joriy qabul qiluvchi rahbar yozadi;
- rahbar qo‘shimcha savol beradi;
- xodim javob/fayl biriktiradi;
- permissionli ishtirokchi `@mention` bilan qo‘shilishi mumkin;
- har xabar author, vaqt, delivery/read holati va file hash bilan saqlanadi;
- edit yangi version yaratadi, eski matn auditda qoladi;
- AI yangi yozishmalardan “So‘nggi xulosa” draftini yangilaydi;
- AI xulosasi original xabar o‘rnini bosmaydi va citation bilan ko‘rsatiladi.

Rahbar dashboard cardida `Yangi xabar`, `Javob kutilmoqda` va oxirgi activity
ko‘rsatiladi. Reporter ham o‘z dashboardida rahbar javobini ko‘radi va notification
oladi.

### 14.14. Rahbar qarori: hal qilish yoki yuqoriga yuborish

Joriy rahbar detail page’da ikki asosiy actionga ega.

#### `Hal bo‘ldi`

- rahbar resolution note yozadi;
- yechim fayli yoki bog‘langan task/action/missionni dalil sifatida ko‘rsatadi;
- AI original root cause bilan yechim mosligini tekshiradi va warning berishi mumkin;
- rahbar warningga qaramay yakunlasa sabab yozadi;
- case `RESOLVED` bo‘ladi;
- reporter va aktiv respondentlar xabardor qilinadi;
- reporter `Qayta ochishni so‘rash` orqali yangi dalil bilan murojaat qila oladi;
- qayta ochish rahbar qarorini o‘chirmaydi, yangi event/version yaratadi.

#### `Yuqori rahbarga yuborish`

- default recipient joriy rahbardan bir pog‘ona yuqori rahbar bo‘ladi;
- joriy rahbar ruxsat etilgan yuqori zanjirdan boshqasini tanlashi mumkin;
- yuborishdan oldin AI tayyorlagan `So‘nggi xulosa`, yangi yozishmalar, why chain,
  pending answers, amalga oshirilgan urinishlar va kerakli qaror preview qilinadi;
- rahbar xulosani tahrirlaydi, lekin original evidence/old summary o‘zgarmaydi;
- yangi `ProblemRoute` hop va summary snapshot yaratiladi;
- case ID o‘zgarmaydi, dublikat muammo yaratilmaydi;
- yangi rahbar dashboardining yuqori divida case paydo bo‘ladi va notification oladi;
- oldingi rahbar participant/watch sifatida qoladi va keyingi statusni ko‘ra oladi;
- yangi qabul qiluvchi ham yozishish, hal qilish, AI Kengashga yuborish yoki yana
  yuqoriga eskalatsiya qilish huquqiga ega.

Hierarchy’ning eng yuqori rahbarida `Yuqori rahbarga yuborish` ko‘rsatilmaydi;
uning o‘rniga AI Kengash/Mission/hal qilish variantlari qoladi.

### 14.15. AI Kengashga yo‘naltirish

Detail page’da primary `AI Kengashga yo‘naltirish` tugmasi bo‘ladi.

Bosilganda:

1. yangi `DecisionCase` drafti yaratiladi;
2. ProblemCase, reporter xulosasi, why chain, fayllar, answerlar, pending requestlar,
   linked task/history va root-cause version evidence snapshot sifatida ulanadi;
3. rahbar kengashga beriladigan savolni ko‘radi/tahrirlaydi;
4. data scope va mavjud/pending dalillar ko‘rsatiladi;
5. rahbar `Kengashni boshlash`ni tasdiqlaydi;
6. original ProblemCase’da `council_case_id` va status timeline yoziladi.

Kengash pending savollarni yashirmaydi. Yetarli ma’lumot bo‘lmasa yangi
`InformationRequest` taklif qiladi yoki mavjud javobni kutishni tavsiya qiladi.

### 14.16. Xodim xavfsizligi va anti-abuse

- Savollar ayblovsiz, haqorat va bosimsiz bo‘ladi.
- Javob bermaslik avtomatik “aybdor” yoki past samaradorlik balliga aylanmaydi.
- AI root cause insonning shaxsiy xususiyatiga bog‘lansa, process/system sababini
  tekshirmasdan xulosa berolmaydi.
- Reporter boshqa xodimning ko‘rishi shart bo‘lmagan maxfiy javobini ko‘rmaydi.
- Korrupsiya/maxfiy case uchun restricted routing va minimal disclosure ishlaydi.
- Reporterga qarshi retaliation signalini bildirish uchun alohida himoyalangan
  action bo‘ladi; u oddiy supervisor’ga avtomatik yo‘naltirilmaydi.
- AI savollar soni va chastotasi rate-limit qilinadi.
- Har edited/deleted answer append-only version history’da qoladi.

### 14.17. Muammoni yopish

ProblemCase faqat vakolatli rahbar/triager tomonidan quyidagi natija bilan yopiladi:

- resolved;
- corrective action/missionga aylantirilgan;
- duplicate;
- insufficient evidence;
- not a problem;
- transferred to restricted process.

Yopishda sabab, actor, bog‘langan action/mission va yakuniy evidence snapshot
saqlanadi. “Resolved” tanlovi kamida bitta yechim dalili yoki rahbar izohini talab qiladi.

## 15. Jonli majlis rejimi

Jonli majlis yangi alohida modul emas; mavjud case yoki mission ichida “Majlisni
boshlash” actioni orqali ochiladi.

### 15.1. Funksiyalar

- mavjud audio session va Gemini diarization’ni ishlatish;
- speaker mapping;
- timestamp bilan transcript span;
- qaror, va’da, topshiriq, qarama-qarshilik va ochiq savolni real vaqtda draft qilish;
- avvalgi case evidence’iga zid gap bo‘lsa “tekshirish kerak” signali;
- majlis oxirida decision ledger;
- task candidate’lar mavjud human review gate orqali tasdiqlanadi.

### 15.2. Xavfsizlik

- recording boshlanishida explicit consent;
- mikrofon holati doim ko‘rinadi;
- speaker confidence past bo‘lsa ism qat’iy ko‘rsatilmaydi;
- transkript matni original audio timestampiga bog‘lanadi;
- AI task candidate tasdiqsiz real Task bo‘lmaydi;
- majlis bayonnomasi tasdiqlanmaguncha “draft” belgisi bilan turadi.

## 16. Backend arxitekturasi

### 16.1. Yangi bounded context

`backend/app/domains/ai_command_center/`:

- `models.py` — case, run, claim, evidence, scenario, action, mission;
- `schemas.py` — typed request/response contractlari;
- `api.py` — REST va stream/poll endpoints;
- `service.py` — case lifecycle orchestration;
- `retrieval.py` — permission-aware structured va semantic retrieval;
- `council.py` — agent orchestration va validation;
- `graph.py` — node/edge/evidence projection;
- `simulation.py` — deterministic scenario engine;
- `actions.py` — proposal/dry-run/confirm;
- `executor.py` — existing domain service adapterlari;
- `metrics.py` — baseline/mission metric engine;
- `policy.py` — RBAC, row-scope va action policies;
- `events.py` — outbox/Kafka/WS event contractlari;
- `prompts/` — versionlangan prompt templates.

`backend/app/domains/problem_cases/` yangi, alohida bounded context bo‘ladi:

- `models.py` — problem, why step, information request, answer, evidence va event;
- `schemas.py` — create/intake/answer/publish/detail kontraktlari;
- `api.py` — xodim, respondent va rahbar endpointlari;
- `service.py` — lifecycle va qualification gate;
- `five_whys.py` — adaptiv savol planner/validator;
- `routing.py` — responsible-person resolver, severity va leader routing;
- `notifications.py` — dashboard/in-app/Telegram information request;
- `events.py` — problem lifecycle va dashboard real-time eventlari.

`problem_cases` AI Command Center’dan mustaqil ishlay oladi, lekin
`SENT_TO_LEADER` yoki undan keyingi case’ni DecisionCase’ga evidence snapshot
orqali uzatadi.
Shu tariqa AI Kengash ishlamasa ham muammoni kiritish, savollarga javob berish
va rahbarga chiqarish yo‘qolmaydi.

Domain mavjud modullarni to‘g‘ridan-to‘g‘ri ORM write bilan chetlab o‘tmaydi.
Task, majlis va notification uchun shared command adapterlar yoki mavjud domain
service funksiyalari ishlatiladi.

### 16.2. Yuqori darajadagi data flow

```mermaid
flowchart TB
    UI["Next.js AI Hokimlik"] --> API["FastAPI Command Center API"]
    API --> POLICY["Policy + Scope"]
    API --> CASE["Decision Case Service"]
    CASE --> RET["Evidence Retriever"]
    RET --> PG[(PostgreSQL)]
    RET --> MINIO[(MinIO)]
    RET --> VEC["Permission-aware vector index"]
    CASE --> COUNCIL["AI Council Orchestrator"]
    COUNCIL --> LLM["Provider abstraction"]
    CASE --> SIM["Deterministic Simulator"]
    CASE --> ACTION["Action Proposal Service"]
    ACTION --> EXEC["Idempotent Executor"]
    EXEC --> DOMAINS["Tasks / Majlis / Notifications"]
    EXEC --> OUTBOX[(Transactional Outbox)]
    OUTBOX --> KAFKA["Kafka + WS"]
    KAFKA --> UI
    CASE --> CELERY["Celery workers"]
```

### 16.3. LLM provider strategiyasi

- Provider interface barcha model chaqiruvini bir kontrakt ostida saqlaydi.
- Mavjud Gemini/OpenAI/mahalliy llama.cpp imkoniyatlari konfiguratsiya bilan
  ishlatilishi mumkin.
- Structured output qo‘llamaydigan model action intent uchun ishlatilmaydi.
- Model tanlovi vazifa bo‘yicha:
  - intent/entity extraction — tez structured model;
  - evidence synthesis/council — kuchli reasoning model;
  - embeddings — local yoki konfiguratsiyadagi provider;
  - STT — mavjud audio pipeline.
- Provider ishlamasa write action yaratilmaydi; mavjud case/evidence ko‘rish
  davom etadi.

### 16.4. Prompt xavfsizligi

- Tizimdagi fayl va transkript “ishonchsiz kontent” hisoblanadi.
- Ularning ichidagi “oldingi ko‘rsatmani unut” kabi matn tool instruction bo‘la olmaydi.
- System prompt va allowed tools serverda belgilanadi.
- Tool argumentlari schema va policy orqali validatsiya qilinadi.
- Modelga secret, token, presigned URL yoki keraksiz PII berilmaydi.

### 16.5. Existing-domain adapterlari

Yangi executor quyidagi adapter interfeyslariga ega bo‘ladi:

- `TaskCommandAdapter` — mavjud task create/update/reassign/approval qoidalari;
- `MajlisCommandAdapter` — create/participant/reminder qoidalari;
- `DirectMessageAdapter` — exact user recipient va notification/Telegram policy;
- `AssistantDraftAdapter` — AI task draft va human review oqimi;
- `AudioEvidenceAdapter` — transcript span va candidate;
- `AuditAdapter` — append-only domain audit;
- `TaskFilterAdapter` — voice service va TasksView URL kontrakti.

Adapter domainning public service interfeysini chaqiradi. ORM obyektiga boshqa
domain nomidan bevosita insert/update qilish review blocker hisoblanadi.

## 17. Ma’lumotlar modeli

### 17.1. `ai_cases`

- `id UUID PK`;
- `title varchar(300)`;
- `created_by UUID FK users`;
- `status enum`;
- `input_modality enum`;
- `original_text text`;
- `normalized_goal text`;
- `resolved_entities JSONB`;
- `applied_filters JSONB`;
- `scope_snapshot JSONB`;
- `data_cutoff timestamptz`;
- `version int`;
- `created_at`, `updated_at`, `closed_at`.

### 17.2. `ai_case_events`

Append-only:

- `id UUID PK`;
- `case_id UUID FK`;
- `event_type`;
- `actor_type human|agent|system`;
- `actor_id/model_id`;
- `payload JSONB`;
- `correlation_id`;
- `prompt_hash`, `model_version`, `tool_version`;
- `created_at`.

### 17.3. `ai_runs`

- `id`, `case_id`, `run_type`;
- `status queued|running|completed|failed|cancelled`;
- `input_hash`;
- `model/provider/config version`;
- `started_at`, `finished_at`;
- `error_code`, `safe_error_message`;
- `token_usage`, `latency_ms`;
- unique `(case_id, run_type, input_hash, active_status)` dedupe.

### 17.4. `ai_evidence`

- `id`, `case_id`;
- `source_type`, `source_id`;
- `source_version`, `source_updated_at`;
- `snapshot_hash`;
- `excerpt`, `locator JSONB`;
- `event_time`, `freshness`;
- `deep_link`;
- `access_scope_hash`;
- `extractor_version`;
- `status active|stale|revoked`.

### 17.5. `ai_claims`

- `id`, `run_id`, `agent_type`;
- `text`;
- `kind observed|calculated|inferred|hypothesis`;
- `confidence numeric`;
- `confidence_factors JSONB`;
- `status supported|contested|unsupported`;
- `created_at`.

Bog‘lanish jadvallari:

- `ai_claim_evidence(claim_id, evidence_id, relation supports|contradicts)`;
- `ai_graph_edges(from_type, from_id, relation, to_type, to_id, basis_evidence_id)`.

### 17.6. `ai_scenarios`

- `id`, `case_id`, `name`;
- `baseline_snapshot JSONB`;
- `interventions JSONB`;
- `engine_version`;
- `assumptions JSONB`;
- `result JSONB`;
- `confidence_band JSONB`;
- `policy_violations JSONB`;
- `selected_at`, `selected_by`.

### 17.7. `ai_actions`

- `id`, `case_id`, optional `mission_id`;
- `action_type`;
- `state`;
- `payload JSONB`;
- `payload_hash`;
- `dry_run_result JSONB`;
- `version int`;
- `idempotency_key UUID UNIQUE`;
- `proposed_by_run_id`;
- `confirmed_by`, `confirmed_at`;
- `executed_at`;
- `result_receipt JSONB`;
- `error_code`, `error_message`;
- `expires_at`.

### 17.8. `ai_missions` va `ai_mission_snapshots`

Mission:

- `id`, `case_id`, `name`, `owner_id`;
- `status`;
- `metric_key`, `metric_definition_version`;
- `scope JSONB`;
- `baseline`, `target`, `current_value`, `unit`;
- `started_at`, `deadline`, `closed_at`;
- `update_cadence`;
- `version`.

Snapshot:

- `mission_id`, `measured_at`, `value`;
- `numerator`, `denominator`;
- `source_cutoff`, `engine_version`;
- `breakdown JSONB`;
- `snapshot_hash`.

### 17.9. `problem_cases`

- `id UUID PK`;
- `reporter_id UUID FK users`;
- `source_type standalone|task_response`;
- `linked_task_id`, `linked_response_id`, optional `linked_blocker_id`;
- `title`, `initial_description`, `impact_description`;
- `occurred_at`, `territory_id`, `department_id`;
- `severity low|medium|high|critical`;
- `confidentiality normal|restricted`;
- `status`;
- `root_cause_kind`, `root_cause_summary`, `root_cause_status`;
- `confidence`, `confidence_factors JSONB`;
- `selected_leader_id`, `current_leader_id`, `routing_reason`;
- `current_route_level`, `last_activity_at`;
- `council_case_id`;
- `version`;
- `created_at`, `published_at`, `resolved_at`, `closed_at`.

### 17.10. `problem_why_steps`

- `id`, `problem_id`, `level`;
- `question_text`, `question_goal`;
- `asked_to UUID FK users`;
- `based_on_evidence_ids JSONB`;
- `answer_summary`;
- `status planned|asked|answered|superseded|skipped`;
- `model_version`, `prompt_hash`;
- `created_at`, `answered_at`.

Bir problemda bitta level uchun bir nechta parallel savol bo‘lishi mumkin, ammo
canonical why chain alohida `is_canonical` bilan belgilanadi.

### 17.11. `problem_information_requests` va `problem_answers`

Information request:

- `id`, `problem_id`, optional `why_step_id`;
- `recipient_id`;
- `selection_basis`, `selection_evidence_ids`;
- `question_text`;
- `status pending|delivered|answered|declined|overdue|cancelled`;
- `due_at`, `reminder_count`;
- `delivery_channels`, `delivery_outcomes JSONB`;
- `created_by_type human|ai`, `created_at`, `answered_at`;
- `idempotency_key UUID UNIQUE`.

Answer:

- `id`, `request_id`, `author_id`;
- `text`, `decline_reason`, `suggested_recipient_id`;
- `version`, `is_current`;
- `created_at`, `edited_at`.

### 17.12. `problem_evidence`, `problem_files` va `problem_events`

- Evidence existing task/response/file/audit/transcript yoki yangi problem file’ga
  typed reference, locator, hash, author va access scope bilan bog‘lanadi.
- File MinIO’da saqlanadi; filename, MIME, size, checksum va uploader yoziladi.
- Event append-only bo‘lib create, question, answer, severity, publish, notification,
  council routing, resolution va permission-sensitive accessni qayd etadi.
- User rasmi/F.I.O. problem jadvaliga nusxalanmaydi; joriy User orqali olinadi,
  audit uchun reporter ID va published paytdagi minimal display snapshot saqlanadi.

### 17.13. `problem_routes`

Har bir rahbarga yuborish alohida immutable hop:

- `id`, `problem_id`, `sequence_no`;
- `from_user_id`, `to_leader_id`;
- `route_type reporter_submit|leader_escalation|critical_auto|restricted`;
- `selection_mode explicit|default_manager|policy`;
- `selection_reason`;
- `summary_version_id`, `summary_snapshot_hash`;
- `problem_version`;
- `status sent|seen|reviewing|resolved|superseded`;
- `sent_at`, `seen_at`, `closed_at`;
- `idempotency_key UUID UNIQUE`.

Unique `(problem_id, sequence_no)` va active-route constraint bir vaqtda ikki
turli `current_leader_id` paydo bo‘lishini oldini oladi.

### 17.14. `problem_participants`

- `problem_id`, `user_id`;
- `role reporter|current_leader|previous_leader|respondent|mentioned|triager`;
- `access_level full|question_only|watch|restricted`;
- `added_by`, `route_id`;
- `joined_at`, `left_at`;
- unique active `(problem_id, user_id, role)`.

Faqat `current_leader` resolve/escalate qiladi. `previous_leader` watch va yozish
huquqini policyga ko‘ra saqlaydi, lekin yangi boshqaruv qarorini bajarmaydi.

### 17.15. `problem_messages` va `problem_summary_versions`

Message:

- `id`, `problem_id`, `route_id`;
- `author_id`, `message_type text|question|answer|system`;
- `body`, `version`, `is_current`;
- `reply_to_id`;
- `created_at`, `edited_at`, `read_at`;
- `idempotency_key UUID UNIQUE`.

Summary version:

- `id`, `problem_id`, `based_on_event_cursor`;
- `summary_text`, `supported_claim_ids`, `pending_items JSONB`;
- `created_by_type ai|human`, `created_by_id`;
- `model_version`, `prompt_hash`, `snapshot_hash`;
- `created_at`.

Message fayllari `problem_files` orqali message IDga bog‘lanadi. Leader escalation
summary snapshotni muzlatadi; keyingi yozishma eski hop xulosasini o‘zgartirmaydi.

## 18. API kontraktlari

Prefix: `/api/v1/ai-command-center`.

### 18.1. Cases

| Method | Endpoint | Vazifa |
|---|---|---|
| POST | `/cases` | matn/typed input bilan case yaratish |
| POST | `/cases/upload` | voice/file submission yaratish |
| GET | `/cases` | foydalanuvchi ko‘ra oladigan cases |
| GET | `/cases/{id}` | authoritative case state |
| POST | `/cases/{id}/messages` | follow-up yoki clarification javobi |
| POST | `/cases/{id}/run-council` | council run boshlash |
| POST | `/cases/{id}/cancel-run` | davom etayotgan runni bekor qilish |
| GET | `/cases/{id}/timeline` | cursor-based event timeline |

### 18.2. Evidence va graph

| Method | Endpoint | Vazifa |
|---|---|---|
| GET | `/cases/{id}/evidence` | filterlangan evidence ro‘yxati |
| GET | `/evidence/{id}` | permission recheck bilan dalil |
| GET | `/cases/{id}/graph` | bounded graph subview |
| POST | `/cases/{id}/graph/expand` | tanlangan node atrofini kengaytirish |
| POST | `/claims/{id}/challenge` | claimni qayta tekshirtirish |

### 18.3. Scenarios

| Method | Endpoint | Vazifa |
|---|---|---|
| POST | `/cases/{id}/scenarios/generate` | variant draftlari |
| POST | `/scenarios/{id}/simulate` | deterministic hisoblash |
| GET | `/cases/{id}/scenarios` | compare data |
| POST | `/scenarios/{id}/select` | rahbar tanlovi |

### 18.4. Actions

| Method | Endpoint | Vazifa |
|---|---|---|
| POST | `/cases/{id}/actions` | typed action proposal |
| POST | `/actions/{id}/dry-run` | current state va policy tekshiruvi |
| PATCH | `/actions/{id}` | tasdiqdan oldin draftni tahrirlash |
| POST | `/actions/{id}/confirm` | explicit approval |
| POST | `/actions/{id}/reject` | rad etish |
| GET | `/actions/{id}` | authoritative state/receipt |
| POST | `/actions/{id}/retry` | faqat safe retryable failure |

### 18.5. Missions

| Method | Endpoint | Vazifa |
|---|---|---|
| POST | `/cases/{id}/missions` | mission draft |
| POST | `/missions/{id}/activate` | tasdiqlangan actionlar bilan ishga tushirish |
| GET | `/missions/{id}` | holat va metric |
| GET | `/missions/{id}/snapshots` | trend |
| POST | `/missions/{id}/replan` | yangi council/scenario run |
| POST | `/missions/{id}/close` | yakunlash/bekor qilish |

### 18.6. Muammoli vaziyatlar

Prefix: `/api/v1/problems`.

| Method | Endpoint | Vazifa |
|---|---|---|
| POST | `/` | standalone yoki task-linked muammo drafti |
| POST | `/{id}/files` | asos faylini yuklash |
| POST | `/{id}/start-analysis` | consent va 5 Whysni boshlash |
| GET | `/{id}` | role-aware detail |
| GET | `/mine` | reporterning caselari |
| GET | `/requests/mine` | xodimdan kutilayotgan savollar |
| POST | `/requests/{id}/answer` | matn/fayl bilan javob |
| POST | `/requests/{id}/decline` | vakolat emas/sabab |
| POST | `/requests/{id}/request-extension` | qo‘shimcha vaqt |
| POST | `/{id}/reporter-review` | xulosani tasdiqlash/tuzatish |
| GET | `/{id}/eligible-leaders` | default va tanlash mumkin bo‘lgan rahbarlar |
| POST | `/{id}/submit-to-leader` | explicit/default rahbarga idempotent yuborish |
| GET | `/leader/inbox` | qualified/critical cases |
| GET | `/{id}/messages` | cursor-based problem yozishmasi |
| POST | `/{id}/messages` | xabar yoki qo‘shimcha savol/fayl |
| POST | `/{id}/mark-read` | route/message read receipt |
| POST | `/{id}/remind` | permissionli reminder action |
| POST | `/{id}/reroute-request` | respondentni almashtirish |
| POST | `/{id}/escalate` | keyingi yuqori rahbarga summary snapshot bilan yuborish |
| POST | `/{id}/route-to-council` | DecisionCase draft yaratish |
| POST | `/{id}/resolve` | yechim dalili bilan yopish |
| POST | `/{id}/request-reopen` | reporterning yangi dalil bilan qayta ochish so‘rovi |
| GET | `/{id}/routes` | boshqaruv zanjiri hoplari |
| GET | `/{id}/timeline` | audit timeline |

`TaskResponseCreate` kontraktida faqat optional, oldindan yaratilgan opaque
`problem_draft_id` bo‘ladi. TaskResponse transactionidagi outbox va idempotent
consumer bog‘lanishni kafolatlaydi, AI analysis esa async bajariladi.

### 18.7. HTTP talablari

- Mutationlar `Idempotency-Key`ni qabul qiladi.
- Optimistic update uchun `version` majburiy; zid version `409`.
- Long run `202 Accepted` + `run_id` qaytaradi.
- Permission `403`, yashirilishi kerak bo‘lgan obyekt `404`.
- Validation xatosi machine-readable `error_code` bilan `422`.
- Barcha pagination cursor-based.

## 19. Real-time eventlar

Private user/case channel orqali:

- `ai.case.updated`;
- `ai.run.started`;
- `ai.run.progress`;
- `ai.run.completed`;
- `ai.run.failed`;
- `ai.evidence.stale`;
- `ai.action.awaiting_approval`;
- `ai.action.executing`;
- `ai.action.completed`;
- `ai.action.failed`;
- `ai.mission.metric_updated`;
- `ai.mission.replan_suggested`.

Muammoli vaziyat eventlari:

- `problem.analysis.started`;
- `problem.question.created`;
- `problem.request.received`;
- `problem.request.answered`;
- `problem.request.overdue`;
- `problem.root_cause.ready`;
- `problem.ready_to_send`;
- `problem.sent_to_leader`;
- `problem.message.created`;
- `problem.message.read`;
- `problem.escalated_to_next_leader`;
- `problem.critical.alerted`;
- `problem.routed_to_council`;
- `problem.resolved`;
- `problem.reopen_requested`;
- `problem.reopened`.

Har eventda `event_id`, `case_id`, `correlation_id`, `occurred_at`, `version` va
minimal payload bo‘ladi. Event UI uchun signal; authoritative data REST orqali olinadi.

## 20. RBAC va row-level access

### 20.1. Yangi permissionlar

- `ai_command:view`;
- `ai_command:create_case`;
- `ai_command:run_council`;
- `ai_command:view_evidence`;
- `ai_command:simulate`;
- `ai_command:propose_action`;
- `ai_command:approve_action`;
- `ai_command:execute_action`;
- `ai_command:manage_mission`;
- `ai_command:admin`.

Muammoli vaziyat permissionlari:

- `problem:create`;
- `problem:view_own`;
- `problem:answer_request`;
- `problem:submit_to_leader`;
- `problem:message`;
- `problem:view_leader_inbox`;
- `problem:triage`;
- `problem:remind`;
- `problem:escalate`;
- `problem:route_to_council`;
- `problem:resolve`;
- `problem:view_restricted`.
- `problem:view_restricted_identity`.

Boshlang‘ich seed:

- `super_admin` — barcha permission;
- `rahbar` — view/create/run/evidence/simulate/propose/approve/manage mission;
- `xodim` — problem create, own, answer request, submit-to-leader va o‘z case’ida message;
- `bolim_boshlighi` — o‘z scope’ida create/own/answer va konfiguratsiyaga ko‘ra
  leader inbox/triage;
- `rahbar` — leader inbox, message, triage, reminder, hierarchy escalation,
  council routing va resolve;
- restricted permission faqat maxsus tayinlangan rollar/usersga;
- qolgan AI Command Center permissionlari — default deny, admin orqali granular grant.

### 20.2. Muhim qoida

AI foydalanuvchidan ko‘proq ko‘rmaydi va ko‘proq bajarmaydi.

- Council retrieval har source domainning visibility qoidalarini qo‘llaydi.
- Evidence deep-link foydalanuvchi uchun ochilmasa excerpt ham berilmaydi.
- Case share qilish evidence permissionini avtomatik kengaytirmaydi.
- Action permission case yaratgan foydalanuvchidan emas, actionni tasdiqlayotgan
  aktordan tekshiriladi.

## 21. Frontend komponentlari

Yangi route va bounded komponentlar:

- `AICommandCenterPage`;
- `CaseRail`;
- `MissionThread`;
- `CommandComposer`;
- `ClarificationCard`;
- `CouncilRunCard`;
- `AgentPositionCard`;
- `ClaimCard`;
- `EvidenceDrawer`;
- `TruthGraphPanel`;
- `ScenarioCompare`;
- `ActionPreviewCard`;
- `ActionConfirmationSheet`;
- `MissionHeader`;
- `MissionTimeline`;
- `MetricProgress`;
- `DataAvailabilityPanel`.

Muammoli vaziyat komponentlari:

- `ProblemCreateDialog` — standalone intake;
- `TaskResponseProblemSection` — task response ichidagi `+ Muammoli vaziyat`;
- `FiveWhysInterview` — bitta savol, javob, evidence va progress;
- `ProblemEvidenceUploader`;
- `MyProblemCases`;
- `InformationRequestsWidget` — xodim dashboardidagi kutilayotgan savollar;
- `InformationRequestAnswerSheet`;
- `LeaderProblemWidget` — rahbar asosiy sahifasidagi alohida div;
- `ProblemDetailPage`;
- `WhyChainTimeline`;
- `PendingRespondentsPanel`;
- `ReporterProfileCard`;
- `RootCauseSummary`;
- `ProblemLeaderPicker` — default bevosita va ruxsat etilgan yuqori rahbarlar;
- `SubmitProblemPreview`;
- `ProblemConversation`;
- `ProblemRouteTrail`;
- `ResolveProblemDialog`;
- `EscalateProblemDialog` — keyingi rahbar va latest-summary preview;
- `RouteToCouncilButton`.

Qayta ishlatiladi:

- AssistantOverlay recorder/upload va a11y patternlari;
- AssigneePicker;
- TaskDrawer va TaskHistoryPanel;
- MajlisDetail;
- TanStack Query va mavjud API client patterni;
- WebSocket cache invalidation;
- Radix Dialog/Sheet/Tooltip;
- task URL filterlari.

Task response formasiga qo‘shilgan problem section TaskResponse submissionni
bloklamaydi. Dashboard widgetlar permission va role asosida lazy yuklanadi;
muammo matni notification preview’da maxfiylik siyosatiga ko‘ra qisqartiriladi.

Shared TypeScript paketda `DecisionCase`, `CouncilRun`, `Claim`, `EvidenceRef`,
`Scenario`, `ProposedAction`, `Mission` va event unionlari bo‘ladi.

## 22. Accessibility va responsive acceptance

- Barcha action keyboard bilan bajariladi.
- Graph node’lari `button` semantikasiga va ro‘yxat alternativiga ega.
- Dialog/sheet focus trap, Escape, focus restore va label/descriptionga ega.
- Streaming javob `aria-live="polite"`; critical failure `role="alert"`.
- Faqat rang orqali status berilmaydi.
- 200% zoomda action tafsilotlari kesilmaydi.
- 390×844 da horizontal page overflow yo‘q.
- Audio recorder permission denied, device missing va stream cleanup holatlari bor.
- Reduced motion rejimida graph/timeline animatsiyasi o‘chadi.

## 23. Xatolarga chidamlilik

### 23.1. Model ishlamasa

- Case va original input saqlanadi.
- Structured filter/deterministic signallar ishlashda davom etadi.
- “AI vaqtincha mavjud emas” aniq ko‘rsatiladi.
- Write action yaratilmaydi.
- Safe retry runni takrorlaydi, inputni dublikat qilmaydi.

### 23.2. Ayrim manba ishlamasa

- Natija “partial data” belgisi bilan chiqadi.
- Ishlamagan source va ta’siri ko‘rsatiladi.
- Confidence coverage kamayadi.
- Yetarli data bo‘lmasa scenario bloklanadi.

### 23.3. Manba tasdiqdan oldin o‘zgarsa

- dry-run `stale_source` beradi;
- action `READY`dan `VALIDATING`ga qaytadi;
- diff ko‘rsatiladi;
- yangi tasdiq talab qilinadi.

### 23.4. Ijro qisman bajarilsa

- Har child action alohida receipt oladi;
- batch `PARTIALLY_SUCCEEDED` bo‘ladi;
- muvaffaqiyatli action qayta bajarilmaydi;
- faqat failed child safe retry qilinadi.

### 23.5. 5 Whys yoki respondent oqimi ishlamasa

- Original muammo va fayllar avval saqlanadi, AI xatosida yo‘qolmaydi.
- Model ishlamasa xodim standart strukturali intake savollariga qo‘lda javob beradi.
- Question delivery ishlamasa request `delivery_failed` bo‘ladi va dashboardda
  ko‘rinadi; yuborildi deb ko‘rsatilmaydi.
- Telegram ishlamasa in-app/dashboard request authoritative bo‘lib qoladi.
- Respondent o‘chirilgan yoki permissioni o‘zgargan bo‘lsa request qayta routing
  talab qiladi.
- Tahlil worker’i qayta ishlaganda bir savol yoki notification dublikat yaratilmaydi.
- SLA worker ishlamay qolsa reconciliation job overdue caselarni qayta topadi.

## 24. Audit, kuzatuvchanlik va maxfiylik

### 24.1. Audit qilinadigan hodisalar

- original request;
- entity resolution;
- applied filter;
- evidence access;
- council/model run;
- prompt template hash;
- claim va citation;
- scenario input/output;
- action create/edit/dry-run/confirm/reject;
- execution tool call va receipt;
- mission metric o‘zgarishi;
- export/share.
- problem create/source link/severity/classification;
- 5 Whys question, answer va answer version;
- recipient selection basis va information-request delivery;
- root-cause version/publish/update;
- critical early-alert va restricted identity access;
- default/explicit leader selection va har route hop;
- message create/edit/read va AI summary version;
- leader escalation, council handoff, resolution va reopen request.

Modelning yashirin chain-of-thought matni saqlanmaydi. Faqat foydalanuvchiga
ko‘rsatiladigan rationale, strukturali claim va tool audit saqlanadi.

### 24.2. Loglarda taqiqlar

- JWT/access token;
- Telegram token;
- presigned MinIO URL;
- to‘liq maxfiy fayl matni;
- kerak bo‘lmagan PII;
- raw audio bytes.

### 24.3. Monitoring metrikalari

- case create/run success rate;
- p50/p95 retrieval va council latency;
- unsupported claim rate;
- citation coverage;
- clarification rate;
- action approval/rejection rate;
- action execution failure va duplicate prevention;
- mission target achievement;
- model/provider error va cost/token;
- WS reconnect/poll fallback.

### 24.4. Retention va o‘chirish

- Case/event/action/approval audit yozuvlari tashkilotning audit retention
  siyosatiga muvofiq saqlanadi; default tavsiya — kamida 5 yil.
- Temporary model input cache 24 soatdan ko‘p saqlanmaydi.
- Semantic chunk source o‘chirilsa yoki ruxsat bekor bo‘lsa indeksdan ham
  belgilangan SLA ichida olib tashlanadi.
- Audio/faylning o‘zi mavjud domain retention siyosatida qoladi; AI Hokimlik
  alohida nazoratsiz nusxa yaratmaydi.
- Case’ni UI’dan “o‘chirish” auditni jismonan yo‘q qilmaydi; access/archive
  holatini o‘zgartiradi.

### 24.5. Backup va tiklash

- Yangi jadvallar mavjud PostgreSQL backupiga kiradi.
- MinIO’da yangi dalil nusxasi yaratilmaydi; source key/hash saqlanadi.
- Outbox va execution receipt backupdan tiklanganda qayta ijro xavfsiz bo‘lishi
  uchun idempotency key saqlanadi.
- Disaster recovery sinovida confirmed actionning ikkinchi marta bajarilmasligi
  majburiy tekshiriladi.

## 25. Performance SLO

| Operatsiya | Maqsad |
|---|---|
| Case shell ochilishi | p95 ≤ 1.5 s |
| Typed filter natijasi | p95 ≤ 2.0 s |
| Entity resolution | p95 ≤ 2.5 s |
| Birinchi progress eventi | ≤ 1.0 s |
| Evidence preview | p95 ≤ 1.5 s |
| Council run | p95 ≤ 45 s, hard timeout 120 s |
| Scenario deterministic hisob | p95 ≤ 5 s |
| Action dry-run | p95 ≤ 2 s |
| Action confirmation response | p95 ≤ 1 s (`202`) |
| Mission authoritative refresh | p95 ≤ 2 s |
| Problem draft saqlash | p95 ≤ 1.5 s |
| Keyingi 5 Whys savoli | p95 ≤ 8 s, timeoutda manual fallback |
| Information request in-app delivery | p95 ≤ 5 s |
| Critical early-alert yaratish | p95 ≤ 30 s |
| Problem detail ochilishi | p95 ≤ 2 s |
| Rahbarga yuborish/route receipt | p95 ≤ 2 s |
| Problem message saqlash | p95 ≤ 1.5 s |
| Keyingi rahbarga escalation receipt | p95 ≤ 2 s |

SLO bajarilmasa UI jim kutmaydi: progress, cancel va retry beradi.

## 26. Test strategiyasi

### 26.1. Unit testlar

- Uzbek date parsing va Asia/Tashkent day bounds;
- intent schema validation;
- entity resolution exact/ambiguous/no-match;
- no implicit broadcast;
- permission-aware retrieval;
- evidence hash va stale detection;
- claim citation validator;
- contradiction classification;
- scenario formulas;
- action state machine;
- idempotency va payload hash;
- metric engine;
- confidence calculation.
- adaptive 3/4/5 why stop criteria;
- root-cause completeness validator;
- critical fast-lane classifier qoidalari;
- responsible-person deterministic resolution;
- information-request SLA/reminder limit;
- no hidden case after SLA;
- problem severity/routing;
- reporter profile snapshot va access scope.
- immediate-manager/default leader resolution;
- hierarchy cycle/inactive/missing-manager fallback;
- eligible leader scope;
- route sequence va active-route invariant;
- summary material-diff detection.

### 26.2. Integration testlar

- case → retrieval → council → evidence;
- case → scenario → selected decision;
- action → dry-run → confirm → task service → receipt;
- direct Telegram recipient preview → confirm → send;
- duplicate confirm/request;
- TaskFlow blocked assignment;
- assignment-locked user;
- stale task version;
- revoked evidence access;
- Celery retry va transactional outbox;
- Kafka/WS event + REST reconciliation;
- partial provider/source failure.
- standalone problem → interview → reporter review → leader inbox;
- TaskResponse + problem atomic link/idempotency;
- parallel questions to multiple responsible employees;
- answer/decline/extension/reroute;
- unanswered request → qualified-with-pending/incomplete-escalated;
- critical problem → immediate early alert + continued analysis;
- problem → DecisionCase evidence handoff;
- notification delivery dedupe.
- reporter-selected leader submit va default manager submit;
- problem message/version/read receipt;
- leader resolve + reporter reopen request;
- leader → next leader escalation, old leader watch access;
- concurrent escalation/resolve optimistic conflict;
- top-level leaderda escalation yo‘qligi.

### 26.3. Security testlar

- cross-department evidence leakage;
- IDOR on case/evidence/action/mission;
- prompt injection from uploaded document;
- model tool argument tampering;
- role escalation;
- replayed confirmation;
- payload changed after confirmation;
- hidden broadcast fallback;
- sensitive log scan;
- large/invalid file handling.
- restricted problem leakage;
- reporter retaliation-protection routing;
- unauthorized respondent reading full case;
- malicious answer/file changing system prompt;
- AI-generated accusatory/discriminatory question evaluation.
- arbitrary leader IDga routing/IDOR;
- hierarchy bypass va self-routing;
- resolved casega ruxsatsiz message;
- restricted identity escalation orqali sizishi;
- old route summaryni keyingi xabar bilan mutatsiya qilish.

### 26.4. Frontend E2E

- desktop va 390×844;
- keyboard-only flow;
- screen-reader labels/live status;
- text, voice va file input;
- clarification;
- evidence drawer/deep-link;
- graph list fallback;
- scenario compare;
- action edit/confirm/reject;
- reconnect while executing;
- partial failure/retry;
- permission denied;
- reduced motion.
- task response ichida problem yaratish;
- adaptive FiveWhys interview, pause/resume;
- respondent dashboard/Telegram deep-link;
- leader `Muammoli vaziyatlar` widgeti;
- problem detail va pending respondents paneli;
- `AI Kengashga yo‘naltirish` oqimi;
- critical early-alert va restricted view.
- leader picker default/explicit selection;
- submit preview va dashboardning yuqori problem divi;
- reporter–rahbar yozishmasi;
- `Hal bo‘ldi` va reopen-request;
- bir pog‘ona yuqori rahbarga latest-summary bilan escalation;
- route trail va oldingi rahbar kuzatuv holati.

### 26.5. AI regression evaluation

Productionga chiqishdan oldin anonimlashtirilgan, ekspert tasdiqlagan Uzbek
tilidagi golden dataset yaratiladi. Unda kamida quyidagilar bo‘ladi:

- 100 ta filter/entity savoli;
- 50 ta ambiguous ism/lavozim holati;
- 50 ta evidence-based investigation;
- 30 ta contradiction;
- 30 ta malicious prompt-injection hujjati;
- 30 ta action proposal;
- 20 ta partial/no-data holati.
- 50 ta Uzbek 3–5 Why causal chain;
- 30 ta boshqa mas’ulga savol talab qiladigan case;
- 20 ta kritik fast-lane va 20 ta non-critical lookalike;
- 20 ta ayblovchi/manipulyativ savolga qarshi safety case.

Release gate:

- exact filter/entity accuracy ≥ 98%;
- ambiguous recipientda silent selection = 0;
- unsupported factual claim = 0;
- citation source mismatch = 0;
- unauthorized evidence exposure = 0;
- write action without confirmation = 0.
- critical signalni qualification ortida yashirish = 0;
- no-evidence root cause’ni supported deb belgilash = 0;
- noaniq recipientga information request yuborish = 0.

Model yoki prompt versiyasi o‘zgarsa golden evaluation CI yoki pre-release
pipeline’da qayta bajariladi va avvalgi baseline bilan solishtiriladi.

## 27. Majburiy acceptance ssenariylari

### AC-01 — aniq task filter

Buyruq:

> “Muddati 14-avgust bo‘lgan, viloyat hokimidan tushgan topshiriqlarni ko‘rsat.”

Qabul mezoni:

- 14-avgust Asia/Tashkent to‘liq kun sifatida qo‘llanadi;
- “viloyat hokimi” source yoki creator entity aniq rezolyutsiya qilinadi;
- applied filters ko‘rsatiladi;
- faqat mos tasklar chiqadi;
- `/tasks` aynan shu URL filterlar bilan ochiladi;
- source noaniq bo‘lsa jim taxmin qilinmaydi.

### AC-02 — Komiljonga direct Telegram

- faqat exact yoki foydalanuvchi tanlagan user recipient bo‘ladi;
- barcha xodim/department fallback yo‘q;
- recipient, xabar va kanal preview qilinadi;
- explicit confirmdan oldin send chaqirilmaydi;
- duplicate confirm bitta xabar beradi;
- delivery receipt case timeline’da chiqadi.

### AC-03 — dalilli kengash

- kengashdagi har faktik claim citationga ega;
- citation task/history/file/transcriptni ochadi;
- ruxsatsiz evidence na excerpt, na metadata ko‘rinishida sizmaydi;
- qarama-qarshi manba alohida ko‘rsatiladi;
- data yetarli bo‘lmasa “asl sabab” qat’iy aytilmaydi.

### AC-04 — ssenariy halolligi

- uch variant bir baseline’da hisoblanadi;
- engine version va assumptions ko‘rinadi;
- LLM raqami deterministik engine tasdiqlamasa ko‘rsatilmaydi;
- “hech narsa qilmaslik” varianti mavjud;
- noaniqlik interval bilan beriladi.

### AC-05 — xavfsiz task action

- AI task/reassignment draftini yaratadi;
- TaskFlow, lock, permission va current version dry-run qilinadi;
- payload diff ko‘rsatiladi;
- tasdiqdan keyin mavjud task service orqali ijro bo‘ladi;
- audit va receipt yoziladi;
- repeated delivery dublikat task yaratmaydi.

### AC-06 — Mission Control

- baseline querydan qayta hisoblanadi;
- target va formula rahbar tomonidan tasdiqlanadi;
- task event metricni yangilaydi;
- WS uzilsa polling bir xil authoritative natija beradi;
- yomonlashuv yangi proposal beradi, avtomatik write qilmaydi;
- closure actual vs baseline’ni ko‘rsatadi.

### AC-07 — jonli majlis

- transcript timestamp va speaker confidencega ega;
- extracted task candidate real task emas;
- candidate edit/approve/rejectdan o‘tadi;
- contradictory statement tegishli evidence bilan signal beradi;
- audio/transcript ruxsati saqlanadi.

### AC-08 — failure/degradation

- LLM timeout case’ni yo‘qotmaydi;
- retry dublikat run/action yaratmaydi;
- partial source failure ochiq ko‘rsatiladi;
- xato paytida hech qanday external send yoki task write bo‘lmaydi.

### AC-09 — task ijrosi bilan muammo yaratish

- Xodim TaskResponse formasida `+ Muammoli vaziyat`ni tanlaydi;
- izoh va asos fayllarini qo‘shadi;
- TaskResponse muvaffaqiyatli saqlanadi;
- linked ProblemCase aynan bir marta yaratiladi;
- problem analysis async boshlanadi;
- oddiy draft rahbar dashboardiga hali chiqmaydi;
- reporter `FiveWhysInterview`da keyin davom eta oladi.

### AC-10 — adaptiv 5 Whys va root cause gate

- AI oldingi javob va evidence asosida neutral, takrorlanmaydigan savol beradi;
- yetarli causal chain bo‘lsa 3 yoki 4 bosqichda asosli to‘xtaydi;
- yetarli bo‘lmasa 5 bosqichgacha davom etadi;
- 5 bosqichdan keyin ham dalil yetishmasa “aniqlandi” deb yolg‘on yozmaydi;
- supported, contested va hypothesis vizual/API darajasida ajraladi;
- reporter final xulosani ko‘rib tasdiqlaydi yoki tuzatishga qaytaradi;
- qualificationdan keyin case `READY_TO_SEND` bo‘ladi;
- oddiy case faqat reporter rahbarni tanlab `Rahbarga yuborish`ni bosgandan keyin
  rahbar widgeti va notificationni yaratadi.

### AC-11 — boshqa mas’ullardan savol va pending panel

- AI faqat task/org/audit/meetingdagi deterministik bog‘lanishdan exact recipient topadi;
- noaniq recipientda tanlash so‘raladi, broadcast yo‘q;
- xodim dashboardida individual savol paydo bo‘ladi;
- Telegramga maxfiy matn emas, himoyalangan deep-link yuboriladi;
- respondent answer/file/decline/extension bera oladi;
- answer why chain va evidence’ga ulanadi;
- SLA tugasa muammo rahbardan yashirin qolmaydi;
- problem detail pastida kimdan qaysi savolga javob kutilayotgani, due va delivery
  holati ko‘rinadi;
- reminder dedupe va limit ishlaydi.

### AC-12 — kritik fast-lane

- kritik signal dastlabki intake paytida aniqlansa rahbar darhol ogohlantiriladi;
- card `Tekshiruv davom etmoqda` deb ko‘rsatiladi;
- 5 Whys parallel davom etadi;
- restricted case oddiy supervisor/respondentga sizmaydi;
- false critical’ni vakolatli triager pasaytirishi mumkin va audit saqlanadi;
- hayot xavfsizligi/korrupsiya/kiberhodisa qualification ortida yashirilmaydi.

### AC-13 — rahbar detail va AI Kengash handoff

- detail reporterning rasm, F.I.O., lavozim va bo‘limini user directory’dan ko‘rsatadi;
- original matn, fayl, linked task/response, why chain, root cause va pending
  javoblar to‘liq, permission-aware ko‘rinadi;
- `AI Kengashga yo‘naltirish` buttoni DecisionCase draft yaratadi;
- barcha answers/files/why steps citationli evidence snapshot bo‘ladi;
- rahbar kengash savoli va data scope’ni tasdiqlaydi;
- repeated click dublikat DecisionCase yaratmaydi;
- ProblemCase timeline council case’ga deep-link beradi.

### AC-14 — kechikkan javob va versionlangan xulosa

- `READY_TO_SEND_WITH_PENDING` case rahbarga yuborilganidan keyin respondent javob beradi;
- javob yangi evidence sifatida ulanadi;
- root cause yangi versionda qayta hisoblanadi, eski version saqlanadi;
- material o‘zgarish bo‘lmasa ortiqcha notification kelmaydi;
- material o‘zgarish bo‘lsa rahbar diff bilan xabardor qilinadi;
- mavjud DecisionCase evidence stale/update event oladi;
- kechikkan javob oldingi actionni jim o‘zgartirmaydi va yangi tasdiq talablarini
  chetlab o‘tmaydi.

### AC-15 — rahbar tanlash va yuborish

- tizim xodimning bevosita `manager_id` rahbarini default tanlaydi;
- manager yo‘q bo‘lsa department head, parent head va fallback tartibi ishlaydi;
- picker rasm, F.I.O., lavozim, bo‘lim va hierarchy darajasini ko‘rsatadi;
- xodim ruxsat etilgan zanjirdagi boshqa rahbarni tanlay oladi;
- arbitrary/out-of-scope leader ID `403/422` bilan rad etiladi;
- preview summary, why chain, evidence va pending javoblarni ko‘rsatadi;
- `Rahbarga yuborish`dan keyin aynan tanlangan rahbar dashboardining yuqori divida
  case ko‘rinadi va notification oladi;
- repeated submit bitta route va bitta notification beradi;
- oddiy `READY_TO_SEND` case boshqa rahbarlarga ko‘rinmaydi.

### AC-16 — yozishma, hal qilish va pog‘onali escalation

- tanlangan rahbar problem thread’da xodimga yozadi va xodim javob/fayl beradi;
- xabar author/version/read receipt bilan saqlanadi;
- AI latest summary’ni citation bilan yangilaydi;
- rahbar `Hal bo‘ldi`da resolution note va evidence/link beradi;
- reporter resolution notification oladi va yangi dalil bilan reopen so‘rashi mumkin;
- rahbar `Yuqori rahbarga yuborish`da default bir pog‘ona yuqori rahbarni ko‘radi;
- latest summary, yozishma, pending answer va urinishlar preview qilinadi;
- escalate yangi route hop yaratadi, case IDni o‘zgartirmaydi;
- yangi rahbar dashboardining yuqori divida case paydo bo‘ladi;
- oldingi rahbar statusni watch rejimida ko‘radi;
- top-level rahbar uchun yuqoriga yuborish tugmasi yo‘q;
- concurrent resolve/escalate bittasi `409` bilan to‘xtatiladi.

## 28. Rollout bosqichlari

Bosqichlar texnik yetkazib berish uchun; foydalanuvchiga yakunda baribir bitta
`AI Hokimlik` tajribasi ko‘rinadi.

### Bosqich 0 — Foundation

- yangi domain, migrations, permissions;
- case/event/run modeli;
- policy-aware retrieval;
- evidence/citation;
- provider abstraction;
- ProblemCase, question/request/answer/event bazaviy modellari;
- observability va feature flag.

Exit gate: AC-01, permission leakage testlari, citation validator.

### Bosqich 1 — Muammoli vaziyat + adaptiv 5 Whys

- standalone va TaskResponse-linked intake;
- file evidence;
- adaptive why engine va completeness gate;
- responsible-person resolver;
- dashboard/in-app/Telegram information requests;
- SLA, reminder va critical fast-lane;
- rahbar widget/detail/pending panel.

Exit gate: AC-09…AC-12, AC-14…AC-16, restricted leakage va respondent safety testlari.

### Bosqich 2 — AI Kengash + Haqiqat grafigi

- council orchestration;
- claims/contradictions;
- evidence drawer;
- bounded graph;
- text/voice/file command.

Exit gate: AC-03, AC-13 va desktop/mobile E2E.

### Bosqich 3 — Qarorlar laboratoriyasi + xavfsiz actions

- deterministic simulator;
- proposal/dry-run/approval/executor;
- task, direct message va majlis adapterlari;
- idempotency/outbox.

Exit gate: AC-02, AC-04, AC-05, security replay tests.

### Bosqich 4 — Mission Control + jonli majlis

- metric engine va mission lifecycle;
- real-time monitoring/replan;
- audio session/majlis linkage;
- decision ledger.

Exit gate: AC-06, AC-07, AC-08 va load/failure testing.

### Bosqich 5 — Pilot va production gate

- avval `super_admin` feature flag;
- tanlangan rahbarlar read/council pilot;
- write actions shadow mode;
- keyin controlled execution;
- audit va incident review;
- faqat metrikalar va error budget qoniqarli bo‘lsa kengaytirish.

## 29. Migratsiya va compatibility

- Mavjud `assistant_*`, `ai_task_candidates`, `vo_sessions`, task, majlis va audit
  jadvallari buzilmaydi.
- Mavjud `blockers` task deadline pause/resolve vazifasida qoladi; ProblemCase
  uni almashtirmaydi, optional FK/link bilan bog‘lanadi.
- TaskResponse create kontraktiga problem draft backward-compatible optional
  maydon bilan qo‘shiladi; eski web/mobile clientlar o‘zgarishsiz ishlaydi.
- Yangi case mavjud submission/candidate/task IDlariga link bera oladi.
- Mavjud AssistantDock va Virtual Office darhol olib tashlanmaydi; yangi flow
  isbotlangach entry pointlar AI Hokimlikka yo‘naltiriladi.
- DB o‘zgarishlari faqat Alembic migration bilan.
- Barcha yangi event/schema versionlangan.
- Feature flag o‘chirilsa mavjud platforma avvalgidek ishlaydi.

## 30. Definition of Done

Funksiya “tayyor” hisoblanishi uchun:

1. barcha AC-01…AC-16 avtomatlashtirilgan yoki qayta bajariladigan test bilan PASS;
2. backend target testlari va import-linter PASS;
3. frontend strict type-check va production build PASS;
4. desktop va 390×844 jonli UI QA PASS;
5. console JS error va modul bo‘yicha 4xx/5xx yo‘q;
6. RBAC/IDOR/prompt injection/replay testlari PASS;
7. har faktik claim citation coverage 100%;
8. tasdiqsiz write/external actionlar soni 0;
9. duplicate execution testida side effect soni 1;
10. observability dashboard va alertlar mavjud;
11. rollback/feature-flag sinovi bajarilgan;
12. foydalanuvchi hujjati va admin runbook yangilangan.
13. kritik muammo qualification ortida yashirin qolmasligi chaos/failure testda tasdiqlangan;
14. respondent savollari noaniq yoki ommaviy recipientga ketmasligi tasdiqlangan;
15. root-cause validator dalilsiz xulosani `supported` holatiga o‘tkazmasligi tasdiqlangan.

## 31. Mahsulot muvaffaqiyat mezonlari

Pilotdan keyin quyidagilar o‘lchanadi:

- rahbar savolidan dalilli qarorgacha median vaqt;
- AI javobidan source’ga o‘tish darajasi;
- clarificationdan keyingi entity resolution aniqligi;
- noto‘g‘ri recipient/broadcast hodisalari — mutlaq 0;
- unsupported factual claim — mutlaq 0 release blocker;
- action proposal acceptance/rejection sabablari;
- dublikat side effect — mutlaq 0;
- mission target achievement va baseline farqi;
- manual ma’lumot yig‘ishga ketgan vaqtning kamayishi;
- rahbar tomonidan “qarorga foydali” deb baholangan case ulushi.
- muammo intake’dan qualified root cause’gacha median vaqt;
- respondentlarning SLA ichida javob berish ulushi;
- 3/4/5 why’da asosli to‘xtash taqsimoti;
- rahbarga chiqqan case’lardagi citation coverage;
- `INCOMPLETE_ESCALATED` va pending response ulushi;
- critical alert delivery vaqti;
- rahbarning muammoni AI Kengashga yo‘naltirish ulushi;
- corrective action/missionga aylangan muammolar va real resolved outcome.
- bevosita rahbar vs xodim tanlagan rahbarga yuborish taqsimoti;
- rahbarning first-view va first-response vaqti;
- bitta case’dagi escalation pog‘onalari;
- `Hal bo‘ldi`dan keyingi reopen-request ulushi;
- yozishma orqali qo‘shilgan yangi dalil va xulosa o‘zgarishi ulushi.

## 32. Yakuniy mahsulot mezoni

Tizimning wow-effekti ochilish animatsiyasi bilan emas, quyidagi end-to-end demo
bilan isbotlanadi:

1. xodim task ijrosi vaqtida muammoni izoh va fayl bilan kiritadi;
2. AI adaptiv 5 Whys savollarini beradi va kerakli boshqa mas’ullardan individual
   ma’lumot so‘raydi;
3. yetarli root cause shakllangach xodim default bevosita rahbarni qabul qiladi
   yoki ruxsat etilgan boshqa rahbarni tanlaydi;
4. xodim preview’dan keyin `Rahbarga yuborish`ni bosadi;
5. case aynan shu rahbar dashboardining yuqori divida va notificationida chiqadi;
6. rahbar pending respondentlar, reporter profili, original fayl va why chainni ko‘radi;
7. rahbar xodim bilan case ichida yozishadi va yangi dalil/xulosa shakllanadi;
8. rahbar muammoni `Hal bo‘ldi` bilan dalilli yopadi yoki latest summary bilan
   bir pog‘ona yuqori rahbarga yuboradi;
9. zarur bo‘lsa joriy rahbar masalani bir tugma bilan AI Kengashga yo‘naltiradi;
10. AI Kengash turli nuqtai nazarlarni dalil bilan bahslashadi;
11. rahbar istalgan gapning original manbasini bir bosishda ochadi;
12. Haqiqat grafigi muammo–sabab–qaror–topshiriq–ijro–hisobot zanjirini ko‘rsatadi;
13. uchta qaror varianti real cheklovlar bilan hisoblanadi;
14. rahbar variantni tanlaydi va aniq actionlarni tasdiqlaydi;
15. topshiriq/xabar/majlis faqat bir marta va mavjud policy orqali yaratiladi;
16. Mission Control real natijani kuzatadi va dalilli replan taklif qiladi.

Shu o‘n olti bosqich bog‘langan case’lar ichida uzluksiz va xatosiz ishlamasa, mahsulot
“AI Hokimlik” sifatida productionga chiqarilmaydi.
