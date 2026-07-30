---
title: Task Flow — Close and Approve Audit
tags: [backend, frontend, tasks, task-flow, bug]
date: 2026-07-31
status: implemented
---

# Task Flow — Close and Approve Audit

Bitta-bitta belgini tuzatish o'rniga, "topshiriq yaratildi → ijrochi yopdi →
yaratuvchi tasdiqladi" zanjiri **to'liq** tekshirildi (23 ta holat) va topilgan
barcha uzilishlar bir yo'la yopildi.

## Topilgan uzilishlar

### 1. Ijrochi yopdi — yaratuvchida tasdiqlash yo'q

"Men bajardim" faqat **ijrochining qatorini** yopardi; topshiriq
`ASSIGNED`/`IN_PROGRESS` da qolib, tasdiqlash raundi ochilmasdi.

**Yechim:** `update_assignee_status` — oxirgi ijrochi yopganda topshiriq
o'zi `IN_REVIEW` ga o'tadi va tasdiqlash raundi ochiladi. Ko'p ijrochili
holatda esa avvalgidek kutadi.

### 2. `ASSIGNED` dagi topshiriqni ko'rikka yuborib bo'lmasdi

`STATUS_TRANSITIONS` da `ASSIGNED → IN_REVIEW` yo'q. Ijrochi "Jarayonda" ni
bosmagan bo'lsa, "Ko'rikka yuborish" **400** qaytarardi — kechikkan topshiriq
esa faqat shu yo'l orqali yopilardi, ya'ni **umuman yopib bo'lmasdi**.

**Yechim:** `update_status` bu holatda qonuniy yo'ldan yuradi:
`ASSIGNED → IN_PROGRESS → IN_REVIEW` (audit ikkalasini yozadi).

### 3. Kechikkanlik 15 daqiqagacha ko'rinmasdi

`DELAYED` bayrog'ini davriy Celery job yozadi (15 daqiqada bir). Unga qadar:

- ro'yxatda `delayed` chipi yo'q → "Kechikkan topshiriqlar" filtriga tushmasdi
- §7 darvozasi ishlamasdi → kechikkan topshiriq sababsiz o'tib ketardi

**Yechim:** `app/domains/tasks/overdue.py` — yagona qoida:

```python
kechikkan = bayroq_qatori_bor OR deadline_o'tgan
```

Bayroq qatori — **yozuv** (bildirishnoma va audit uchun), bu modul esa
**qoida**. Ikkalasi job yetib kelgach bir xil javob beradi.

### 4. Bajarilgach "Kechikdi" chipi yo'qolardi

Ro'yxat kechikkanlarni Bajarilmagan / Bajarilgan ga ajratadi, lekin yakunlangan
topshiriq chipni yo'qotardi va **hech qaysi guruhga tushmasdi**.

**Yechim:** yakunlangan topshiriq uchun qoida `completed_at > deadline`.
Muddatidan oldin yopilgan — kechikkan emas; bekor qilingan va `LOCKED` —
ijrochining qarzi emas.

### 5. Kanbanda tushunarsiz inglizcha xato

Kechikkan kartani "Tekshirishda" ustuniga tortsa, backend'ning inglizcha 400
matni chiqardi. Endi o'zbekcha ogohlantirish: topshiriqni ochib sabab kiritish
kerakligi aytiladi.

## Tekshiruv

E2E (jonli stack, 23 ta tekshiruv — **23/23**):

| Holat | Nima tekshirildi |
|---|---|
| 1 | vaqtida "Men bajardim" → `in_review` → tasdiqlash kutmoqda → tasdiqlandi → `completed` |
| 1b | vaqtida aniq "Ko'rikka yuborish" → xuddi shu zanjir |
| 2 | kechikkan: chip darhol ko'rinadi (ro'yxat + detal), avtomatik ko'rikka o'tmaydi, sababsiz 400, sabab bilan o'tadi, yakunlangach chip saqlanadi |
| 2b | kechikkan, "Jarayonda" bosilmagan — `ASSIGNED` dan to'g'ridan-to'g'ri yopiladi |
| 3 | ikki ijrochi: birinchisi yopganda kutadi, oxirgisi yopganda ko'rikka o'tadi |
| 4 | rad etish → ijrochiga qaytadi |

Birlik testlar: `backend/tests/test_task_overdue.py` (16 ta) — jami **77 passed**.

> [!note] Nega yagona modul
> Ilgari har bir joy o'zicha `has_flag(DELAYED)` so'rardi, natijada bir joyda
> kechikkan, boshqasida yo'q edi. Endi hamma joy `overdue_svc` dan so'raydi:
> serializatsiya, §7 darvozasi va avtomatik ko'rik.

Aloqador: [[Tasks — Delayed Section]], [[Celery — Async Session Per Task]],
[[Task Flow — Assignment Rules]]
