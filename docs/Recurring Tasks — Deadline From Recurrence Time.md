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
     `occurrence_deadline(next_run, tz, time_of_day)`
   - eski xom-cron takrorlanish → `next_run + deadline_offset_hours`
   - takrorlanish yo'q → avvalgidek `business_deadline_default`

> [!note] Foydalanuvchi kiritgan deadline ustuvor
> `body.deadline` berilgan bo'lsa u o'zgarmaydi — avtomatik hisob faqat
> maydon bo'sh bo'lganda ishlaydi.

## Tekshirildi (asliddin stack, `localhost:8081`)

| Kirish | Deadline (UTC) | Mahalliy (Asia/Tashkent) |
|---|---|---|
| kunlik `06:30` | `2026-07-31T01:30:00Z` | 31-iyul 06:30 ✅ |
| haftalik dushanba `18:45` | `2026-08-03T13:45:00Z` | 3-avgust (dushanba) 18:45 ✅ |
| oylik 10-kun `09:00` | `2026-08-10T04:00:00Z` | 10-avgust 09:00 ✅ |
| aniq deadline berilgan | `2026-08-15T10:00:00Z` | o'zgarmadi ✅ |
| takrorlanmaydigan (regressiya) | `2026-08-04T13:00:00Z` | ish kalendari, avvalgidek ✅ |

`task_recurrences.next_run_at` = mahalliy yarim tun (generatsiya vaqti),
`tasks.deadline` = o'sha kun `time_of_day` — ikkisi mos.

Testlar: `backend/tests/test_task_recurrences.py::TestOccurrenceDeadline`
(5 ta yangi test), jami 46 passed.

Aloqador: [[Task Flow — Assignment Rules]], [[Task Effort Estimate & Watchdog]]
