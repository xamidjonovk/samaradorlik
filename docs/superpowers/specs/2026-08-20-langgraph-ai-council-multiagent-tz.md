# LangGraph asosidagi haqiqiy AI Kengash

## Batafsil texnik topshiriq (TZ)

| Atribut | Qiymat |
|---|---|
| Hujjat versiyasi | 1.0 |
| Sana | 2026-08-20 |
| Holat | Tasdiqlangan arxitektura uchun tayyor |
| Mahsulot | Hokimlik topshiriqlari va samaradorlik platformasi |
| Tegishli domen | `ai_command_center` |
| Maqsad | Hozirgi bir-promptli persona simulyatsiyasini auditable, tool-equipped, LangGraph multi-agent kengashiga almashtirish |

## 1. Muammo va maqsad

Hozirgi AI Kengash bitta LLM chaqiruvida bir nechta rol nomini promptga uzatadi.
Provider ishlamasa yoki tashqi provider policy sabab taqiqlansa, oldindan yozilgan umumiy
matn qaytadi. Natija UI'da bir nechta agent xabari bo'lib ko'rinsa ham, agentlar mustaqil
tahlil qilmaydi, turli manbalarni tekshirmaydi va bir-birini sinamaydi.

Yangi Kengash quyidagilarni ta'minlaydi:

1. Har agent alohida model run va alohida mandate/tool policy bilan ishlaydi.
2. Agent xulosasi manbasiz fakt sifatida qabul qilinmaydi.
3. Turli soha agentlari parallel tahlil qiladi; `critic` ziddiyat va dalil sifatini tekshiradi.
4. `strategist` faqat tekshiruvdan o'tgan pozitsiyalardan qaror variantini sintez qiladi.
5. Har qadam checkpoint qilinadi, xato bo'lsa qayta davom etadi va UI real holatni ko'rsatadi.
6. AI tavsiyasi mavjud action-proposal va inson tasdig'i qoidalarini chetlab o'tmaydi.

## 2. Qat'iy chegaralar

### 2.1. In scope

- LangGraph asosida persistent council run graph;
- soha bo'yicha mustaqil agentlar va controlled debate;
- ichki ma'lumot, yuklangan fayl va ruxsatli internet/manba qidiruvi;
- Lex.uz uchun rasmiy manbaga yo'naltirilgan legal retrieval;
- evidence, citation, claim, agent position, objection va trace auditlari;
- case chatining real workflow eventlari bilan yangilanishi;
- RBAC, sensitivity va inson tasdig'i bilan boshqariladigan action integration;
- eval dataset, regression test, observability va cost control.

### 2.2. Non-goals

- AI'ga topshiriq yaratish, xabar yuborish yoki eskalatsiyani mustaqil bajarish huquqini berish;
- agentlarning yashirin chain-of-thought'ini saqlash yoki UI'da ko'rsatish;
- ochiq internetdan olingan ma'lumotni avtomatik ishonchli dalil deb qabul qilish;
- barcha case'lar uchun cheksiz agentlar bahsi;
- birinchi relizda yangi vektor DB, yangi message broker yoki agent platformasini majburiy qo'shish.

## 3. Arxitektura qarori

### 3.1. Tanlangan yechim

`LangGraph` council orchestration runtime bo'ladi. Har agent node ichida provider-adapter
orqali OpenAI Responses API yoki policy ruxsat bergan boshqa modelga murojaat qiladi.
LangGraph agent framework emas, workflow state, parallel branch, conditional edge,
checkpoint, interrupt va retry qatlamidir.

Mavjud FastAPI API, PostgreSQL, Kafka/Celery, MinIO va action-proposal qatlamlari
saqlanadi. Yangi qatlam ularning ustiga joylashadi; domainlar o'zaro bevosita import
qilmaydi.

```mermaid
flowchart LR
  Q["Case savoli / follow-up"] --> I["Intake & evidence planner"]
  I --> R["RBAC-filtered evidence snapshot"]
  R --> O["Operations agent"]
  R --> F["Finance agent"]
  R --> L["Legal agent"]
  R --> D["District agent"]
  O --> C["Critic / verifier"]
  F --> C
  L --> C
  D --> C
  C -->|"ziddiyat yoki dalil yetishmasa"| B["Controlled debate: max 1 round"]
  B --> S["Strategist / decision synthesis"]
  C -->|"yetarli"| S
  S --> H["Human review & action proposals"]
```

### 3.2. Nima uchun LangGraph

- parallel agent node'lari latency'ni ketma-ket bahsga nisbatan kamaytiradi;
- state va edge'lar kodda aniq, test qilinadigan hamda audit qilinadigan bo'ladi;
- human-in-the-loop va checkpoint workflow state darajasida ishlaydi;
- agent yoki tool xatosi faqat tegishli branchni retry qiladi;
- UI node holatlarini real eventlardan ko'rsatadi, simulyatsion typing'dan emas.

`AutoGen` group-chat yoki erkin LLM speaker selector birinchi relizda ishlatilmaydi.
Davlat boshqaruvi qarori uchun uning erkin navbat tanlashi, umumiy context'ning haddan
tashqari kengayishi va cheksiz loop xavfi qabul qilinmaydi.

## 4. Domen modullari va fayl ownership

Yangi kod `backend/app/domains/ai_command_center/` ichida qoladi:

```text
ai_command_center/
  api.py                    # HTTP endpointlar, SSE/WS stream boshlash
  models.py                 # kengaytirilgan audit jadvallari
  schemas.py                # request/response va typed agent contractlar
  service.py                # mavjud case/action qoidalari, graphga facade
  council/
    graph.py                # StateGraph konstruktsiyasi va edge'lar
    state.py                # CouncilState va reducerlar
    runner.py               # run lifecycle, checkpoint/resume/cancel
    agents.py               # agent registry va typed output schema
    prompts.py              # versiyalangan instruktsiyalar
    tools.py                # typed, policy-checked tool definitions
    retrieval.py            # source snapshot, ranking, citation normalization
    policy.py               # model/source/tool/sensitivity policy
    provider.py             # provider-neutral model adapter
    evaluator.py            # deterministic output validation/scoring
```

`app.shared` ichida faqat cross-domain interface'lar bo'ladi: task, user,
calendar, analytics, problem-case va knowledge-source read adapters. Har adapter
caller user va case scope'ini qabul qiladi; adapter hech qachon raw unrestricted
query ochmaydi.

## 5. Council graph va state machine

### 5.1. Run holatlari

| Holat | Ma'nosi | Keyingi ruxsatli holatlar |
|---|---|---|
| `queued` | Run yaratildi, worker kutmoqda | `preparing`, `cancelled` |
| `preparing` | Permission, policy, evidence snapshot tayyorlanmoqda | `analyzing`, `needs_evidence`, `failed` |
| `analyzing` | Soha agentlari parallel ishlamoqda | `critiquing`, `failed`, `cancelled` |
| `critiquing` | Critic xulosalarni tekshirmoqda | `debating`, `synthesizing`, `needs_evidence` |
| `debating` | Faqat kerak bo'lsa bitta nazoratli javob raundi | `synthesizing`, `needs_evidence`, `failed` |
| `synthesizing` | Strateg qaror variantlarini tayyorlamoqda | `completed`, `needs_evidence`, `failed` |
| `needs_evidence` | Qaror uchun muhim ma'lumot yo'q | `queued`, `cancelled` |
| `completed` | Natija va citationlar saqlandi | follow-up run |
| `failed` | Qayta urinib bo'lmaydigan xato | `queued` |
| `cancelled` | Foydalanuvchi to'xtatdi | terminal |

### 5.2. `CouncilState`

State Pydantic/TypedDict schema bilan qat'iy tiplangan bo'ladi. Kamida:

- `run_id`, `case_id`, `actor_id`, `question`, `reply_to_id`;
- `case_sensitivity`, `policy_version`, `evidence_snapshot_id`;
- `selected_agents`, `agent_outputs`, `critic_report`, `debate_messages`;
- `open_questions`, `missing_evidence`, `decision_options`;
- `tool_budget`, `token_budget`, `deadline_at`, `attempts`;
- `status`, `error_code`, `trace_id`, `prompt_versions`.

State faqat serializable, maxfiylikdan filtrlangan ID va normallashtirilgan textni
saqlaydi. Original fayl binary'si state yoki LLM chat history'ga kiritilmaydi.

### 5.3. Control-flow qoidalari

- Bir run maksimum 4 parallel expert agent, 1 critic va 1 strategist chaqiradi.
- Debate faqat critic `material_conflict=true` yoki `decision_blocking_gap=true`
  desa ochiladi; maksimum 1 raund va 2 ta qatnashchi.
- Har agent maksimum 2 tool-call bosqichidan foydalanadi.
- Run hard deadline'i 120 soniya; provider call timeout'i 30 soniya.
- `needs_evidence` bo'lsa strategist yakuniy qaror bermaydi; faqat aniq savol,
  kimdan olinishi va nima uchun kerakligini qaytaradi.
- Case yoki evidence version o'zgarsa, eski run `stale` deb belgilanadi;
  natija tarixda saqlanadi, ammo yangi action proposal uchun ishlatilmaydi.

## 6. Agentlar

Har agent alohida instruction, typed output, tool allow-list va output validatorga ega.
Bir agent boshqa agentning hidden reasoning'ini ko'rmaydi. Critic va strategist faqat
agentning public `AgentPosition` obyektini oladi.

### 6.1. Umumiy `AgentPosition` contracti

```json
{
  "agent_key": "operations",
  "position": "Qisqa, amaliy xulosa",
  "claims": [
    {
      "statement": "Tekshiriladigan fakt yoki aniq tavsiya",
      "kind": "fact|inference|risk|assumption",
      "evidence_ids": ["uuid"],
      "source_ids": ["uuid"],
      "confidence": "high|medium|low"
    }
  ],
  "recommended_next_step": "Aniq, qaytariladigan qadam",
  "open_questions": ["Qarorni o'zgartiradigan savol"],
  "tool_receipts": ["tool-call-id"]
}
```

`fact` kamida bitta approved evidence bilan bog'langan bo'lishi shart. Citation
bo'lmasa validator uni `assumption`ga tushiradi yoki reject qiladi.

### 6.2. Agent katalogi

| Agent | Vazifa | Ruxsatli tool'lar |
|---|---|---|
| `operations` | Ijro jarayoni, blocker, SLA, yuklama, mas'ul va muddat | task, assignee, workflow history, meeting/report retrieval |
| `finance` | Resurs, xarajat, capacity va variant trade-off'i | approved budget/capacity adapter, workload, scenario calculator |
| `legal` | Vakolat, norma, protsedura va yuridik risk | internal legal corpus, Lex.uz approved search, source reader |
| `district` | Hudud, bo'lim yoki sektor kesimidagi ta'sir | permitted regional metrics, task/problem aggregation |
| `critic` | Fakt/assumption farqi, ziddiyat, risk, citation sifati | evidence reader, contradiction matcher; write tool yo'q |
| `strategist` | Tasdiqlangan pozitsiyalardan 2–3 qaror varianti | critic report, scenario calculator, action-draft builder |

Agentlar case intentiga qarab tanlanadi. Masalan, sof ijro muammosida `operations`,
`critic`, `strategist` ishlaydi; huquqiy masalada `legal` majburiy; budjet manbasi
yo'q bo'lsa `finance` agenti chaqirilmaydi va UI buning sababini ko'rsatadi.

## 7. Bilim manbalari, RAG va Lex.uz

### 7.1. Source registry

Har manba `KnowledgeSource` registry'da quyidagilar bilan ro'yxatdan o'tadi:

- `source_type`, owner domain, sensitivity ceiling, refresh policy;
- allowed roles/permissions, document checksum va effective date;
- parser/index status, trust class va retention policy.

Manba turlari: case evidence, task/history, meeting transcript, report, approved
internal document, uploaded file, official Lex.uz page va approved public source.

### 7.2. Retrieval tartibi

1. Case'ga biriktirilgan evidence va current snapshot birinchi o'rinda.
2. Ruxsatli ichki entity adapterlari scoped qidiruv bajaradi.
3. Zarur bo'lsa source registry'dagi hujjatlar hybrid search bilan olinadi.
4. Faqat `internal` case uchun web qidiruv policy ruxsat bersa ishlaydi.
5. Legal agent avval approved legal corpus, keyin Lex.uz'ning aniq URL'ini tekshiradi.

RAG uchun birinchi relizda PostgreSQL + `pgvector` ishlatiladi. Hujjat chunklari
metadata bilan indekslanadi: source ID, sahifa/bo'lim, checksum, effective date,
classification va ACL. Retrieval `keyword + vector + recency + trust` scoring bilan
top-12 chunkdan oshmaydi. Agentga faqat ruxsatli chunk va citation locator beriladi.

### 7.3. Lex.uz qoidalari

- Legal agent normani faqat aniq Lex.uz URL hamda sahifa/bo'lim locator bilan cite qiladi.
- Search snippet normaning o'zi hisoblanmaydi; kerakli sahifa fetch/parse qilinadi.
- Hujjatning kuchga kirish sanasi va amaldaligi source metadata'da tekshiriladi.
- Ochiq internet yoki Lex.uz unavailable bo'lsa agent “yuridik xulosa” bermaydi;
  `needs_evidence` yoki “yuridik ekspert tekshiruvi talab qilinadi” natijasini beradi.
- Legal output hech qachon individual huquqiy maslahat yoki avtomatik huquqiy qaror emas.

## 8. Maxfiylik, xavfsizlik va policy

### 8.1. Sensitivity matriksasi

| Case sensitivity | Tashqi LLM | Web/Lex retrieval | Fayl input | Natija ulashish |
|---|---|---|---|---|
| `internal` | Ruxsatli provider adapter orqali | Policy allow-list bilan | Sanitizatsiyalangan | Mavjud sharing qoidasi |
| `restricted` | Faqat tasdiqlangan private deployment/provider | Tashqi web yo'q | ACL-filterlangan | Bir bo'lim, daraja qoidasi |
| `confidential` | Faqat local/private inference, mavjud bo'lmasa analysis block | Tashqi web yo'q | Minimal kerakli excerpt | Qat'iy row-level policy |

Bu matritsa provider adapterga majburiy enforce qilinadi; frontend flag'i uni bypass
qila olmaydi. Agar confidential uchun private model mavjud bo'lmasa, run ochiq
provider fallback'iga emas, `needs_evidence`/`policy_blocked` holatiga o'tadi.

### 8.2. Prompt-injection va data exfiltration

- Hujjat/fayl matni instruction emas, untrusted evidence sifatida modelga uzatiladi.
- Tool functionlari typed argument, server-side authorization va result size limitiga ega.
- Agent tool name yoki URL'ni o'zi uydirib ishlata olmaydi.
- Internetdan qaytgan kontent sanitizatsiyalanadi; promptga “source content” channelida kiradi.
- Secrets, raw access token, boshqa user case ID, unrestricted SQL va shell tool berilmaydi.
- Action builder faqat draft typed payload qaytaradi; execution mavjud human-confirmation chain orqali qoladi.

## 9. Ma'lumot modeli va audit

Mavjud `DecisionCase`, `CaseEvidence`, `CaseClaim`, `CaseEvent` va `CouncilRun`
saqlanadi. Yangi migration bilan quyidagilar qo'shiladi:

| Jadval | Maqsad |
|---|---|
| `ai_council_runs` kengaytmasi | `graph_version`, `status`, `trace_id`, `checkpoint_ref`, budget/latency/terminal metadata |
| `ai_agent_runs` | Har node/agent attempt, model, prompt version, status, token va latency |
| `ai_agent_positions` | Typed agent output va citationlar |
| `ai_agent_objections` | Critic flag, ziddiyat, severity va resolution |
| `ai_tool_receipts` | Tool nomi, sanitized input/output hash, source IDs, latency, error code |
| `ai_evidence_snapshots` | Run boshlanishidagi immutable evidence/ACL/version snapshot |
| `ai_knowledge_sources` / `ai_knowledge_chunks` | Approved RAG corpus va ACL metadata |
| `ai_council_evaluations` | Offline/online quality score va human verdict |

Original prompt va provider raw output faqat retention policy ruxsat bergan holatda,
sanitizatsiyalangan ko'rinishda saqlanadi. Hidden reasoning saqlanmaydi. Barcha
mutatsion audit yozuvlari append-only event sifatida qayd etiladi.

## 10. Backend API va realtime contract

### 10.1. Endpointlar

- `POST /ai-command-center/cases/{case_id}/council-runs` — yangi run yaratadi,
  `202 Accepted` va `run_id` qaytaradi.
- `GET /ai-command-center/council-runs/{run_id}` — holat, node summary va safe result.
- `GET /ai-command-center/council-runs/{run_id}/events` — SSE stream; reconnect uchun `Last-Event-ID`.
- `POST /ai-command-center/council-runs/{run_id}/cancel` — faqat owner/admin, idempotent.
- `POST /ai-command-center/council-runs/{run_id}/resume` — evidence yoki policy blokidan keyin yangi snapshot bilan.
- Mavjud `/council`, `/messages` endpointlari transition davrida facade bo'ladi va
  yangi run API'ga delegatsiya qiladi; keyingi major release'da deprecated qilinadi.

### 10.2. Event turlari

`run.queued`, `node.started`, `tool.completed`, `position.ready`, `critic.flagged`,
`debate.started`, `evidence.required`, `synthesis.ready`, `run.completed`,
`run.failed`, `run.cancelled`.

Event faqat UI uchun kerakli public text, citation va statusni tashiydi. Tool raw
output yoki hidden model message stream qilinmaydi.

## 11. Worker va performance

### 11.1. Execution modeli

FastAPI request graphni o'zi uzoq ishlatmaydi. U transaction ichida run + snapshot +
outbox event yaratadi. Kafka consumer `ai.council.commands` dan run'ni olib LangGraph
workerda bajaradi. Har node tugagach transactionda checkpoint, event va audit receipt
yoziladi. Outbox keyin SSE fanout/notification uchun publish qilinadi.

Bu `asyncio.create_task` o'rnini oladi: deploy, restart yoki process crash runni
yo'qotmaydi.

### 11.2. SLO va limitlar

- API `POST` p95: 300 ms dan kam (faqat enqueue).
- Evidence planning p95: 2 s dan kam, agent analyses parallel p95: 35 s dan kam.
- Oddiy 3-agent council completion p95: 60 s dan kam.
- Bir run maksimal 6 model call, 12 tool call, 120 s wall-clock.
- Case bo'yicha bir vaqtda 1 active run; follow-up FIFO queue'ga tushadi.
- User bo'yicha concurrency, token va daily cost quota config orqali boshqariladi.
- Provider 429/5xx uchun exponential backoff; deadline o'tsa partial, aniq marked result qaytariladi.

### 11.3. Cache

Evidence snapshot, Lex document parse va retrieval natijalari checksum/version bo'yicha
cache qilinadi. Model javobi case follow-up'lari uchun cache qilinmaydi. Stale cache
action yoki legal claim yaratish uchun ishlatilmaydi.

## 12. Frontend talablari

Mavjud `AiCommandCenterWorkspace` UI saqlanadi, lekin fake typing va bir xil timestamp
bilan ko'rsatilgan persona xabarlari o'rniga SSE eventlardan real holat olinadi.

- Agent card: mandate, holat, qaysi manba/tool ishlatilgani, public position va citationlar.
- Critic card: tasdiqlangan, bahsli va rad etilgan da'volar.
- Debate faqat mavjud bo'lsa ko'rsatiladi; “agent fikrlamoqda” degan dekorativ xabar yo'q.
- `needs_evidence` holati aniq savol, kerakli manba, tavsiya qilingan respondent va resume tugmasini ko'rsatadi.
- Synthesis card faqat accepted/qualified claimlardan qaror variantlarini ko'rsatadi.
- Barcha actionlar mavjud confirmation UI orqali o'tadi.
- Desktop va 390×844 mobil, SSE reconnect, `prefers-reduced-motion`, empty/error/policy-blocked holatlari majburiy test qilinadi.

## 13. Sifat, eval va acceptance criteria

### 13.1. Eval corpus

Kamida 100 ta anonimlashtirilgan, real hokimlik case'i yaratiladi: ijro kechikishi,
resurs tanqisligi, idoralararo blok, huquqiy tartib, hududiy muammo va dalil yetishmasligi.
Har case uchun domain ekspert tomonidan expected evidence, noto'g'ri xulosa xavfi va
qabul qilinadigan qaror chegarasi belgilanadi.

### 13.2. Majburiy metrikalar

- citation precision: kamida 95%;
- fact claim citation coverage: kamida 98%;
- unsupported factual claim rate: 2% dan kam;
- critic tomonidan topilgan material ziddiyat recall: kamida 85%;
- policy-blocked case'ning tashqi providerga chiqib ketishi: 0;
- action proposal'ning human confirmation'siz ijrosi: 0;
- normal case p95 completion: 60 s dan kam;
- deterministik testlarda graph resume idempotency: 100%.

### 13.3. Test strategiyasi

- unit: policy, state reducer, citation validator, router, budget va tool ACL;
- integration: Postgres/Kafka outbox, checkpoint/resume, provider fake adapter;
- contract: barcha tool schema va API/SSE event schema;
- adversarial: prompt injection, leaked case ID, fabricated Lex URL, stale evidence;
- golden eval: release oldidan 100-case corpus;
- UI: desktop/mobile, reconnect, permission va 4xx/5xx request tekshiruvi.

## 14. Migratsiya va rollout

### Phase 0 — Foundation

Provider abstraction, policy matrix, yangi audit schema, Kafka command/outbox va
LangGraph skeleton. Eski council ishlashda davom etadi.

### Phase 1 — Evidence-first MVP

`operations + legal + critic + strategist`, read-only tools, 3 intent va real SSE trace.
Feature flag orqali faqat administratorlar uchun yoqiladi.

### Phase 2 — Knowledge va controlled debate

Approved corpus/pgvector, Lex adapter, `finance`/`district`, conflict-triggered debate,
eval dashboard va quota/cost control.

### Phase 3 — Full adoption

Eski `/council` facade yangi runnerga o'tadi. Deterministic templates faqat explicit
`provider_unavailable` technical fallback sifatida, agent fikri deb ko'rsatilmasdan qoladi.

Har phase feature flag, canary users, audit review va eval gate'dan o'tgach keyingisiga
o'tadi. Agar yangi runner xato bersa, case ma'lumotlari yo'qolmaydi va user eski
Kengashga silent fallback qilinmaydi; aniq error va retry/resume ko'rsatiladi.

## 15. Definition of Done

Task yakunlangan deb hisoblanadi, agar:

1. Bitta case uchun kamida uchta mustaqil agent run'i alohida audit record va tool receipt bilan ko'rinsa.
2. Critic claim'ni evidence asosida flag/reject qila olsa.
3. Strategist faqat valid claimlardan decision option qaytara olsa.
4. Restricted/confidential policy hech qachon tashqi web yoki ruxsatsiz providerga ma'lumot yubormasa.
5. UI real SSE execution trace'ni, citation va `needs_evidence` holatini ko'rsatsa.
6. Actionlar mavjud inson tasdig'i qoidalarisiz ishlamasa.
7. 100-case eval va security/adversarial test mezonlari bajarilsa.
