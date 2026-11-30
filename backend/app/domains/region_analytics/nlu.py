# -*- coding: utf-8 -*-
"""Ovozli/matnli so'rovlar uchun NLU: hudud + ko'rsatkich + niyat aniqlash.

Lotin/kirill aralash so'rovlarni qo'llaydi, fuzzy matching (difflib) bilan
ovozdan noto'g'ri yozilgan so'zlarni ham ushlaydi.
"""
import difflib
import re

CYR2LAT = [
    ("ў", "o'"), ("ғ", "g'"), ("ш", "sh"), ("ч", "ch"), ("қ", "q"), ("ҳ", "h"),
    ("ё", "yo"), ("ю", "yu"), ("я", "ya"), ("ж", "j"), ("ц", "ts"), ("э", "e"),
    ("а", "a"), ("б", "b"), ("в", "v"), ("г", "g"), ("д", "d"), ("е", "e"),
    ("з", "z"), ("и", "i"), ("й", "y"), ("к", "k"), ("л", "l"), ("м", "m"),
    ("н", "n"), ("о", "o"), ("п", "p"), ("р", "r"), ("с", "s"), ("т", "t"),
    ("у", "u"), ("ф", "f"), ("х", "x"), ("ъ", ""), ("ь", ""), ("ы", "i"), ("щ", "sh"),
]


def to_lat(s: str) -> str:
    s = s.lower()
    for c, l in CYR2LAT:
        s = s.replace(c, l)
    return s


def simplify(s: str) -> str:
    """taqqoslash uchun: lotinga, apostrof/defislarni olib tashlash."""
    s = to_lat(s)
    s = s.replace("'", "").replace("’", "").replace("`", "").replace("-", " ")
    s = s.replace("x", "h")  # x/h chalkashligi (oxangaron/ohangaron)
    return re.sub(r"\s+", " ", s).strip()


# hudud nomi variantlari (simplify qilingan holda solishtiriladi)
TERRITORY_ALIASES = {
    "angren": ["angren"],
    "bekobod shahri": ["bekobod shahar", "bekobod shahri", "bekabad shahar"],
    "bekobod tumani": ["bekobod tuman", "bekobod rayon", "bekabad tuman"],
    "olmaliq": ["olmaliq", "almalik", "olmalik"],
    "ohangaron shahri": ["ohangaron shahar", "ohangaron shahri", "ahangaran shahar"],
    "ohangaron tumani": ["ohangaron tuman", "ahangaran tuman"],
    "nurafshon": ["nurafshon", "nurafshan"],
    "chirchiq": ["chirchiq shahar", "chirchiq shahri", "chirchik"],
    "boka": ["boka", "buka", "bo ka"],
    "bostonliq": ["bostonliq", "bustonlik", "bostanlik", "boston"],
    "qibray": ["qibray", "kibray", "qibrai"],
    "quyi chirchiq": ["quyi chirchiq", "kuyi chirchik"],
    "oqqorgon": ["oqqorgon", "akkurgan", "oqqurgon", "okkurgan"],
    "parkent": ["parkent"],
    "piskent": ["piskent", "pskent"],
    "orta chirchiq": ["orta chirchiq", "urta chirchik"],
    "yuqori chirchiq": ["yuqori chirchiq", "yukori chirchik"],
    "yangiyol": ["yangiyol", "yangiyul", "jangijul"],
}

# mavzu kalit so'zlari -> (topic, ko'rsatkich nomidagi qidiruv iboralari - kirill)
TOPIC_KEYWORDS = {
    "demography": (
        ["aholi", "demografiya", "tugilish", "yosh tarkibi", "erkak", "ayol", "umr"],
        ["Жами аҳоли сони", "Шаҳар аҳолиси", "Қишлоқ аҳолиси", "Ўртача умр"],
    ),
    "employment": (
        ["ish", "bandlik", "ishsizlik", "mehnat", "maosh", "oylik", "ish haqi", "band"],
        ["Иш билан бандлар", "Расмий ишсизлик", "Ўртача ойлик маош", "Меҳнат ресурслари"],
    ),
    "migration": (
        ["migratsiya", "kochib", "migrant", "otkazma"],
        ["Кўчиб келганлар", "Кўчиб кетганлар", "Миграция сальдоси", "Ташқи меҳнат миграцияси"],
    ),
    "education": (
        ["talim", "maktab", "bogcha", "mtm", "oquvchi", "kollej", "oliy", "universitet", "oqituvchi"],
        ["Мактабгача таълим", "МТМ қамрови", "Умумий ўрта таълим мактаблари", "Умумий ўқувчилар сони", "Олий таълимда ўқийдиганлар"],
    ),
    "health": (
        ["soglik", "shifoxona", "vrach", "shifokor", "tibbiyot", "kasalxona", "poliklinika"],
        ["Шифохоналар сони", "Врачлар сони", "1000 кишига врачлар", "Ўринлар сони", "Ўрта тиббий ходимлар"],
    ),
    "poverty": (
        ["kambagal", "nafaqa", "ijtimoiy himoya", "nogiron", "kambagallik"],
        ["Камбағаллик даражаси", "Ижтимоий нафақа олувчилар", "Болалар нафақаси", "Ногиронлар сони"],
    ),
    "industry": (
        ["sanoat", "ishlab chiqarish", "zavod", "korxona", "fabrika"],
        ["Саноат ишлаб чиқариш ҳажми", "Саноат ўсиш суръати", "Йирик корхоналар сони", "Саноатда банд ишчилар"],
    ),
    "agriculture": (
        ["qishloq hojaligi", "fermer", "dehqon", "galla", "paxta", "sabzavot", "meva", "chorva", "qoramol", "agrar", "hosil"],
        ["Қ/х ялпи маҳсулоти", "Ғалла ҳосили", "Сабзавот ва полиз", "Мева ва узум", "Қорамол бош сони", "Фермер хўжаликлари"],
    ),
    "investment": (
        ["investitsiya", "eksport", "import", "xorijiy", "loyiha", "sarmoya"],
        ["Инвестициялар жами", "Маҳсулот ва хизматлар экспорти", "Импорт ҳажми", "Жами жалб этилган инвестиция", "Амалдаги инвестиция лойиҳалари"],
    ),
    "business": (
        ["tadbirkor", "biznes", "mchj", "firma", "korxonalar"],
        ["Жами фаол корхоналар", "Кичик бизнес субъектлари", "Янги ташкил этилган корхоналар", "Якка тартибдаги тадбиркорлар"],
    ),
    "budget": (
        ["byudjet", "soliq", "daromad", "harajat", "kredit", "moliya"],
        ["Маҳаллий бюджет даромади", "Маҳаллий бюджет харажати", "Солиқ тушумлари", "Банк кредит портфели"],
    ),
    "water": (
        ["suv", "kanal", "ichimlik", "sugorish", "sugoriladigan"],
        ["Ичимлик суви қамрови", "Сув йўқотишлар коэффициенти", "Каналлар жами узунлиги", "Суғориш учун сув таъминоти"],
    ),
    "transport": (
        ["yol", "transport", "avtomobil", "temir yol", "asfalt"],
        ["Умумий йўл тармоғи узунлиги", "Транспорт воситалари жами", "— шундан асфальт қопламали"],
    ),
    "energy": (
        ["elektr", "energiya", "gaz", "internet", "aloqa"],
        ["Электр таъминоти қамрови", "Электр узилишлари ўртача", "Газ таъминоти қамрови", "Интернет қамрови"],
    ),
    "ecology": (
        ["ekologiya", "harorat", "iqlim", "yogin", "chang", "havo"],
        ["Ўртача йиллик ҳарорат", "Йиллик ёғингарчилик", "Чанг-тўзон кунлари"],
    ),
    "digital": (
        ["it", "ay ti", "raqamli", "startap", "innovatsiya", "elektron", "onlayn"],
        ["IT компаниялар сони", "IT соҳасидаги мутахассислар", "Стартаплар сони", "Онлайн давлат хизматлардан фойдаланиш"],
    ),
    "tourism": (
        ["turizm", "turist", "mehmonxona", "sayyoh"],
        ["Туристлар сони", "Туризм ва меҳмонхоналар сони", "Туризм экспорти ҳажми (млн доллар)"],
    ),
    "governance": (
        ["mahalla", "murojaat", "hokimlik", "davlat xizmat"],
        ["МФЙ (маҳалла) сони", "Аҳолидан мурожаатлар сони", "Ҳал этилган мурожаатлар улуши"],
    ),
}

INTENT_PATTERNS = {
    "map": ["harita", "haritada", "karta", "kartada", "xarita"],
    "compare": ["solishtir", "taqqosla", "farq", "qaysi biri", "sravni"],
    "forecast": ["prognoz", "bashorat", "kelajak", "kelgusi", "2026", "2027", "keyingi yil", "buladi", "bo'ladi"],
    "rank": ["reyting", "eng yaxshi", "eng yomon", "eng yuqori", "eng past", "eng kop", "eng katta", "eng kichik", "top", "orin", "qaysi tuman", "qaysi hudud", "qaysi shahar"],
    "overview": ["umumiy", "passport", "pasport", "holat", "barcha", "obzor", "haqida"],
}


def detect(query: str, territories: list, indicators: list) -> dict:
    """
    territories: [{id, name_cyr, name_lat}], indicators: [{id, name_cyr, section_name}]
    -> {intent, territory_ids, topic, indicator_ids}
    """
    q = simplify(query)
    qtok = q.split()

    # --- hududlar ---
    found_t = []
    by_simple = {}
    for alias_key, variants in TERRITORY_ALIASES.items():
        for v in variants:
            by_simple[simplify(v)] = alias_key
    matched_keys = set()
    for n in range(3, 0, -1):  # 3..1 so'zli n-gramlar
        for i in range(len(qtok) - n + 1):
            gram = " ".join(qtok[i:i + n])
            hit = difflib.get_close_matches(gram, by_simple.keys(), n=1, cutoff=0.82)
            if hit:
                matched_keys.add(by_simple[hit[0]])
    for t in territories:
        key_lat = simplify(t["name_lat"])
        for mk in matched_keys:
            mk_first = mk.split()[0]
            if mk_first in key_lat:
                # shahar/tuman farqini tekshirish
                if ("shahri" in mk and "shahri" not in key_lat):
                    continue
                if ("tumani" in mk and "tumani" not in key_lat):
                    continue
                found_t.append(t["id"])
    found_t = list(dict.fromkeys(found_t))

    # --- mavzu ---
    topic, topic_score = None, 0
    for tp, (kws, _) in TOPIC_KEYWORDS.items():
        score = 0
        for kw in kws:
            kws_s = simplify(kw)
            if " " in kws_s:
                if kws_s in q:
                    score += len(kws_s.split()) * 2
            elif any(tok == kws_s or tok.startswith(kws_s) for tok in qtok):
                score += 2
            else:
                for tok in qtok:
                    if len(tok) > 3 and difflib.SequenceMatcher(None, tok, kws_s).ratio() > 0.85:
                        score += 1
        if score > topic_score:
            topic, topic_score = tp, score

    # --- ko'rsatkichlar ---
    ind_ids = []
    if topic:
        wanted = TOPIC_KEYWORDS[topic][1]
        candidates = []
        for w in wanted:
            for ind in indicators:
                if ind["name_cyr"].startswith(w) or w in ind["name_cyr"]:
                    candidates.append(ind)
                    break
        # so'rovda bevosita tilga olingan ko'rsatkich birinchi bo'lsin
        # (masalan, "eksport prognozi" -> Eksport, Investitsiyalar emas)
        stop = {"prognoz", "prognozi", "korsat", "qanday", "qancha", "boyicha", "haqida"}
        qwords = [t for t in qtok if len(t) >= 4 and t not in stop]
        def hit_score(ind):
            name_s = simplify(ind["name_cyr"])
            return sum(1 for t in qwords
                       if t in name_s or any(w.startswith(t[:6]) for w in name_s.split()))
        candidates.sort(key=hit_score, reverse=True)
        ind_ids = [c["id"] for c in candidates]
    # bevosita ko'rsatkich nomi bo'yicha fuzzy qidiruv (mavzu topilmasa)
    if not ind_ids:
        scored = []
        for ind in indicators:
            name_s = simplify(ind["name_cyr"])
            r = difflib.SequenceMatcher(None, q, name_s).ratio()
            inter = len(set(qtok) & set(name_s.split()))
            scored.append((r + inter * 0.2, ind["id"]))
        scored.sort(reverse=True)
        if scored and scored[0][0] > 0.45:
            ind_ids = [i for _, i in scored[:4]]

    # --- niyat ---
    intent = None
    for it, pats in INTENT_PATTERNS.items():
        if any(simplify(p) in q for p in pats):
            intent = it
            break
    if intent is None:
        if len(found_t) >= 2:
            intent = "compare"
        elif len(found_t) == 0 and ind_ids:
            intent = "rank"
        elif found_t and not ind_ids:
            intent = "overview"
        else:
            intent = "trend"
    if intent == "rank" and not ind_ids and topic:
        pass

    return {
        "intent": intent,
        "territory_ids": found_t,
        "topic": topic,
        "indicator_ids": list(dict.fromkeys(ind_ids))[:6],
    }


# ─────────────────────────────────────────────────────────────────────────
# ЯҲМ (GRP) so'rovlarini aniqlash — region_grp_facts jadvali uchun
# ─────────────────────────────────────────────────────────────────────────

# umumiy ЯҲМ signal so'zlari (simplify qilingan holda)
_GRP_TRIGGERS = [
    "yahm", "yalpi hududiy", "yalpi hudud", "grp", "grm",
    "hududiy mahsulot", "yaim ulush", "iqtisodiyot hajmi",
]

# bo'lim -> kalit so'zlar (birinchi mos kelgani tanlanadi)
_GRP_SECTIONS = [
    ("shadow", ["yashirin", "norasmiy iqtisod", "kuzatilmaydigan", "soya iqtisod",
                "yashirin iqtisod", "nakd pul", "kochmas mulk yashirin"]),
    ("investment", ["investitsiya qaytim", "sarmoya qaytim", "1 dollar", "kapital qaytim",
                    "investitsiya samara"]),
    ("cpi", ["inflyatsiya", "istemol narx", "ini", "narx indeks", "deflyator"]),
    ("employment", ["bandlik tarkib", "norasmiy bandlik", "rasmiy bandlik", "migratsiya",
                    "ish bilan band"]),
    ("agri_efficiency", ["gektar", "hosildorlik samara", "isroil", "misr", "ekin maydon samara",
                         "qishloq samaradorlik"]),
    ("efficiency_scores", ["dea", "sfa", "malmkvist", "malmquist", "resurs samaradorlik",
                           "mehnat unumdorlik", "energiya sigim"]),
    ("contribution", ["hissa", "foiz punkt", "f p", "tarmoq hissa", "osishga hissa"]),
    ("composition", ["tarkib", "sektor ulush", "tarmoq ulush", "sanoat ulush", "hizmatlar ulush"]),
    ("growth_targets", ["osish maqsad", "10 foiz osish", "qancha osishi kerak", "maqsad"]),
    ("headline", ["real osish", "real osdi", "nominal osish", "nominal osdi", "yahm osdi",
                  "yahm osish", "iqtisodiyot osdi", "necha foiz osdi", "qancha osdi", "osdi"]),
]


def is_grp_query(q_simple: str) -> bool:
    """Umumiy ЯҲМ so'rovimi yoki aniq ЯҲМ bo'limiga tegishli so'rovmi."""
    if any(t in q_simple for t in _GRP_TRIGGERS):
        return True
    return detect_grp_section(q_simple) is not None


def detect_grp_section(q_simple: str) -> str | None:
    """So'rovga eng mos ЯҲМ bo'limini qaytaradi (topilmasa None)."""
    for section, kws in _GRP_SECTIONS:
        if any(kw in q_simple for kw in kws):
            return section
    return None
