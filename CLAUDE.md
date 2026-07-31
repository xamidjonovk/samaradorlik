# CLAUDE.md — KOTIBIYAT (hokimlik task management)

## Faktlar

<!-- FILL-ONCE: `???` bo'lsa, boshqa ishdan OLDIN shu buyruqlarni ishlat:
     ls -la; cat pyproject.toml frontend/package.json docker-compose.y*ml 2>/dev/null;
     ls backend/app/domains frontend/app
     `???` larni haqiqiy qiymat bilan almashtir va shu faylni saqla. Taxmin yozma. -->

- Dev ko'tarish: `docker compose up -d` (butun stack: postgres/redis/kafka/minio/api/celery/frontend/nginx; `api` va `frontend` `./backend` va `./frontend`ni bind-mount qilib `--reload`/`next dev` bilan ishlaydi — lokal o'zgarish darhol qo'llanadi)
- **Tekshirish: `bash .claude/verify.sh`** ← o'zgartirilmaydi; ichidagi bosqichlar yetarli emas bo'lsa shu skript to'ldiriladi
- Bitta test: `docker compose exec api pytest backend/tests/<fayl>.py::<test_nomi> -v`
- URL: api `http://localhost:8080/api` (nginx → backend, ichkarida `/v1` prefiksi bilan, masalan `/api/v1/tasks`) | web `http://localhost:8080`
- **Etalon backend modul:** `backend/app/domains/calendar/` (models.py + schemas.py + service.py + api.py, testlar: `backend/tests/test_calendar_*.py`) ← yangi domain aynan shu strukturani ko'chiradi
- **Etalon frontend sahifa:** `frontend/src/app/(app)/calendar/page.tsx`

## Mustaqillik (asosiy qoida)

**Ishni boshdan oxir o'zim olib boraman. Oraliq hisobot bermayman, ruxsat so'ramayman.**

- Talab to'liq aniq bo'lmasa: kodni va etalon modulni o'qib, **eng ehtimolli qarorni
  qabul qilib davom etaman.** To'xtamayman — farazni oxirgi xulosaning `FARAZLAR:`
  bo'limida yozaman, foydalanuvchi bir marta ko'rib chiqadi.
- Tekshiruv yiqilsa: xatoni o'zim tuzatib, `bash .claude/verify.sh` ni qaytadan
  ishlataman. **3 tsiklga qadar** o'zim kurashaman.
- **Faqat shu 4 holatda to'xtab so'rayman:**
  1. Qaytarilmas amal (ma'lumot o'chirish, `alembic downgrade`, auth/rol modelini o'zgartirish)
  2. Tashqi ta'sir (xodimlarga ketadigan notification, public matn, tashqi integratsiya)
  3. 3 tsikldan keyin ham tekshiruv PASS bo'lmasa — nima to'sib turganini aniq aytib
  4. Talab ikki bir-biriga zid natijani talab qilsa
- Boshqa hamma holatda: qaror qabul qil, davom et, oxirida bitta xulosa ber.

## Qoidalar

1. **Faqat so'ralganini qil.** So'ralmagan refactor, "yaxshilash", yangi dependency,
   stack o'zgarishi — yo'q. Diff so'rov hajmiga teng bo'lsin.
2. **Etalon fayl strukturasini ko'chir**, yangi pattern o'ylab topma.
3. Biznes logika `service`da, SQL faqat `repository`da, `router`da logika yo'q.
   DB schema faqat migratsiya bilan. Uzbek matn i18n'da. `.env`/secret commit qilinmaydi.
4. Shell: `cp -f`, `mv -f`, `rm -f`, `apt-get -y` (interaktiv prompt agentni muzlatadi).

## Ish hajmi bo'yicha rejim ← ENG MUHIM

Ortiqcha tekshiruv = ortiqcha vaqt. Rejimni ish hajmiga qarab tanla:

**S — kichik (1-3 fayl: field qo'shish, matn/stil, bug tuzatish, dropdown)**
→ o'zgartir → `bash .claude/verify.sh` → xulosa. **Tamom.**
Test yozma, subagent chaqirma, browser ochma. Bu ishlarning 80% shu rejimda.

**M — o'rta (yangi endpoint yoki yangi sahifa, 4-8 fayl)**
→ o'zgartir → `verify.sh` → tegilgan qismga 1-2 ta test (bor bo'lsa mavjud faylga qo'sh)
→ xulosa. Subagent hamon shart emas.

**L — katta (yangi domain modul, migratsiya + bir necha servis, auth/rol o'zgarishi)**
→ shundagina: yangi test fayli + `reviewer` subagent + UI tegilsa `ui-verifier`.

Ikkilansang — **pastroq rejimni tanla.** Foydalanuvchi kerak bo'lsa ko'proq so'raydi.

## Bajarildi (Definition of Done)

- `bash .claude/verify.sh` → PASS (Stop hook buni majburlaydi)
- Yuqoridagi rejim talab qilgan qadamlar bajarilgan — **ortig'i emas**
- Commit — faqat foydalanuvchi so'rasa

## Yakuniy xulosa formati (faqat ish tugagach, bir marta)

```
BAJARILDI: <1-2 gap>
FAYLLAR: <o'zgargan fayllar>
TEKSHIRUV: verify PASS (+ rejim talab qilgani)
FARAZLAR: <so'ramasdan qabul qilingan qarorlar — foydalanuvchi shu joyni o'qiydi>
QOLGAN RISK: <bor bo'lsa>
```

Xulosa qisqa bo'lsin — 10-15 qator. Har bir qadamni sanab chiqma.

## Ish tartibi

- **Kod izlash:** aniq nom ma'lum bo'lsa `Grep`/`Read` bilan to'g'ridan-to'g'ri.
  Faqat keng qamrovli izlashda `graphify query "<savol>"`. `GRAPH_REPORT.md`ni o'qima.
- **Plan mode:** faqat arxitektura qarori yoki 10+ fayl tegilsa. Oddiy feature uchun emas.
- **Skill:** loyihada mavjud pattern bor bo'lsa — etalon faylni o'qi, skill chaqirma.
- Issue: `bd ready`, `bd show <id>`, `bd close <id>`. Sessiya qadamlari — TodoWrite.
- `docs/` — faqat arxitektura qarori yoki faza tugaganda. Har task uchun emas.
  Mavjud notalar: `Audio System — *.md`, `Users — Role Description.md`.
- Kunlik hisobot: `/day-report`.

## Muhit (bir marta o'qi, qayta tekshirma)

- Ishlab turgan stack `docker-compose.prod.yml` bo'lishi mumkin (baked image,
  bind-mount yo'q) → kod o'zgarishi jonli emas. Tekshirish uchun:
  `docker compose -f docker-compose.prod.yml run --rm --no-deps -v "$(pwd)/backend:/app" api <buyruq>`
- Backend test to'plami umumiy holda **yiqilgan** (~212 ta xato) — `tests/_stub_isolation.py`
  hujjatlashtirgan eski muammo. Butun `pytest tests/` ni ishlatma; faqat tegishli faylni:
  `pytest tests/test_<nom>.py -q`
- Image'dagi `pytest-asyncio==0.24.0` `pytest.ini` talabidan eski →
  test ishlatishdan oldin: `pip install -q 'pytest-asyncio>=1.0'`
- `frontend`da ESLint konfiguratsiyasi yo'q → `npm run lint` interaktiv, ishlatma.
  `npx tsc --noEmit` ishlat.
