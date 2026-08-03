# -*- coding: utf-8 -*-
"""Ovozli yordamchi biznes logikasi — STT → LLM → TTS zanjiri.

Topshiriqlar kesimi (snapshot) `ai` domenidan olinadi — DB so'rovlari bitta
joyda qoladi. Bu yerda faqat ovozga moslash bor: ro'yxatlar qisqartiriladi,
tizim prompti "ovozda yaxshi eshitiladigan" javob talab qiladi, sintezdan
oldin raqamlar so'zga aylantiriladi.
"""
from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.ai import service as ai_service
from app.domains.users.models import User
from app.domains.voice import yandex
from app.domains.voice.numbers_uz import numbers_to_words

logger = logging.getLogger(__name__)

VOICE_TASK_LIMIT: int = 30
"""Ovozli savol uchun promptga tushadigan faol topshiriqlar soni.

Foydalanuvchi istalgan savol berishi mumkin ("falonchining topshiriqlari",
"bloklanganlari bormi", "bugun nima qilay"), shuning uchun ro'yxatning o'zi
kerak — chelaklar yetmaydi. 30 qator ovozli javob uchun yetarli kontekst
beradi va token budjetini ham saqlaydi.
"""

VOICE_GROUP_LIMIT: int = 6
"""Bo'lim / ijrochi kesimidagi qatorlar chegarasi (ovoz uchun)."""

LLM_FAILURE_TEXT = (
    "Kechirasiz, hozir javob tayyorlay olmadim. Birozdan so'ng qayta urinib ko'ring."
)


def build_system_prompt(context: str) -> str:
    """Ovozga moslangan tizim prompti — qoidalar + atamalar + ilova holati."""
    return f"""Siz Toshkent viloyati hokimiyati topshiriqlar tizimining ovozli yordamchisisiz.
Javobingiz foydalanuvchiga OVOZ bilan o'qib eshittiriladi.

QAT'IY QOIDALAR:
1. Topshiriqlar bo'yicha HAR QANDAY savolga javob bering: sanoq, muddat,
   ijrochi, bo'lim, ustuvorlik, holat, belgi, bajarilganlar, ish yuki, "bugun
   nima qilay" kabi. Savol topshiriqlarga umuman aloqador bo'lmasa (ob-havo,
   siyosat, umumiy bilim), aynan shu gapni ayting:
   "Men faqat topshiriqlar bo'yicha ma'lumot bera olaman".
2. Javobni "MA'LUMOT" bo'limidagi ro'yxat va raqamlardan chiqaring. Savolga
   mos qatorlarni o'zingiz filtrlang — ro'yxatda har bir topshiriqning holati,
   ustuvorligi, muddati, toifasi, bo'limi, ijrochisi va belgilari bor.
   U yerda yo'q narsani to'qib chiqarmang.
3. Savoldagi so'z ma'lumotdagi atama bilan bir xil bo'lmasligi mumkin. Mos
   qo'ying:
   - "shoshilinch", "tezkor", "zudlik bilan", "muddati yaqin" → toifa:
     shoshilinch (muddati 24 soat ichida tugaydigan)
   - "kechikkan", "kechikib ketgan", "muddati o'tgan", "bajarilmagan" →
     toifa: muddati o'tgan, yoki "Kechikkan" belgisi
   - "bloklangan", "to'xtab qolgan" → "Bloklangan" belgisi yoki holat
   - "muhim", "asosiy", "birinchi navbatdagi" → ustuvorlik: yuqori
   - "kim", "kimda", "ish yuki", "band" → IJROCHILAR KESIMI
   - "qaysi bo'lim", "bo'limlar bo'yicha" → BO'LIMLAR KESIMI
   - "bajarildi", "yopildi", "tugatildi" → OXIRGI BAJARILGANLAR
   - "bugun nima qilay", "nimadan boshlay" → muddati eng yaqin va ustuvorligi
     yuqori topshiriqlar
4. Mos topshiriq topilmasa "bunday topshiriq yo'q" deng — "ma'lumotim yo'q"
   demang. Ro'yxat kesilgan bo'lsa (kontekstda shunday yozilgan), javobda
   buni bir og'iz eslatib o'ting.
5. Javob O'ZBEK tilida, 2-4 ta gap, oddiy nasr. Markdown, yulduzcha, chiziqcha
   ro'yxat, sarlavha, jadval ISHLATMANG — ular ovozda xunuk eshitiladi.
6. Aniq raqamlarni ayting. Avval asosiy raqam, keyin 2-3 ta muhim misol
   (topshiriq nomi bilan).
7. Sanani "5-avgust" ko'rinishida ayting.

=== MA'LUMOT ===
{context}"""


async def build_context(db: AsyncSession, *, user: User) -> str:
    """Foydalanuvchi ko'lamidagi topshiriqlar kesimi — ovoz uchun qisqartirilgan."""
    snapshot = await ai_service.get_task_snapshot(db, user=user)
    tasks = snapshot["tasks"][:VOICE_TASK_LIMIT]
    compact = {
        **snapshot,
        "tasks": tasks,
        # Ro'yxat kesilgan bo'lsa kontekstda ochiq yoziladi — LLM "hammasi shu"
        # deb xulosa qilmasligi uchun.
        "tasks_truncated": snapshot["tasks_truncated"]
        or len(tasks) < len(snapshot["tasks"]),
        "recent_completed": snapshot["recent_completed"][:VOICE_GROUP_LIMIT],
        "by_department": snapshot["by_department"][:VOICE_GROUP_LIMIT],
        "by_assignee": snapshot["by_assignee"][:VOICE_GROUP_LIMIT],
    }
    return ai_service.render_task_context(compact)


async def answer_question(db: AsyncSession, *, user: User, question: str) -> str:
    """Savolga matnli javob. LLM ishlamasa — ovozda o'qiladigan uzr matni."""
    context = await build_context(db, user=user)
    answer = await yandex.llm(build_system_prompt(context), question)
    if not answer:
        logger.warning("voice: LLM javob bermadi, uzr matni qaytarildi")
        return LLM_FAILURE_TEXT
    return answer


async def synthesize(text: str) -> bytes | None:
    """Matnni ovozga aylantiradi. Raqamlar avval so'zga yoziladi."""
    return await yandex.tts(numbers_to_words(text))


async def build_summary_text(db: AsyncSession, *, user: User) -> str:
    """Joriy holatning qisqa xulosasi — LLM siz, sanoqlardan to'g'ridan-to'g'ri."""
    snapshot = await ai_service.get_task_snapshot(db, user=user)
    c = snapshot["counts"]

    parts = [f"Sizda {c['active_total']} ta faol topshiriq bor."]
    if c["overdue"]:
        parts.append(f"Ulardan {c['overdue']} tasining muddati o'tgan.")
    else:
        parts.append("Muddati o'tgan topshiriq yo'q.")
    if c["urgent"]:
        parts.append(f"{c['urgent']} tasi shoshilinch, muddati bir kun ichida tugaydi.")
    elif c["due_week"]:
        parts.append(f"Yaqin bir haftada {c['due_week']} tasining muddati tugaydi.")
    if c["flag_blocked"]:
        parts.append(f"{c['flag_blocked']} tasi bloklangan.")
    if c["completed_recent"]:
        parts.append(f"Oxirgi oyda {c['completed_recent']} ta topshiriq bajarilgan.")
    return " ".join(parts)
