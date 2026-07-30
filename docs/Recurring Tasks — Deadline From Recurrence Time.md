---
title: Recurring Tasks — Deadline From Recurrence Time
tags: [backend, tasks, recurrences, deadline]
date: 2026-07-30
status: implemented
---

# Recurring Tasks — Deadline From Recurrence Time

## Muammo

Topshiriq yaratishda tur **takrorlanuvchi** qilinsa va vaqt (masalan `06:30`)
tanlansa, deadline maydoni bo'sh qoldirilganda tizim deadline'ni ish kalendari
bo'yicha qo'yardi (`DEFAULT_DEADLINE_DAYS = 3` ish kuni, ish kuni oxiri) — ya'ni
tanlangan `06:30` ga umuman aloqasi yo'q sana va soat.

Kutilgan: takrorlanuvchi topshiriqning deadline'i — o'sha takrorlanish soati.

## Sabab

`POST /api/v1/tasks` (`backend/app/domains/tasks/api.py`) da deadline
takrorlanish konfiguratsiyasidan **oldin** hisoblanardi:

```python
deadline = body.deadline
if not deadline:
    ...
    deadline = await business_deadline_default(db, now, DEFAULT_DEADLINE_DAYS, ...)
```

Takrorlanish bloki esa ancha keyin — task DB'ga qo'shilgandan keyin — ishlardi,
shu sababli `time_of_day` deadline'ga umuman ta'sir qilmasdi.

Qiziq tomoni: materializatsiya (`app/celery/tasks/recurring.py`) allaqachon
to'g'ri ishlagan — har bir yangi nusxa `time_of_day` ga qo'yilardi. Faqat
shablon (template) topshiriqning o'zi noto'g'ri deadline olardi.

## Yechim

1. `recurrences/service.py` da yagona yordamchi:

```python
def occurrence_deadline(run_at, tz_name, time_of_day) -> datetime:
    """Occurrence generated on run_at's local day is due that day at time_of_day."""
```

2. `recurring.py` shu yordamchini ishlatadi (ilgari inline hisob-kitob edi) —
   shablon va nusxalar bir xil qoidaga bo'ysunadi.

3. `create_task` da cron/`next_run_at` endi deadline'dan **oldin** hisoblanadi,
   va deadline bo'sh bo'lsa:
   - strukturali takrorlanish (`recurrence_type` + `time_of_day`) →
     `first_occurrence_deadline(rec)`
   - eski xom-cron takrorlanish → `next_run + deadline_offset_hours`
   - takrorlanish yo'q → avvalgidek `business_deadline_default`

4. `first_occurrence_deadline()` — **bugun** hali vaqti kelmagan bo'lsa bugungi
   sanani beradi:

```python
if today_at_time_of_day > now and _day_matches(rec, today):
    return today_at_time_of_day
return occurrence_deadline(compute_next_structured(rec, now), ...)
```

> [!warning] Nega alohida funksiya kerak bo'ldi
> `compute_next_structured()` — "generator keyingi marta qachon ishlaydi"
> degan savolga javob beradi va **bugunni ataylab o'tkazib yuboradi**
> (generatsiya mahalliy yarim tunda bo'ladi, ya'ni bugungi yarim tun allaqachon
> o'tgan). Deadline uchun bu noto'g'ri savol: soat 19:40 da yaratilgan
> "kunlik 20:00" topshiriq **bugun kechqurun** bajarilishi kerak, ertaga emas.
> `next_run_at` esa o'zgarmaydi — u generatsiya jadvali bo'lib qoladi.
> Chegara holat: vaqt aynan **hozir** bo'lsa (20:00 da 20:00) — ertangi kunga
> o'tadi, chunki "hozir" deadline ma'nosiz.

> [!note] Foydalanuvchi kiritgan deadline ustuvor
> `body.deadline` berilgan bo'lsa u o'zgarmaydi — avtomatik hisob faqat
> maydon bo'sh bo'lganda ishlaydi.

## Tekshirildi (asliddin stack, `localhost:8081`)

Yaratilgan vaqt: 30-iyul (payshanba) 14:43 Tashkent.

| Kirish | Deadline (Tashkent) | Izoh |
|---|---|---|
| kunlik `20:00` | 30-iyul 20:00 | **bugun** — vaqti hali kelmagan ✅ |
| kunlik `06:30` | 31-iyul 06:30 | bugungi vaqti o'tgan ✅ |
| haftalik payshanba `20:00` | 30-iyul 20:00 | bugun payshanba, vaqti kelmagan ✅ |
| haftalik dushanba `20:00` | 3-avgust 20:00 | boshqa kun ✅ |
| oylik 30-kun `20:00` | 30-iyul 20:00 | bugun 30-kun ✅ |
| oylik 10-kun `09:00` | 10-avgust 09:00 | boshqa kun ✅ |
| aniq deadline berilgan | 15-avgust 15:00 | o'zgarmadi ✅ |
| takrorlanmaydigan (regressiya) | 4-avgust 18:00 | ish kalendari, avvalgidek ✅ |

## Generatsiya vaqti — yarim tundan muddat vaqtiga

Yuqoridagi tuzatishlardan keyin yana bir kamchilik chiqdi: kunlik topshiriqning
muddati o'tib, "kechikdi" bayrog'i tushgach ham **ertangi topshiriq
yaratilmasdi**. Sabab — `next_run_at` mahalliy **yarim tun**ga qo'yilardi
(`build_cron_expr` → `0 0 * * *`), ya'ni yangi nusxa faqat 00:00 dan keyin
paydo bo'lardi. Muddat o'tgan payt bilan yarim tun orasida ijrochida
"keyingi" topshiriq umuman yo'q edi.

Endi: **generatsiya vaqti = joriy nusxaning muddati**.

```
kunlik 20:00:
  30-iyul 20:00 muddati o'tdi  →  darhol 31-iyul 20:00 li topshiriq yaratiladi
  next_run_at = 31-iyul 20:00  →  o'sha payt 1-avgust nusxasi yaratiladi ...
```

`next_generation_at()` = `first_occurrence_deadline()` (bir xil moment,
nom orqali maqsad ajratilgan). O'zgargan joylar:

| Joy | Ilgari | Endi |
|---|---|---|
| `tasks/api.py` (task + recurrence) | `compute_next_structured` (yarim tun) | `next_generation_at` |
| `recurrences/api.py` (yaratish) | `compute_next_structured` | `next_generation_at` |
| `recurrences/api.py` (yangilash) | `compute_next(cron_expr)` — strukturali qatorni yarim tunga qaytarardi | strukturali bo'lsa `next_generation_at` |
| `recurring.py` (materializatsiya) | deadline = bugungi kun `time_of_day` | `first_occurrence_deadline(rec, now)` = keyingi kelasi vaqt |
| beat jadvali | soatiga bir marta | **15 daqiqada bir** |

> [!note] Kechikkan skanerlash to'planib qolmaydi
> Worker 2 kun o'chiq tursa ham, uyg'onganda faqat **keyingi kelasi** nusxa
> yaratiladi (o'tkazib yuborilgan kunlar navbati emas) — `first_occurrence_deadline`
> har doim hozirgi vaqtdan keyingi momentni beradi.

Jonli tekshiruv (30-iyul 20:29 muddat):

| Topshiriq | Muddati | Avtomatik |
|---|---|---|
| shablon | 30-iyul 20:29 | yo'q |
| yangi nusxa | **31-iyul 20:29** | ha ✅ |

`next_run_at` → 31-iyul 20:29 ga siljidi, zanjir davom etadi.

`task_recurrences.next_run_at` = joriy nusxaning muddati (generatsiya vaqti),
`tasks.deadline` = o'sha nusxaning muddati — ikkisi bir xil moment.

Testlar: `backend/tests/test_task_recurrences.py::TestOccurrenceDeadline`
(5 ta test) va `TestFirstOccurrenceDeadline` (11 ta test), jami 57 passed.

Aloqador: [[Task Flow — Assignment Rules]], [[Task Effort Estimate & Watchdog]]
