# -*- coding: utf-8 -*-
"""Tahlil va tavsiyalar dvigateli.

Har bir mavzu bo'yicha jahon tajribasiga asoslangan tavsiyalar bazasi (KB)
va seriya/reyting asosida avtomatik xulosa generatori.
"""

# Mavzu -> jahon tajribasiga asoslangan tavsiyalar.
# trigger: 'low' (ko'rsatkich past/yomonlashsa) yoki 'high' yoki 'any'
WORLD_KB = {
    "poverty": [
        {
            "trigger": "high",
            "title": "Manzilli ijtimoiy yordam (Xitoy tajribasi)",
            "text": "Xitoy 2013–2020 yillarda \"aniq manzilli kambag'allikni qisqartirish\" dasturi bilan 98,99 mln kishini kambag'allikdan chiqardi: har bir oila uchun alohida pasport, sabab tahlili va individual chora (ish o'rni, mikrokredit, ko'chirish). Tumanda kambag'al oilalar reyestrini raqamlashtirib, har biriga mas'ul biriktirish samara beradi.",
        },
        {
            "trigger": "any",
            "title": "Saemaul Undong (Janubiy Koreya)",
            "text": "Janubiy Koreya 1970-yillarda qishloqlarni \"Saemaul Undong\" harakati orqali rivojlantirdi: davlat material beradi (sement, armatura), mahalla o'zi quradi. Natijada 10 yilda qishloq daromadlari 6 barobar oshdi. MFY darajasida kichik infratuzilma tashabbuslarini birgalikda moliyalashtirish modeli qo'llanilishi mumkin.",
        },
    ],
    "employment": [
        {
            "trigger": "low",
            "title": "Dual kasb ta'limi (Germaniya)",
            "text": "Germaniyada yoshlar ishsizligi Yevropadagi eng pastlardan biri (~6%) — sababi dual ta'lim: haftada 3–4 kun korxonada amaliyot, 1–2 kun kollejda nazariya. Tumandagi yirik korxonalar bilan kollej o'rtasida dual shartnomalar joriy etish norasmiy bandlikni kamaytiradi.",
        },
        {
            "trigger": "any",
            "title": "Norasmiy bandlikni rasmiylashtirish (Braziliya, SIMPLES)",
            "text": "Braziliya SIMPLES dasturi orqali mikrobizneslar uchun 8 ta soliqni bitta past stavkali to'lovga birlashtirdi — 2 yilda 5 mln ish o'rni rasmiylashdi. O'zini o'zi band qilganlarni soddalashtirilgan ro'yxatdan o'tkazish va imtiyozli kredit bilan rag'batlantirish samarali.",
        },
    ],
    "education": [
        {
            "trigger": "low",
            "title": "MTM qamrovini oshirish (Finlyandiya modeli)",
            "text": "Finlyandiyada bolalarning 90%+ maktabgacha ta'lim bilan qamrab olingan — bu PISA natijalarining asosi. Davlat-xususiy sheriklik (DXSh) asosida uy-MTM (oilaviy bog'cha) formatini kengaytirish qamrovni tez oshiradi: O'zbekistonda 1 mln+ bola shu format orqali qamrab olingan.",
        },
        {
            "trigger": "any",
            "title": "Smenalikni kamaytirish (Singapur)",
            "text": "Singapur 1980–2000 yillarda maktab smenaligini bosqichma-bosqich bekor qildi — har bir maktabga investitsiya xaritasi va demografik prognoz asosida joy qurildi. Tumanning 7–17 yosh demografik prognoziga bog'lab, yangi sinf xonalari rejasini tuzish kerak.",
        },
    ],
    "health": [
        {
            "trigger": "low",
            "title": "Birlamchi tibbiyotni kuchaytirish (Turkiya)",
            "text": "Turkiya 2003–2013 \"Sog'liqni transformatsiya\" dasturida oilaviy shifokor instituti orqali 1000 kishiga shifokorlar sonini 1,5 dan 1,9 ga oshirdi va onalar o'limini 64% kamaytirdi. Qishloq punktlariga shifokorlarni imtiyozli uy-joy va ustama bilan jalb qilish (\"Sharqiy xizmat\" modeli) samarali.",
        },
        {
            "trigger": "any",
            "title": "Telemeditsina (Estoniya/Hindiston)",
            "text": "Estoniyada retseptlarning 99% elektron, Hindiston eSanjeevani platformasi 100 mln+ onlayn konsultatsiya o'tkazdi. Shifokor taqchil hududlarda viloyat markazi bilan telemeditsina punktlarini yo'lga qo'yish mutaxassis yetishmasligini qoplaydi.",
        },
    ],
    "industry": [
        {
            "trigger": "any",
            "title": "Klaster va maxsus iqtisodiy zonalar (Xitoy SEZ)",
            "text": "Xitoy Shenzhen SEZ tajribasi: infratuzilmasi tayyor maydon + soliq imtiyozi + \"bir darcha\" xizmati = 40 yilda baliqchi qishloqdan 13 mln li megapolis. Tumandagi sanoat zonalarini tayyor kommunikatsiya bilan ta'minlab, lokomotiv investorga yo'naltirish kerak.",
        },
        {
            "trigger": "low",
            "title": "Mahalliylashtirish zanjirlari (Janubiy Koreya)",
            "text": "Koreya yirik korxona atrofida MKB yetkazib beruvchilar halqasini shakllantirdi (Hyundai → 5000+ mahalliy ta'minotchi). Hududdagi yirik korxona (masalan, metallurgiya/sement) atrofida mahalliy kichik biznes uchun subkontrakt yarmarkalarini o'tkazish sanoatni diversifikatsiya qiladi.",
        },
    ],
    "agriculture": [
        {
            "trigger": "any",
            "title": "Aniq dehqonchilik (Niderlandiya)",
            "text": "Niderlandiya AQShdan 270 barobar kichik bo'lib, dunyoda 2-o'rinda agro-eksportchi — tomchilatib sug'orish, issiqxona klasterlari va kooperativlar hisobiga. Suv tanqis tumanlarda har gektardan daromadni oshirish uchun intensiv bog' va issiqxona klasterlariga o'tish maqsadga muvofiq.",
        },
        {
            "trigger": "low",
            "title": "Agrokooperativlar (Daniya)",
            "text": "Daniya sut va go'sht sanoatining 90%+ fermerlar kooperativlariga tegishli — mayda fermer yirik bozorga chiqa oladi. Dehqon xo'jaliklarini qayta ishlash va eksport uchun kooperativlarga birlashtirish qo'shilgan qiymatni hududda qoldiradi.",
        },
    ],
    "investment": [
        {
            "trigger": "any",
            "title": "Investitsiya agentligi modeli (Irlandiya IDA)",
            "text": "Irlandiya IDA agentligi har bir investorga \"bir oyna\" bo'lib xizmat qiladi: tayyor sanoat maydonlari katalogi, 12,5% korporativ soliq, kadrlar tayyorlash granti. Tuman pasporti asosida tayyor investitsiya takliflari (land bank + infratuzilma + kadr) katalogini tuzish FDI ni oshiradi.",
        },
        {
            "trigger": "low",
            "title": "Mahalliy investitsiya muhiti reytingi (Vyetnam PCI)",
            "text": "Vyetnam provinsiyalar raqobatbardoshlik indeksi (PCI) orqali hokimliklarni investor xizmati bo'yicha reytinglaydi — natijada FDI 10 yilda 4x o'sdi. Tumanlararo investitsiya jalb qilish reytingini joriy qilish sog'lom raqobat yaratadi.",
        },
    ],
    "budget": [
        {
            "trigger": "any",
            "title": "Ishtirokchi byudjet (Braziliya, Porto-Alegre)",
            "text": "Porto-Alegre shahri byudjetning bir qismini aholi ovozi bilan taqsimlaydi — natijada soliq intizomi va ishonch oshgan. O'zbekistonning \"Tashabbusli byudjet\" amaliyotini tumanda kengaytirish, g'olib loyihalarni ochiq e'lon qilish to'lov intizomini yaxshilaydi.",
        },
        {
            "trigger": "low",
            "title": "Mahalliy daromad bazasini kengaytirish (Polsha)",
            "text": "Polsha gminalari mulk solig'i va mahalliy yig'imlar ustida keng vakolatga ega — mahalliy byudjet mustaqilligi 50%+. Bo'sh turgan davlat mulklarini inventarizatsiya qilib auksionga chiqarish va mulk solig'i bazasini raqamlashtirish dotatsiyaga qaramlikni kamaytiradi.",
        },
    ],
    "digital": [
        {
            "trigger": "any",
            "title": "E-davlat (Estoniya X-Road)",
            "text": "Estoniyada davlat xizmatlarining 99% onlayn, X-Road ma'lumot almashinuv platformasi yiliga 1400+ yil mehnat vaqtini tejaydi. Tumanda \"raqamli mahalla\" dasturini joriy qilib, murojaatlarning 80%+ ini onlaynga o'tkazish mumkin.",
        },
        {
            "trigger": "low",
            "title": "IT-park filiallari (Hindiston STPI)",
            "text": "Hindiston STPI dasturi kichik shaharlarda 60+ IT-park ochib, eksportni $150 mlrd ga yetkazdi. Tumanda IT-park filiali yoki koworking ochish, yoshlarni IT kasblarga o'qitish (subsidiyalangan kurslar) IT xizmat eksportini boshlaydi.",
        },
    ],
    "water": [
        {
            "trigger": "any",
            "title": "Suv yo'qotishlarini kamaytirish (Daniya/Singapur)",
            "text": "Daniyada quvur yo'qotishlari 7% (dunyoda eng past) — smart hisoblagichlar va bosim zonalash hisobiga; Singapur NEWater bilan suvning 40% ini qayta ishlaydi. Suv yo'qotishi 20%+ bo'lgan tarmoqlarda raqamli monitoring va quvurlarni bosqichma-bosqich yangilash birinchi navbatli investitsiya bo'lishi kerak.",
        },
        {
            "trigger": "low",
            "title": "Tomchilatib sug'orish subsidiyasi (Isroil)",
            "text": "Isroil suvning 90% ini qayta ishlatadi va tomchilatib sug'orish bilan cho'lda agro-eksportchi bo'ldi. Sug'oriladigan yerlarda tomchilatib sug'orishga o'tganlarga subsidiya/imtiyozli kreditni kuchaytirish suv ta'minoti koeffitsientini oshiradi.",
        },
    ],
    "ecology": [
        {
            "trigger": "any",
            "title": "Yashil shahar (Daniya, Kopengagen)",
            "text": "Kopengagen 2025 yilgacha uglerod-neytral bo'lish rejasida shahar daraxtzorlari va velosiped infratuzilmasiga ustuvor mablag' ajratdi. Chang-to'zonli kunlar ko'paygan hududlarda ihota daraxtzorlari va ko'kalamzorlashtirish koeffitsientini majburiy normaga aylantirish kerak.",
        },
    ],
    "tourism": [
        {
            "trigger": "any",
            "title": "Turizm klasteri (Gruziya)",
            "text": "Gruziya 10 yilda turistlar sonini 5x oshirdi: soddalashtirilgan vizalar, qishloq mehmon uylari (guest house) uchun soliq imtiyozlari, yagona milliy brend. Tog'li tumanlar (Bo'stonliq, Parkent) uchun mehmon uylarini litsenziyasiz ro'yxat asosida ishlashiga ruxsat berish ichki turizmni jadal oshiradi.",
        },
    ],
    "migration": [
        {
            "trigger": "any",
            "title": "Qaytgan migrantlar dasturi (Filippin)",
            "text": "Filippin OWWA dasturi qaytgan mehnat migrantlariga biznes-grant va malaka sertifikatlash beradi — jamg'armalar mahalliy biznesga aylanadi. Tashqi migratsiyadan qaytganlar uchun startap-grant va kasb sertifikatlash markazini yo'lga qo'yish migratsiya saldosini yaxshilaydi.",
        },
    ],
    "demography": [
        {
            "trigger": "any",
            "title": "Demografik rejalashtirish (Singapur HDB)",
            "text": "Singapur HDB uy-joy dasturi aholi prognoziga qat'iy bog'langan — har yangi mavze maktab, bog'cha va poliklinika bilan birga quriladi. Aholi o'sishi 2%+ bo'lgan tumanlarda ijtimoiy infratuzilma quvvatini 5 yillik demografik prognoz bilan sinxron rejalashtirish shart.",
        },
    ],
    "prices": [
        {
            "trigger": "high",
            "title": "Bufer zaxira intervensiyasi (Xitoy/Hindiston)",
            "text": "Xitoy cho'chqa go'shti narxi keskin oshganda davlat zaxirasidan bozorga chiqarib narxni 2-3 haftada barqarorlashtiradi; Hindiston piyoz uchun 'buffer stock' (300 ming tonna) saqlaydi va narx sakraganda auksion orqali sotadi. Tez qimmatlashayotgan mahsulot bo'yicha viloyat zaxira fondidan intervensiya yoki qo'shni hududlardan yetkazib berishni tezlashtirish kerak.",
        },
        {
            "trigger": "high",
            "title": "Narx zanjiri shaffofligi (Turkiya 'Hal' tizimi)",
            "text": "Turkiya ulgurji bozorlarda elektron ro'yxat ('Hal qayd tizimi') joriy qilib, dala-do'kon narx farqini monitoring qiladi — vositachi ustamasi 2 barobar qisqargan. Tuman bozorlarida dehqondan-peshtaxtagacha narx zanjirini haftalik taqqoslab, asossiz ustama bo'g'inini aniqlash lozim.",
        },
        {
            "trigger": "any",
            "title": "Fyuchers va kontraktatsiya (AQSh/Qozog'iston)",
            "text": "AQShda fermerlar hosilning 60-70% ini oldindan fyuchers bilan sotadi — narx riski sug'urtalanadi. Mavsumiy keskin tushadigan mahsulotlar (pomidor, bodring) bo'yicha qayta ishlash korxonalari bilan oldindan kontraktatsiya tizimi dehqonni ham, iste'molchini ham himoya qiladi.",
        },
        {
            "trigger": "low",
            "title": "Sovuq omborlar tarmog'i (Niderlandiya/Hindiston)",
            "text": "Hindiston 'PM Kisan Sampada' dasturida sovuq omborlar quvvatini 2 barobar oshirib, meva-sabzavot isrofini 30% dan 12% ga tushirdi — mavsumlararo narx tebranishi keskin kamaydi. Narxi mavsumda 50%+ tebranadigan mahsulotlar uchun tumanlarda sovuq ombor quvvatlarini kengaytirish kerak.",
        },
    ],
    "transport": [
        {
            "trigger": "any",
            "title": "Yo'l fondini saqlash (Yaponiya)",
            "text": "Yaponiyada yo'llarning 95%+ normativ holatda — sababi \"qurish emas, saqlash\" tamoyili: profilaktik ta'mir jami xarajatning 40% i. Asfalt qoplama foizini ushlab turish uchun yillik profilaktik ta'mir rejasini transport oqimi sensorlari bilan bog'lash samarali.",
        },
    ],
    "energy": [
        {
            "trigger": "any",
            "title": "Quyosh energetikasi (Marokash/Hindiston)",
            "text": "Marokash Noor majmuasi va Hindiston quyosh parklari davlat yer ajratib, xususiy investor qurish modelida ishlaydi. Elektr uzilishlari yuqori tumanlarda davlat binolari tomlariga quyosh panellari (PPA modeli) o'rnatish tarmoq yukini kamaytiradi.",
        },
    ],
}

# blok/bo'lim -> mavzu kaliti
SECTION_TOPIC = {
    "АҲОЛИ ТАРКИБИ": "demography",
    "МЕҲНАТ РЕСУРСЛАРИ ВА БАНДЛИК": "employment",
    "МИГРАЦИЯ": "migration",
    "ТАЪЛИМ ТИЗИМИ": "education",
    "СОҒЛИҚНИ САҚЛАШ": "health",
    "КАМБАҒАЛЛИК ВА ИЖТИМОИЙ ҲИМОЯ": "poverty",
    "УМУМИЙ ИҚТИСОДИЙ КЎРСАТКИЧЛАР": "investment",
    "САНОАТ": "industry",
    "ҚИШЛОҚ ХЎЖАЛИГИ": "agriculture",
    "ТАДБИРКОРЛИК ВА КИЧИК БИЗНЕС": "employment",
    "МОЛИЯВИЙ КЎРСАТКИЧЛАР": "budget",
    "ЕР ФОНДИ ВА ГЕОГРАФИК ЎРИН": "agriculture",
    "СУВ РЕСУРСЛАРИ": "water",
    "ТРАНСПОРТ ИНФРАСТРУКТУРАСИ": "transport",
    "ЭНЕРГЕТИКА ВА КОММУНИКАЦИЯ": "energy",
    "ИҚЛИМ ВА ЭКОЛОГИЯ": "ecology",
    "ДАВЛАТ БОШҚАРУВИ": "digital",
    "ИНВЕСТИЦИЯ МУҲИТИ": "investment",
    "ИННОВАЦИЯ ВА РАҚАМЛИ ИҚТИСОДИЁТ": "digital",
}

# ko'rsatkich uchun "past qiymat yomonmi?" — ko'pchiligi uchun o'sish yaxshi,
# bular uchun esa pasayish yaxshi:
LOWER_IS_BETTER_HINTS = (
    "ишсизлик", "камбағаллик", "узилиш", "йўқотиш", "қийин ҳолат", "норасмий",
    "тугатган", "муддати ўтган", "чанг-тўзон", "деградация", "сменность",
)


def lower_is_better(name_cyr: str) -> bool:
    low = name_cyr.lower()
    return any(h in low for h in LOWER_IS_BETTER_HINTS)


def topic_for_section(section_name: str) -> str:
    if not section_name:
        return "investment"
    for key, topic in SECTION_TOPIC.items():
        if key in section_name.upper():
            return topic
    return "investment"


def recommendations_for(topic: str, status: str = "any", limit: int = 2) -> list:
    """status: 'low'|'high'|'any' — ko'rsatkich holatiga mos tavsiyalar."""
    items = WORLD_KB.get(topic, [])
    ranked = sorted(items, key=lambda r: 0 if r["trigger"] == status else (1 if r["trigger"] == "any" else 2))
    return [{"title": r["title"], "text": r["text"]} for r in ranked[:limit]]


def fmt(v):
    if v is None:
        return "—"
    if abs(v) >= 1000:
        return f"{v:,.0f}".replace(",", " ")
    if abs(v) >= 100:
        return f"{v:,.1f}"
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def analyze_series(name: str, unit: str, points: list, rank: int = None,
                   total: int = None, lib: bool = False) -> list:
    """Bir seriya bo'yicha matnli xulosalar ro'yxati."""
    pts = [(y, v) for y, v in points if v is not None]
    notes = []
    if len(pts) < 2:
        return notes
    first_y, first_v = pts[0]
    last_y, last_v = pts[-1]
    if first_v and first_v != 0:
        ch = (last_v - first_v) / abs(first_v) * 100
        direction = "oshdi" if ch > 0 else "kamaydi"
        notes.append(f"{first_y}–{last_y} yillarda {fmt(abs(ch))}% ga {direction} ({fmt(first_v)} → {fmt(last_v)} {unit or ''})".strip())
    if len(pts) >= 3:
        prev_v = pts[-2][1]
        if prev_v:
            yoy = (last_v - prev_v) / abs(prev_v) * 100
            if abs(yoy) >= 15:
                notes.append(f"Oxirgi yilda keskin o'zgarish: {'+' if yoy>0 else ''}{fmt(yoy)}% (e'tibor talab qiladi)")
    if rank is not None and total:
        good = (rank <= 3) if not lib else (rank >= total - 2)
        tail = "yetakchilar qatorida" if good else ("ortda qolmoqda" if (rank >= total - 2 if not lib else rank <= 3) else "o'rta guruhda")
        notes.append(f"Viloyatdagi {total} hudud ichida {rank}-o'rin — {tail}")
    return notes
