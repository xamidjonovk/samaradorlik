---
title: Region Analytics — GRP (ЯҲМ) Module
tags: [region-analytics, grp, yahm, backend, frontend, migration, echarts]
date: 2026-07-02
status: implemented
---

# ЯҲМ (Ялпи ҳудудий маҳсулот / Gross Regional Product) moduli

`Toshkent_region.pdf` («ЯҲМ. Амалий қўлланма», 2026) ma'lumotlari asosida
[[Region Analytics — Integration|region analitika]] moduliga yangi **ЯҲМ** tab
qo'shildi. bd: `samaradorlik-tx9`.

> [!note] Qamrov qарори (foydalanuvchi bilan kelishilgan)
> - **Faqat Toshkent viloyati.** Milliy 14-hudud reytinglari (GRP hajmi, jon boshiga, DEA/SFA milliy bar) **kiritilmadi** — modul Toshkent-scoped.
> - **Yashirin iqtisodiyot:** faqat Toshkent agregatlari. Buxoro pilot keyslari (yuk tashish, karyer, issiqxona) **kiritilmadi** — ular boshqa hudud ma'lumoti.
> - DEA/SFA milliy reyting o'rniga Toshkentning 4 ta sub-score kartasi (mehnat unumdorligi #3, investitsiya qaytimi #9, energiya sig'imi #12, Malmkvist 0.95).

## Arxitektura

Ma'lumot (statik, PDF'dan) `region_ind_values` (territory×indicator×year) gridiga
tushmaydi — sektor-split, ikki yillik (2025/2026) ustun, tashqi benchmark (FAO)
tufayli. Shu sabab **alohida JSONB store**:

```mermaid
flowchart LR
  PDF[Toshkent_region.pdf] --> SEED[grp_seed.json]
  SEED --> MIG[alembic u3a000grp02]
  MIG --> TBL[(region_grp_facts<br/>section PK · payload JSONB)]
  TBL --> SVC[service.grp_facts]
  SVC --> API[GET /region/grp]
  API --> TAB[GrpTab.tsx → ECharts]
```

## Backend

| Fayl | O'zgarish |
|---|---|
| `region_analytics/models.py` | `RegionGrpFact` (section PK, payload JSONB, source) |
| `region_analytics/seed_data/grp_seed.json` | 10 bo'lim: headline, composition, contribution, investment, cpi, employment, agri_efficiency, efficiency_scores, shadow, growth_targets |
| `alembic/.../u2a000grp01_...` | `region_grp_facts` jadval (chain: `x3a000review03` → u2 → u3 — yagona head) |
| `alembic/.../u3a000grp02_...` | seed loader — idempotent `ON CONFLICT DO UPDATE`, `_meta` bo'limi skip |
| `region_analytics/service.py` | `grp_facts(db)` → `{source, sections}` |
| `region_analytics/api.py` | `GET /region/grp` (`region:view`) → 404 agar bo'sh |
| `shared/src/api/index.ts` | `regionApi.grp()` |

## Frontend

- Tab slug `grp` → `RegionAnalytics.tsx` `GrpTab` (page.tsx catch-all fallback bilan, o'zgarishsiz).
- Sidebar: `layout.tsx` da Umumiy ko'rinishdan keyin **ЯҲМ** (icon `account_balance`).
- Grafiklar (`lib/region/options.ts`, hammasi ECharts):
  - `grpCompositionOption` — sektor 2025 vs 2026 (mlrd so'm) guruhlangan hbar
  - `grpContributionOption` — real o'sishga hissa (f.p.) 2025 vs 2026
  - `grpInvestmentOption` — investitsiya+ЯҲМ (bar) + 1$→ЯҲМ qaytim (line, dual-axis)
  - `grpLineOption` — CPI (ИНИ) trend
  - `grpAgriOption` — 1 ga samaradorligi: Toshkent vs Isroil vs Misr (FAO)
  - `grpDonutOption` — bandlik taркiбi (rasmiy/norasmiy/migratsiya)
  - `grpHBarOption` — yashirin iqtisodiyot sektorlari, o'sish maqsadlari
- KPI kartalari: nominal/real/deflyator/ЯИМ-ulush; DEA sub-scorelar; ko'chmas mulk & naqd pul yashirin bazasi.

> [!warning] Nominal ≠ real
> Karta va tooltiplar ajratadi: nominal 122.7% ≈ real 107.6% × deflyator 114.1%.
> Bu PDF'dagi asosiy "kўп учрайдиган хато" (jоriy narx o'sishini real o'sish deb bilish).

> [!warning] Migratsiya head — yagona bo'lishi shart
> `init_db.py` **`alembic upgrade head`** (singular) ishlatadi. Repo divergent
> branchlarni tuple `down_revision` (merge) bilan bitta head'ga yig'adi. Yangi
> migratsiyani **haqiqiy yagona tip** (`x3a000review03`) ustiga ulash kerak —
> `t1a000profile01` allaqachon `u1a000orgtree01` tomonidan merge qilingan, head
> emas edi. Ikki head → fresh-deploy "Multiple head revisions" bilan yiqiladi.

## Tekshiruv

- `alembic upgrade heads` → u2, u3 qo'llandi (hokimiyat_api konteyner).
- `region_grp_facts` da 11 qator (10 section + contribution_total), headline qiymatlari to'g'ri (43243.1 / 107.6 / 9.7).
- Route ro'yxatda: `/v1/region/grp`.
- `tsc --noEmit` — xatosiz.

## AI tab integratsiyasi (`/region/ai`)

ЯҲМ ma'lumotlari AI so'rovlariga ham ulangan — narx branchidan keyin, `nlu.detect`
gacha alohida branch:

```
ai_query → narx? → GRP? (nlu.is_grp_query) → nlu.detect (tuman/ko'rsatkich)
```

- `nlu.is_grp_query` + `nlu.detect_grp_section` — kalit so'z bo'yicha 10 bo'limdan birini tanlaydi (topilmasa headline overview).
- `_grp_ai_response` — `region_grp_facts` dan izohlar + vidjet quradi.
- Yangi AI vidjet turlari (frontend `AiWidget` da render qilinadi): `grp_composition`, `grp_contribution`, `grp_investment`, `grp_line`, `grp_donut`, `grp_agri`, `grp_hbar`.
- Intent nomi `INTENT_UZ.grp = "ЯҲМ tahlili"`; AI chiplar: «ЯҲМ qancha real o'sdi?», «Yashirin iqtisodiyot qancha?», «Investitsiya qaytimi qanday?».
- Narx va tuman-ko'rsatkich so'rovlari (masalan «Qibrayda ishsizlik») GRP branchiga **tushmaydi** — mavjud pipeline'ga o'tadi. Jonli tekshirildi.

## Kelajak ishlari

- PDF IV bo'limi (30 ta hokim "chek-list" savoli) hozircha kiritilmadi — statik reference matn, chart emas. Kerak bo'lsa alohida "Chek-list" tab.
- `grp_seed.json` yangilanganda migratsiya idempotent (`ON CONFLICT DO UPDATE`) — yangi PDF chorak ma'lumoti kelsa faqat JSON + qayta seed.

Aloqador: [[Region Analytics — Integration]] · [[Region Analytics — Design System Alignment]] · [[Dashboard — Region Map Widget]]
