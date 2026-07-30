---
title: Tasks — Delayed Section
tags: [frontend, tasks, ui, delayed]
date: 2026-07-30
status: implemented
---

# Tasks — Delayed Section

Topshiriqlar sahifasida (`/tasks`) kechikkan topshiriqlar endi **oddiy
ro'yxatda ko'rinmaydi** — ular yuqoridagi alohida **"Kechikkan topshiriqlar"**
bo'limida to'planadi.

## Tuzilishi

```
Kechikkan topshiriqlar  [4]        Bajarilmagan: 3 · Bajarilgan: 1   ⌃
├─ Bajarilmagan (3)   ← hali yakunlanmagan kechikkanlar
└─ Bajarilgan  (1)    ← yakunlangan, lekin "Kechikdi" bayrog'i saqlanadi
────────────────────────────────────────────────
oddiy ro'yxat (kechikmaganlar)
```

- Bo'lim sarlavhasi bosilsa yig'iladi/ochiladi (`aria-expanded`), sukut
  bo'yicha **ochiq** — aks holda topshiriqlar yo'qolgandek ko'rinadi.
- Topshiriq bajarilganda **Bajarilmagan → Bajarilgan** ga o'tadi, lekin
  ro'yxatdan yo'qolmaydi va "Kechikdi" chipi qoladi.

## Nega bayroq saqlanadi

`DELAYED` bayrog'i backendda hech qachon tozalanmaydi — `clear_flag` faqat
`BLOCKED` (`tasks/aggregation.py`) va `IRRELEVANT_RESPONSE` (`tasks/api.py`)
uchun chaqiriladi. `deadline_check` esa muddat o'tganda bayroqni qo'yadi
(`app/celery/tasks/deadline_check.py`). Shu sababli UI hech narsa saqlab
qolishi shart emas: `task.active_flags` ichida `delayed` bor-yo'qligi yetarli.

## Guruhlash qoidasi

| Guruh | Shart |
|---|---|
| Bajarilgan | `status ∈ {completed, archived}` |
| Bajarilmagan | qolgan barchasi (`cancelled` ham shu yerda — bekor qilingan bajarilgan emas) |

## Kod

`frontend/src/app/(app)/tasks/page.tsx`:

- `isDelayedTask` / `isDoneTask` / `isOverdueTask` — sof yordamchilar
- `delayedTasks` / `normalTasks` / `delayedPending` / `delayedDone` — `useMemo`
- `TaskRow`, `TaskMobileCard` — satr/karta renderi uch joyda ishlatilgani uchun
  alohida komponentga chiqarildi (nusxa ko'chirish yo'q)
- `DelayedGroup` — guruh sarlavhasi + jadval (desktop) / kartalar (mobil)

> [!note] Ajratish joriy sahifa ichida
> Bo'lish server sahifalashdan keyin, mijoz tomonda bo'ladi — filtrlar va
> sahifalash avvalgidek serverda ishlaydi.

Backend o'zgarmadi.

Aloqador: [[Task Flow — Assignment Rules]],
[[Recurring Tasks — Deadline From Recurrence Time]]
