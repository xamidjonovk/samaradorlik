---
title: Celery — Async Session Per Task
tags: [backend, celery, asyncio, sqlalchemy, bug]
date: 2026-07-30
status: implemented
---

# Celery — Async Session Per Task

## Belgisi

Muddati o'tgan topshiriqlarga **"Kechikdi" bayrog'i qo'yilmasdi**, shu sababli
ular "Kechikkan topshiriqlar" filtriga tushmasdi. Xuddi shu sababdan
eslatmalar (`send_deadline_reminders`) va audio sessiyalarni tozalash ham
vaqti-vaqti bilan yiqilardi.

Worker logi:

```
Task app.celery.tasks.deadline_check.check_overdue_tasks raised unexpected:
InterfaceError("(sqlalchemy.dialects.postgresql.asyncpg.InterfaceError)
<class 'asyncpg.exceptions._base.InterfaceError'>:
cannot perform operation: another operation is in progress")
```

## Sabab

Celery vazifalari sinxron, shuning uchun har biri o'z korutinasini bajarish
uchun **yangi event loop** ochadi:

```python
def _run_async(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()          # ← pool tozalanmaydi
```

`app.shared.db.session.engine` esa modul darajasida — uning asyncpg
ulanishlari **butun jarayonda umumiy**. Lekin asyncpg ulanishi o'zini ochgan
loop'ga bog'langan. Loop yopilgach, ulanish pool'da qoladi va keyingi vazifa
uni **boshqa loop**dan olib ishlatadi:

| Xato | Qachon |
|---|---|
| `cannot perform operation: another operation is in progress` | ulanish eski loop'da yarim ish qoldirgan |
| `Event loop is closed` | ulanish yopilgan loop'ga murojaat qiladi |
| `got Future attached to a different loop` | future boshqa loop'da yaratilgan |

Ya'ni xato **tasodifiy** edi: ba'zi tiklar ishlaydi, ba'zilari yiqiladi.
`audio_reaper.py` da bu allaqachon qo'lda tuzatilgan edi (`engine.dispose()`),
qolgan 12 modulda esa yo'q.

## Yechim

Bitta umumiy runner — `app/shared/celery/asyncio_runner.py`:

```python
def run_async(coro):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.run_until_complete(engine.dispose())   # pool bo'shatiladi
        asyncio.set_event_loop(None)
        loop.close()
```

Pool loop yopilishidan **oldin** bo'shatiladi, demak hech bir ulanish o'zini
yaratgan loop'dan tashqariga chiqmaydi. Narxi — har bir vazifa uchun bitta
qayta ulanish; davriy joblar uchun sezilarsiz.

O'tkazilgan modullar: `deadline_check`, `notifications`, `push`, `recurring`,
`escalation_check`, `estimate_watchdog`, `audit_export`, `analyze_response`,
`stt_worker`, `audio_reaper` (endi umumiy runnerga o'tdi).

> [!note] Uzoq ishlaydigan consumerlar
> `ai_analysis_worker`, `ai_task_agent_worker`, `finalize_worker` — bitta
> loop'ni soatlab ushlab turadigan Kafka consumerlari. Ularda muammo yo'q,
> tegilmadi.

## Tekshiruv

`check_overdue_tasks` qo'lda ishga tushirildi:

```
Task ... check_overdue_tasks succeeded in 0.285s   (ilgari: raised InterfaceError)
```

Muddati o'tgan 5 ta topshiriqning barchasiga `delayed` bayrog'i qo'yildi va
ikkala hisobda ham (`orinbosar`, `qa_boshliq`) API javobida
`active_flags=['delayed']` ko'rinmoqda — ya'ni "Kechikkan topshiriqlar"
filtriga tushadi.

Aloqador: [[Tasks — Delayed Section]],
[[Recurring Tasks — Deadline From Recurrence Time]]
