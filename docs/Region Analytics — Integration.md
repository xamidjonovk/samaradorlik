---
title: Region Analytics — Integration
tags: [region-analytics, backend, frontend, rbac, migration]
date: 2026-06-25
status: implemented
---

# Region Analytics — `region_analyzer` core ga ko'chirildi

Mustaqil `./region_analyzer` (FastAPI + SQLite + vanilla JS/ECharts) platformasi
yadro tizimga to'liq integratsiya qilindi: backend domeni, React sahifalari,
ruxsat bilan boshqariladigan sidebar submenusi, ma'lumotlar yadro Postgres bazasida.

> [!success] Natija
> Navbar → **Hududiy tahlil** → submenu (10 bo'lim). `region:view` ruxsati bilan
> ko'rinadi/yashirinadi. Barchasi `./region_analyzer` kabi ishlaydi: dashboardlar,
> reyting/heatmap, interaktiv choropleth xarita, 2026–2027 prognozi, narx
> monitoringi (narxtahlil.uz), ovozli + matnli AI tahlilchi.

## Backend — `app/domains/region_analytics/`

| Fayl | Vazifa |
|------|--------|
| `models.py` | `region_territories`, `region_indicators`, `region_ind_values`, `region_anomaly_log` (SQLAlchemy, integer PK = asl SQLite id) |
| `service.py` | Async Postgres so'rovlar (asl `app.py` sqlite3 yordamchilari o'rnida) |
| `api.py` | Router `/v1/region/*`, har endpoint `require_permission(Permission.REGION_VIEW)` bilan |
| `forecast.py` `nlu.py` `insights.py` | `region_analyzer` dan o'zgartirilmasdan ko'chirildi (faqat stdlib) |
| `narx.py` | narxtahlil.uz integratsiyasi; kesh `/tmp` da, `seed_data/narx_cache.json` zaxira |
| `seed_data/region_seed.json` | 18 hudud · 205 ko'rsatkich · 14600 qiymat · 61 anomaliya (region.db dan eksport) |

Endpointlar: `/region/meta`, `/overview/{tid}`, `/series`, `/rank`, `/matrix`,
`/section`, `/quality`, `/narx/overview`, `/narx/product/{id}`, `POST /ai/query`.

### Wiring
- `main.py` — `api_router.include_router(region_analytics.router)`
- `alembic/env.py` — `import app.domains.region_analytics.models`
- `shared/core/rbac.py` — `Permission.REGION_VIEW = "region:view"` + barcha rollarga (RAHBAR, BOLIM_BOSHLIGHI, XODIM, KUZATUVCHI, SUPER_ADMIN)
- `.importlinter` — domen mustaqilligi ro'yxatiga qo'shildi (auth.deps + users.models grandfathered)
- `requirements.txt` — `certifi` (narx TLS)

### Migratsiyalar (head: `i3j4k5l6m7n8` → ...)
1. `r1a000region01` — `region_*` jadvallari
2. `r2a000region02` — `region:view` katalog + `role_permissions` seed (idempotent)
3. `r3a000region03` — `region_seed.json` dan ma'lumot yuklash (ON CONFLICT DO NOTHING)

## Frontend

| Fayl | Vazifa |
|------|--------|
| `components/region/RegionAnalytics.tsx` | Asosiy shell — header, 10 tab, AI/ovoz, modal (app.js porti) |
| `components/region/RegionAnalyticsClient.tsx` | `dynamic(ssr:false)` o'rovi (ECharts faqat brauzerda) |
| `components/region/EChart.tsx` | Yengil ECharts React o'rovi (`mkChart` o'rnida) |
| `components/region/MapView.tsx` | Interaktiv choropleth (`drawGeoMap` o'rnida, zoom + label scaler) |
| `lib/region/helpers.ts` | `fmt`, ranglar, GEO mapping, kvantil shkalalar |
| `lib/region/options.ts` | ECharts option quruvchilar (trend/forecast/rank/heatmap/narx/map) |
| `components/region/region.css` | `.region-root` ostiga scope qilingan style.css |
| `app/(app)/region/[[...slug]]/page.tsx` | Catch-all route → submenu deep-link → activeTab |
| `public/region/toshkent_geo.json` | GADM tumanlar konturi |

- `echarts@^5.5.0` qo'shildi (`package.json`)
- `shared/src/api/index.ts` — `createRegionApi` + `regionApi` (`/api/v1/region/*`)

### Sidebar submenu (`app/(app)/layout.tsx`)
`NavItem` ga `children` + `permissionKey` qo'shildi. `usePermissions()` integratsiya
qilindi — submenu `region:view` effektiv ruxsatiga qarab ko'rinadi. `NavGroup`
(yig'iladigan) + `NavLink` komponentlari. Submenu: Umumiy ko'rinish, 4 blok,
Reyting, Xarita, Narx monitoring, Prognoz, AI tahlilchi.

## Deploy — bajarilgan (2026-06-25)

> [!success] Live stackda tekshirildi
> Barcha `/v1/region/*` endpointlar HTTP orqali (nginx → api) real ma'lumot bilan
> ishlaydi; RBAC to'g'ri: `kuzatuvchi` → 200, `reviewer` (region:view yo'q) → 403.
> Frontend `/region/[[...slug]]` xatosiz kompilyatsiya, GET 200. `region:view`
> `/me/permissions` da chiqadi (submenu ko'rinadi).

> [!warning] Migration zanjiri buzilgan (pre-existing, [[#]] `samaradorlik-zis`)
> `alembic upgrade head` zanjiri base dan ham, live DB dan ham ishlamaydi
> (audio drop-before-create + permission-seed-before-table ordering buglari).
> Shu sabab live dev DB **modellardan qayta qurildi** (foydalanuvchi ruxsati bilan):
> ```text
> DROP SCHEMA public CASCADE; CREATE SCHEMA public
> Base.metadata.create_all()              # 52 jadval (head sxemasi)
> RBAC seed: Permission enum + ROLE_PERMISSIONS  # 34 ruxsat, 105 grant
> region_seed.json → 18/205/14600/61
> alembic stamp head                       # version = r3a000region03
> python scripts/seed.py                   # users + departments
> ```
> Migration fayllari (`r1/r2/r3`) saqlanadi — zanjir tuzatilganda to'g'ri ishlaydi.

**Frontend paketi:** `docker compose exec next-app pnpm install` (echarts 5.6) + restart — bajarildi.

**Kirish (seed):** `kuzatuvchi / Kuzat1234!` (region:view bor), `admin / Admin1234!` (super_admin).
Navbar → **Hududiy tahlil** → submenu ochiladi.

## Fresh-server deploy — auto initializer

> [!success] `docker compose up` o'zini sozlaydi
> Yangi serverda hech qanday qo'lda qadam shart emas. `db-init` (bir martalik
> servis) postgres tayyor bo'lgach ishga tushadi:
> 1. `alembic upgrade head` — to'liq sxema + RBAC katalog/matritsa + region
>    ma'lumotlari (14600 qator) — barchasi migratsiyalar orqali.
> 2. `users` bo'sh bo'lsa — boshlang'ich `super_admin` yaratadi
>    (`INIT_ADMIN_USERNAME`/`PASSWORD`/`EMAIL`, default `admin`/`Admin1234!`).
>
> `api` → `db-init` (service_completed_successfully); workerlar `api` orqali
> zanjirlanadi. Qayta ishga tushirish — no-op (migratsiya head da, user bor).
> Init: `backend/scripts/init_db.py`. Tekshirildi: bo'sh DB → 53 jadval, admin,
> 14600 region qiymat; ikkinchi run idempotent.

### Migratsiya zanjiri tuzatildi (root-cause)
`alembic upgrade head` endi base dan toza ishlaydi. Ikkita cross-branch ordering
bug `depends_on` bilan tuzatildi (down_revision o'zgartirilmasdan):
- `b2c3d4e5f6a7` (legacy ustunlarni drop) `depends_on = "d1a2b3c4e5f6"` (ustunlar
  avval qo'shilishi uchun) — aks holda UndefinedColumn.
- `c3d4e5f6a7b8` (permission seed) `depends_on = "dd04ee05ff06"` (permissions
  jadvali avval yaratilishi uchun) — aks holda UndefinedTable.

> [!note]
> `samaradorlik-zis` (migration chain bug) shu tuzatishlar bilan yopildi.

## Bog'liq
- [[Audio System — Plan]]
- Asl manba: `./region_analyzer/README.md`
