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

Filtrlar qatorida, "Barcha muhimlik" yonida — **"Kechikkan topshiriqlar"**
tugmasi (boshqa filtrlar bilan bir xil `Select`):

```
[Qidiruv] [Barcha holat] [Barcha muhimlik] [🕘 Kechikkan topshiriqlar] [Barcha bo'lim] ...
                                              ├─ Kechikkan topshiriqlar   (o'chiq — sukut)
                                              ├─ Bajarilmagan (2)
                                              └─ Bajarilgan (0)
```

- **O'chiq holatda** kechikkanlar oddiy ro'yxatga umuman tushmaydi.
- Guruh tanlansa ro'yxat faqat o'sha kechikkanlarni ko'rsatadi; ustida sariq
  chiziq + "Filtrni olib tashlash" tugmasi turadi.
- Topshiriq bajarilganda **Bajarilmagan → Bajarilgan** ga o'tadi, "Kechikdi"
  chipi esa qoladi.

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
- `delayedView` (`DELAYED_OFF` | `DELAYED_PENDING` | `DELAYED_DONE`) —
  filtr holati; `visibleTasks` shu asosda tanlanadi
- `TaskRow`, `TaskMobileCard` — satr/karta renderi qayta ishlatiladi
  (desktop jadval + mobil kartalar), nusxa ko'chirilmagan
- Filtr `resetFilters()` va `activeFilters` hisobiga ham qo'shilgan —
  "Tozalash" uni ham o'chiradi

> [!note] Ajratish joriy sahifa ichida
> Bo'lish server sahifalashdan keyin, mijoz tomonda bo'ladi — filtrlar va
> sahifalash avvalgidek serverda ishlaydi.

Backend o'zgarmadi.

Aloqador: [[Task Flow — Assignment Rules]],
[[Recurring Tasks — Deadline From Recurrence Time]]
