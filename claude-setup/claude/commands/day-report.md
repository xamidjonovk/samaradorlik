---
description: Kunlik hisobot (Uzbek, latin) — day_by_day/{YYYY-MM-DD}.txt
argument-hint: [YYYY-MM-DD] (bo'sh bo'lsa — bugun)
---

Sana: $ARGUMENTS (bo'sh bo'lsa bugungi sana).

Manba (faqat shu ikkisi, taxmin qo'shma):
```bash
git log --since="<sana> 00:00" --until="<sana> 23:59" --pretty=format:"%h %s" --stat
bd list --status closed --updated-since <sana>
```

`./day_by_day/{YYYY-MM-DD}.txt` fayliga yoz (mavjud bo'lsa ustiga yoz), aynan shu formatda:

```
Sana: {YYYY-MM-DD}
Kunlik hisobot

{2-4 gap: kun davomida nima qilinganining sof, jonli o'zbek tilidagi xulosasi.
Texnik jargonsiz, rahbar o'qiy oladigan darajada.}

Bajarilgan ishlar:
{Modul nomi} - {shu modulda aynan nima qilindi, 1-2 gap}
{Modul nomi} - {...}
```

Qoidalar: kuniga bitta fayl; commit bo'lmagan modulni yozma; "refactor" kabi
quruq so'zlar emas, natijani yoz (masalan: "kechikkan topshiriqlar filtri qo'shildi").
