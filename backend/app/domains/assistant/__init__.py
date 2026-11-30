# -*- coding: utf-8 -*-
"""AI topshiriq assistenti — hokimning to'g'ridan-to'g'ri yuborishlari.

Oqim:

    hokim (ovoz | matn | fayl)  →  assistant_submissions (o'zgarmas original)
                                →  mavjud Gemini oqimi (prompt o'zgarmagan)
                                →  assistant_drafts (Ko'rib chiqish → Topshiriq tahlili)
                                →  xodim tahrirlaydi va ijrochilarga yo'naltiradi
                                →  mavjud Task yaratish yo'li

Ushbu domen faqat **qo'shimcha**: birorta mavjud jadval, ustun, endpoint yoki
AI prompti o'zgartirilmaydi. Yig'ilishlardan keladigan `ai_task_candidates`
oqimi (Ko'rib chiqish → Navbat) butunlay tegilmagan holda qoladi — u boshqa
manbadan keladi va boshqa hayot siklига ega.
"""
