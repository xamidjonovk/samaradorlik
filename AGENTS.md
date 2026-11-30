# Hokimiyat — Codex Development Guide

## Ishlash tamoyili

- So'rov aniq bo'lsa, darhol bajar. So'ralmagan refactor, dependency, dokumentatsiya yoki commit/push qilma.
- Avval eng yaqin etalon kodni o'qi; yangi pattern o'ylab topma.
- Kichik ish (1–3 fayl): o'zgartir → `bash .claude/verify.sh` → qisqa xulosa.
- O'rta ish (4–8 fayl): o'zgartir → verify → tegilgan mantiq uchun mavjud testga 1–2 holat qo'sh.
- Katta ish (yangi domain, migratsiya, auth/RBAC): yangi test yoz; yakunda `reviewer` agentidan foydalan. UI o'zgarsa `ui-verifier` ham ishlat.
- Subagentni faqat keng qidiruv, mustaqil parallel ishlar yoki yuqoridagi katta ish uchun ishlat. Bir paytda bitta agent bitta fayl guruhiga egalik qiladi.
- Ishlatilmagan o'zgarishlarni saqla. `git reset --hard`, `git clean`, force-push, downgrade va ma'lumot o'chirish taqiqlangan; bunday amal uchun foydalanuvchi roziligini ol.

## Loyiha

- Mahsulot: hokimlik topshiriqlari va samaradorlik platformasi.
- Web: Next.js 15 (`frontend/`); API: FastAPI async (`backend/`); infra: PostgreSQL, Redis, Kafka, MinIO, Celery, Nginx.
- Android: `platform/`; desktop recorder: `src-tauri/`.
- Lokal stack: `docker-compose -f docker-compose.prod.yml up --build`.
- Tashqi URL: web `http://localhost:8080`, API `http://localhost:8080/api/v1`.
- Kod o'zgarishidan keyingi umumiy tekshiruv: `bash .claude/verify.sh`.

## Backend qoidalari

- Domenlar `backend/app/domains/<domain>/` ichida: `models.py`, `schemas.py`, `service.py`, `api.py`; etalon — `backend/app/domains/calendar/`.
- Routerda biznes logika yozma; u `service.py`da, SQL esa repository/model query qatlamida bo'lsin.
- Domenlar bir-birini bevosita import qilmasin; umumiy bog'lanish `app.shared` orqali. `backend/.importlinter` kontraktlarini buzma.
- DB sxema o'zgarishi faqat Alembic migratsiyasi bilan. Uzbek matnlar i18n orqali. Secret yoki `.env`ni o'qima/yozma/commit qilma.
- Butun backend `pytest` to'plami tarixiy isolation muammolari sabab ishonchli signal emas. Tegilgan test faylini ishlat: `docker compose exec api pytest tests/test_<nom>.py -q`.

## Frontend qoidalari

- Etalon sahifa: `frontend/src/app/(app)/calendar/page.tsx`.
- App Router, TypeScript strict, Tailwind/Radix mavjud konvensiyalariga amal qil.
- Frontend tekshiruv: `pnpm -C frontend type-check`. `npm run lint` ishlatma — bu repoda ESLint konfiguratsiyasi interaktiv/buzilgan.
- UI o'zgarsa desktop va 390×844 mobil holatni, console hamda 4xx/5xx so'rovlarni tekshir.

## Ish oqimi

- Kod qidirishda `rg` ishlat. Aniq nom bo'lsa faqat kerakli fayl/qismni o'qi.
- Birinchi marta: `cp .env.example .env` (faqat foydalanuvchi ruxsati bilan) va yuqoridagi prod compose buyrug'i. Dev compose asosiy ishga tushirish usuli emas.
- `bd` faqat foydalanuvchi issue bilan ishlashni so'rasa yoki mavjud issue konteksti bo'lsa ishlatiladi. Oddiy so'rovlar uchun issue yaratma.
- Commit yoki push faqat aniq so'ralganda. Yakunida nima o'zgargani va tekshiruv natijasini qisqa yoz.
