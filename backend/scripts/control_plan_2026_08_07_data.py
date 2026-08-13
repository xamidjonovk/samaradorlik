"""Manual seed data for the 2026-08-07 regional control plan.

The source DOCX says that it contains 32 tasks, but its table has 31 actual
task rows: 7 for Ohangaron city, 13 for Ohangaron district, and 11 for Angren
city.  The seed deliberately mirrors the table rows instead of inventing the
missing 32nd task.

The 22 regional departments come from the official Toshkent-region gov.uz
listing. Mayor names and available contacts were checked against each official
leadership page; where a leadership page had no data, the latest 2026 official
gov.uz announcement was used.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from enum import Enum
from zoneinfo import ZoneInfo


PARENT_DEPARTMENT_CODE = "SUB_HEAD"
CREATOR_DEPARTMENT_CODE = "HEAD_ZAM"
DEFAULT_PASSWORD = "12345678"
CONTROL_PLAN_TAG = "nazorat-reja-2026-08-07"
TASK_TITLE_MAX_LENGTH = 120
TASK_SOURCE_DEFAULT_NAME = "O. Tursunov"
TASK_SOURCE_NORMALIZED_NAME = "o.tursunov"
TASHKENT_TIMEZONE = ZoneInfo("Asia/Tashkent")
SUPERVISOR_USERNAMES = ("jorayev", "bexruzi")


@dataclass(frozen=True)
class DepartmentSeed:
    code: str
    name: str


@dataclass(frozen=True)
class MayorSeed:
    username: str
    email: str
    phone: str | None
    full_name: str
    department_code: str
    job_title: str


class DeadlineKind(str, Enum):
    AUGUST_14 = "august_14"
    TWO_DAYS = "two_days"
    THREE_DAYS = "three_days"
    ONE_WEEK = "one_week"
    TWO_WEEKS = "two_weeks"
    UNSPECIFIED = "unspecified"
    PERMANENT = "permanent"


@dataclass(frozen=True)
class TaskSeed:
    department_code: str
    content: str
    deadline_kind: DeadlineKind


DEPARTMENTS = (
    DepartmentSeed(code="OHANGARON_SHAHAR", name="Ohangaron shahar hokimligi"),
    DepartmentSeed(code="OHANGARON_TUMAN", name="Ohangaron tuman hokimligi"),
    DepartmentSeed(code="ANGREN_SHAHAR", name="Angren shahar hokimligi"),
    DepartmentSeed(code="BEKOBOD_SHAHAR", name="Bekobod shahar hokimligi"),
    DepartmentSeed(code="BEKOBOD_TUMAN", name="Bekobod tuman hokimligi"),
    DepartmentSeed(code="BOKA_TUMAN", name="Bo'ka tuman hokimligi"),
    DepartmentSeed(code="BOSTONLIQ_TUMAN", name="Bo'stonliq tuman hokimligi"),
    DepartmentSeed(code="CHINOZ_TUMAN", name="Chinoz tuman hokimligi"),
    DepartmentSeed(code="CHIRCHIQ_SHAHAR", name="Chirchiq shahar hokimligi"),
    DepartmentSeed(code="NURAFSHON_SHAHAR", name="Nurafshon shahar hokimligi"),
    DepartmentSeed(code="OLMALIQ_SHAHAR", name="Olmaliq shahar hokimligi"),
    DepartmentSeed(code="OQQORGON_TUMAN", name="Oqqo'rg'on tuman hokimligi"),
    DepartmentSeed(code="PARKENT_TUMAN", name="Parkent tuman hokimligi"),
    DepartmentSeed(code="PISKENT_TUMAN", name="Piskent tuman hokimligi"),
    DepartmentSeed(code="QUYI_CHIRCHIQ_TUMAN", name="Quyi Chirchiq tuman hokimligi"),
    DepartmentSeed(code="QIBRAY_TUMAN", name="Qibray tuman hokimligi"),
    DepartmentSeed(code="TOSHKENT_TUMAN", name="Toshkent tuman hokimligi"),
    DepartmentSeed(code="YANGIYOL_SHAHAR", name="Yangiyo'l shahar hokimligi"),
    DepartmentSeed(code="YANGIYOL_TUMAN", name="Yangiyo'l tuman hokimligi"),
    DepartmentSeed(code="YUQORI_CHIRCHIQ_TUMAN", name="Yuqori Chirchiq tuman hokimligi"),
    DepartmentSeed(code="ZANGIOTA_TUMAN", name="Zangiota tuman hokimligi"),
    DepartmentSeed(code="ORTA_CHIRCHIQ_TUMAN", name="O'rta Chirchiq tuman hokimligi"),
)


MAYORS = (
    MayorSeed(
        username="shoqosimov",
        email="shoqosimov@hokimiyat.uz",
        phone="+998716451009",
        full_name="Shoqosimov Sadriddin Shoqosim o'g'li",
        department_code="OHANGARON_SHAHAR",
        job_title="Ohangaron shahar hokimi",
    ),
    MayorSeed(
        username="norqobilov",
        email="norqobilov@hokimiyat.uz",
        phone="+998909625981",
        full_name="Norqobilov Bahromjon Turayevich",
        department_code="OHANGARON_TUMAN",
        job_title="Ohangaron tumani hokimi",
    ),
    MayorSeed(
        username="rayimov",
        email="rayimov@hokimiyat.uz",
        phone="+998937007003",
        full_name="Rayimov Alisher Abdumalikovich",
        department_code="ANGREN_SHAHAR",
        job_title="Angren shahar hokimi",
    ),
    MayorSeed(
        username="ismailov",
        email="ismailov@hokimiyat.uz",
        phone="+998715147771",
        full_name="Ismailov Narimonjon No'monovich",
        department_code="BEKOBOD_SHAHAR",
        job_title="Bekobod shahar hokimi",
    ),
    MayorSeed(
        username="nizomiddinov",
        email="nizomiddinov@hokimiyat.uz",
        phone="+998559021000",
        full_name="Nizomiddinov Zaynilobiddin Shahobbidinovich",
        department_code="BEKOBOD_TUMAN",
        job_title="Bekobod tumani hokimi",
    ),
    MayorSeed(
        username="isakulov",
        email="isakulov@hokimiyat.uz",
        phone="+998715736030",
        full_name="Isakulov Sardor Dadajonovich",
        department_code="BOKA_TUMAN",
        job_title="Bo'ka tumani hokimi",
    ),
    MayorSeed(
        username="axmedov",
        email="axmedov@hokimiyat.uz",
        phone="+998717422586",
        full_name="Axmedov Jo'rabek Ilxomovich",
        department_code="BOSTONLIQ_TUMAN",
        job_title="Bo'stonliq tumani hokimi",
    ),
    MayorSeed(
        username="salixov",
        email="salixov@hokimiyat.uz",
        phone="+998559030771",
        full_name="Salixov Sherzod Abduxakimovich",
        department_code="CHINOZ_TUMAN",
        job_title="Chinoz tumani hokimi",
    ),
    MayorSeed(
        username="abduraximov",
        email="abduraximov@hokimiyat.uz",
        phone="+998717163825",
        full_name="Abduraximov Muratjon Kamildjonovich",
        department_code="CHIRCHIQ_SHAHAR",
        job_title="Chirchiq shahar hokimi",
    ),
    MayorSeed(
        username="xamdamov",
        email="xamdamov@hokimiyat.uz",
        phone="+998559027437",
        full_name="Xamdamov Qobil Murodqulovich",
        department_code="NURAFSHON_SHAHAR",
        job_title="Nurafshon shahar hokimi",
    ),
    MayorSeed(
        username="meliyev",
        email="meliyev@hokimiyat.uz",
        phone=None,
        full_name="Meliyev Barhayot Baxtiyorjonovich",
        department_code="OLMALIQ_SHAHAR",
        job_title="Olmaliq shahar hokimi",
    ),
    MayorSeed(
        username="bobolov",
        email="bobolov@hokimiyat.uz",
        phone="+998715521311",
        full_name="Bobolov To'ra Abdiyevich",
        department_code="OQQORGON_TUMAN",
        job_title="Oqqo'rg'on tumani hokimi",
    ),
    MayorSeed(
        username="polatov",
        email="polatov@hokimiyat.uz",
        phone=None,
        full_name="Po'latov Elmurod To'xtaboevich",
        department_code="PARKENT_TUMAN",
        job_title="Parkent tumani hokimi",
    ),
    MayorSeed(
        username="aripov",
        email="aripov@hokimiyat.uz",
        phone="+998715022012",
        full_name="Aripov Muzaffar Akbarovich",
        department_code="PISKENT_TUMAN",
        job_title="Piskent tumani hokimi",
    ),
    MayorSeed(
        username="xolmuradov",
        email="xolmuradov@hokimiyat.uz",
        phone="+998715931200",
        full_name="Xolmuradov Akmal Arslanovich",
        department_code="QUYI_CHIRCHIQ_TUMAN",
        job_title="Quyi Chirchiq tumani hokimi",
    ),
    MayorSeed(
        username="rashidov",
        email="rashidov@hokimiyat.uz",
        phone="+998781500844",
        full_name="Rashidov Muzaffar Abrorovich",
        department_code="QIBRAY_TUMAN",
        job_title="Qibray tumani hokimi",
    ),
    MayorSeed(
        username="ergashev",
        email="ergashev@hokimiyat.uz",
        phone="+998712035522",
        full_name="Ergashev Sardorbek Kadirovich",
        department_code="TOSHKENT_TUMAN",
        job_title="Toshkent tumani hokimi",
    ),
    MayorSeed(
        username="raimov",
        email="raimov@hokimiyat.uz",
        phone="+998716020060",
        full_name="Raimov Ravshan Isakdjanovich",
        department_code="YANGIYOL_SHAHAR",
        job_title="Yangiyo'l shahar hokimi",
    ),
    MayorSeed(
        username="jumaniyazov",
        email="jumaniyazov@hokimiyat.uz",
        phone="+998715021043",
        full_name="Jumaniyazov San'atbek Shakirovich",
        department_code="YANGIYOL_TUMAN",
        job_title="Yangiyo'l tumani hokimi",
    ),
    MayorSeed(
        username="atemov",
        email="atemov@hokimiyat.uz",
        phone="+998944117808",
        full_name="Atemov Uskenbay Businovich",
        department_code="YUQORI_CHIRCHIQ_TUMAN",
        job_title="Yuqori Chirchiq tumani hokimi",
    ),
    MayorSeed(
        username="rustamov",
        email="rustamov@hokimiyat.uz",
        phone="+998715025554",
        full_name="Rustamov Erkin Erkamovich",
        department_code="ZANGIOTA_TUMAN",
        job_title="Zangiota tumani hokimi",
    ),
    MayorSeed(
        username="kasimov",
        email="kasimov@hokimiyat.uz",
        phone="+998707629500",
        full_name="Kasimov Ixtiyor Rustamovich",
        department_code="ORTA_CHIRCHIQ_TUMAN",
        job_title="O'rta Chirchiq tumani hokimi",
    ),
)


TASKS = (
    TaskSeed(
        "OHANGARON_SHAHAR",
        "Оҳангарон шаҳар стелласидан Оҳангарон тумани чегарасигача бўлган автомобиль йўли бўйида ободонлаштириш ишларини ташкил этиш, жумладан, ҳудудни чиқиндилардан тозалаш, йўл четларини тартибга келтириш, мавжуд яшил ҳудудларни парваришлаш, суғориш тизимларини соз ҳолатга келтириш.",
        DeadlineKind.AUGUST_14,
    ),
    TaskSeed(
        "OHANGARON_SHAHAR",
        "Оҳангарон шаҳри ҳудудида йўлнинг икки томонида амалга оширилаётган қурилиш объектларида йўл қисмига ўрнатилган профнастил тўсиқларни белгиланган тартибга келтириш, шунингдек, қурилиш ишларини жадаллаштириш юзасидан тегишли чораларни кўриш.",
        DeadlineKind.TWO_DAYS,
    ),
    TaskSeed(
        "OHANGARON_SHAHAR",
        "Автомобиль йўллари бўйида ташкил этилган гулхоналар сонини кўпайтириш, мавжуд гулзорлар майдонини кенгайтириш ҳамда уларни мунтазам парваришлаш",
        DeadlineKind.TWO_DAYS,
    ),
    TaskSeed(
        "OHANGARON_SHAHAR",
        "Автомобиль йўллари бўйида жойлашган банерларни тартибга келтириш, маънавий ва жисмонан эскирган банерларни янгиларига алмаштириш ҳамда уларни мунтазам равишда янгилаб бориш чораларини кўриш",
        DeadlineKind.ONE_WEEK,
    ),
    TaskSeed(
        "OHANGARON_SHAHAR",
        "Пиёдаларнинг автомобиль йўлларини белгиланмаган жойлардан кесиб ўтиш ҳолатларини бартараф этиш мақсадида пиёдалар ўтиш жойлари, йўналтирувчи тўсиқлар, огоҳлантирувчи йўл белгилари ва бошқа муҳандислик воситаларини жорий этиш бўйича таклифлар ишлаб чиқиш.",
        DeadlineKind.THREE_DAYS,
    ),
    TaskSeed(
        "OHANGARON_SHAHAR",
        'Автомобиль йўллари бўйида жойлашган кўп қаватли турар жой биноларининг ташқи деворларини "Нурафшон" шаҳрида жорий этилган намуна асосида бадиий тасвирлар билан безатиш чораларини кўриш.',
        DeadlineKind.AUGUST_14,
    ),
    TaskSeed(
        "OHANGARON_SHAHAR",
        "“Қўрғон” маҳалласида жойлашган вулканизация шохобчаси олдидаги майдонни бетонлаштириш чораларини кўриш.",
        DeadlineKind.AUGUST_14,
    ),
    TaskSeed(
        "OHANGARON_TUMAN",
        "Оҳангарон туманида барпо этилаётган “Бозор” объекти қурилишини белгиланган муддатларда якунлаш мақсадида қурилиш ишларини жадаллаштириш чораларини кўриш.",
        DeadlineKind.UNSPECIFIED,
    ),
    TaskSeed(
        "OHANGARON_TUMAN",
        "Асосий автомобиль йўли бўйида жойлашган намунавий уй-жойлар қаршисидаги очиқ ер майдонини кўкаламзорлаштириш мақсадида суғориш тармоғини ташкил қилиш, кўчатлар экиш ва ҳудудни ободонлаштириш чораларини кўриш.",
        DeadlineKind.ONE_WEEK,
    ),
    TaskSeed(
        "OHANGARON_TUMAN",
        "Автомобиль йўллари бўйидаги қуриб қолган, тартибсиз ўсган ва ҳудуднинг ташқи кўринишига салбий таъсир кўрсатаётган ўт-ўланларни тозалаш, йўл ёқаларини ободонлаштириш, кўкаламзорлаштириш ишларини ташкил этиш",
        DeadlineKind.ONE_WEEK,
    ),
    TaskSeed(
        "OHANGARON_TUMAN",
        "“Ёнариқ” маҳалласи ҳудудида қурилиш ишларини белгиланган талаблар асосида ташкил этиш, бунда қурилаётган иншоотлар ташқи деворларининг баландлигини 3,5 метр этиб белгилаш, фасад қисмини ягона архитектура концепцияси асосида замонавий ва эстетик кўринишда тайёрлаш",
        DeadlineKind.AUGUST_14,
    ),
    TaskSeed(
        "OHANGARON_TUMAN",
        "“Ором” ошхонаси олдида барпо этилаётган “Экобозор” объекти қурилишини жадаллаштириш, қурилиш-монтаж ишларининг ўз вақтида ва сифатли бажарилишини таъминлаш.",
        DeadlineKind.UNSPECIFIED,
    ),
    TaskSeed(
        "OHANGARON_TUMAN",
        "Автомобиль йўллари бўйидаги дарахтзорларни тўлиқ шакллантириш мақсадида кўчат қатор ораларидаги бўш жойларни тўлдириш, қўшимча кўчатлар экиш ишларини ташкил қилиш.",
        DeadlineKind.UNSPECIFIED,
    ),
    TaskSeed(
        "OHANGARON_TUMAN",
        "Асосий автомобиль йўли бўйида пиёдалар ҳаракати учун қулай ва хавфсиз шароит яратиш мақсадида тротуарлар ташкил этиш бўйича таклиф лойиҳасини ишлаб чиқиш.",
        DeadlineKind.THREE_DAYS,
    ),
    TaskSeed(
        "OHANGARON_TUMAN",
        "“Қайилма” маҳалласи ҳудудидаги хонадонлар ташқи деворларини ягона архитектура концепцияси асосида бўяш, тартибга келтириш ва маҳалланинг умумий кўринишини яхшилаш.",
        DeadlineKind.AUGUST_14,
    ),
    TaskSeed(
        "OHANGARON_TUMAN",
        "Асосий автомобиль йўли бўйида белгиланган ҳудудларни кўкаламзорлаштириш ва ободонлаштириш мақсадида сув чиқариш (суғориш тизимини барпо этиш) ишларини ташкил қилиш",
        DeadlineKind.UNSPECIFIED,
    ),
    TaskSeed(
        "OHANGARON_TUMAN",
        "Оҳангарон тумани “Увак” МФЙ ҳудудида аҳоли учун қулай шарт-шароит яратиш мақсадида пиёдалар йўлакларини ташкил этиш, кўча чироқлари, скамейкалар ва зарур инфратузилма элементларини жойлаштириш бўйича лойиҳавий таклиф тайёрлаш. Эслатма:(Тротуарларни барпо этишда брусчатка қопламасидан фойдаланмаслик чораларини кўрсин).",
        DeadlineKind.THREE_DAYS,
    ),
    TaskSeed(
        "OHANGARON_TUMAN",
        "Оҳангарон тумани “Увак” МФЙ “еттилиги” аъзоларига: - Маҳаллада солиқ тушумларини таъминлаш чораларини кўриш. - Маҳалла ҳудудида кўчма савдо нуқталарига жой ажратиш ва уларни ишга тушириш ишларини ташкил этиш. - Маҳаллада “Долзарб 40 кунлик” тадбирлари доирасида ободонлаштириш ишларини ташкил этиш.",
        DeadlineKind.PERMANENT,
    ),
    TaskSeed(
        "OHANGARON_TUMAN",
        "Электр трансформатор подстанциясини кўчириш бўйича таклиф лойиҳасини ишлаб чиқиш",
        DeadlineKind.THREE_DAYS,
    ),
    TaskSeed(
        "OHANGARON_TUMAN",
        "Оҳангарон тумани “Увак” МФЙ ҳудудидаги “Қизил чойхона” объекти бўйича қонунчиликда белгиланган тартибда чоралар кўриш, суд қарори асосида объектни буздириш чораларини кўриш.",
        DeadlineKind.TWO_WEEKS,
    ),
    TaskSeed(
        "ANGREN_SHAHAR",
        "“Гулбоғ” МФЙ ҳудудидаги хонадонлар ташқи деворларини 3,5 метр баландликда тартибга келтириш, уларни ягона архитектура концепцияси асосида бўяш, ободонлаштириш ва маҳалланинг умумий ташқи кўринишини яхшилаш чораларини кўриш.",
        DeadlineKind.AUGUST_14,
    ),
    TaskSeed(
        "ANGREN_SHAHAR",
        "“Кимёгар” МФЙ ҳудудида йўлнинг икки тарафида аҳоли учун қулай шарт-шароит яратиш мақсадида пиёдалар йўлакларини ташкил этиш, кўча чироқлари, скамейкалар ва зарур инфратузилма элементларини жойлаштириш чораларини кўриш.",
        DeadlineKind.AUGUST_14,
    ),
    TaskSeed(
        "ANGREN_SHAHAR",
        "Кўп қаватли уйларнинг ташқи фасад ва том қисмларида ўрнатилган параболик антенналарни олдириш чоараларини кўриш.",
        DeadlineKind.THREE_DAYS,
    ),
    TaskSeed(
        "ANGREN_SHAHAR",
        "Асосий автомобиль йўлини кенгайтириш бўйича мавжуд ҳолатни ўрганиш, техник имкониятларни таҳлил қилиш ҳамда белгиланган тартибда таклиф лойиҳасини ишлаб чиқиш.",
        DeadlineKind.THREE_DAYS,
    ),
    TaskSeed(
        "ANGREN_SHAHAR",
        "“Гўзал” ва “Мустақиллик” маҳаллалари ҳудудидаги кўп қаватли турар жой биноларининг фасад қисмларини тартибга келтириш, уларни ягона архитектура концепцияси асосида пардозлаш ва ташқи кўринишини яхшилаш ишларини ташкил этиш.",
        DeadlineKind.AUGUST_14,
    ),
    TaskSeed(
        "ANGREN_SHAHAR",
        "“Карвон” мфй ҳудудидаги суғориш тизими “палифлар”ни ишлатиш чораларини кўриш",
        DeadlineKind.THREE_DAYS,
    ),
    TaskSeed(
        "ANGREN_SHAHAR",
        "“Апортак бурилиши” ҳудудида пиёдалар учун тротуар ташкил этиш, дам олиш скамейкалари ва чиқинди қутиларини (урналарни) ўрнатиш орқали ҳудудни ободонлаштириш чораларини кўриш.",
        DeadlineKind.AUGUST_14,
    ),
    TaskSeed(
        "ANGREN_SHAHAR",
        "“Улуғбек” МФЙ ҳудудидаги хонадонларнинг ташқи кўринишини яхшилаш мақсадида девор қуриш ишларини ташкил этиш, хонадон атрофларини ободонлаштириш ва тартибга келтириш, шунингдек, “Оҳангарон” намунаси асосида замонавий суғориш тизимини жорий этиш",
        DeadlineKind.AUGUST_14,
    ),
    TaskSeed(
        "ANGREN_SHAHAR",
        "“Янгиобод” МФЙ ҳудудидаги “Бокс федерацияси”га қарашли ўғил болалар ётоқхонаси орқа қисмида жойлашган сой атрофини тозалаш, ҳудудни тартибга келтириш ва ободонлаштириш ишларини ташкил этиш. Шунингдек, газон майдонлари оралиғида пиёдалар йўлакларини ташкил этиш, соябонлар ўрнатиш ҳамда аҳоли ва ёшлар учун дам олиш ҳудудини барпо этиш.",
        DeadlineKind.AUGUST_14,
    ),
    TaskSeed(
        "ANGREN_SHAHAR",
        "“Янгиобод” МФЙ ҳудудида ободонлаштириш, кўкаламзорлаштириш ва инфратузилмани яхшилаш бўйича амалга оширилиши лозим бўлган ишлар: “Пожарка” биносининг деворларини бўяш ва ташқи кўринишини тартибга келтириш. Йўл ёқасидаги кўп қаватли уйлар атрофини кўкаламзорлаштириш, суғориш тизимини ташкил этиш. Кўп қаватли уйлар ёнидан ўтувчи пиёдалар йўлакларида тўсиқсиз муҳит яратиш, зарур жойларга пандуслар ўрнатиш. Қизлар ётоқхонаси атрофини санитар тозалаш ва ободонлаштириш. Ҳар бир кўп қаватли уйларга уй рақамларини ёритиладиган кўринишда ўрнатиш чораларини кўриш. Кўчалар номларини акс эттирувчи кўрсаткичларни ўрнатиш. “Янгиобод” МФЙга кириш қисмига замонавий стелла ўрнатиш. “Hotel O‘ZBEGIM” қаршисидаги зинапояни белгиланган стандарт талаблар асосида таъмирлаш ва тартибга келтириш. “Янгиобод” ҳудудидаги эски кўча ёритиш мосламаларини демонтаж қилиш ва ўрнига янги замонавий ёритиш тизимларини ўрнатиш.",
        DeadlineKind.AUGUST_14,
    ),
    TaskSeed(
        "ANGREN_SHAHAR",
        "“Янгиобод” МФЙ ҳудудида мавжуд, лойиҳа доирасида қамраб олинмаган ва қўшимча амалга оширилиши зарур бўлган ишлар рўйхатини шакллантириш, асослантириш ҳамда тегишли тартибда вилоят ҳокимлигига киритиш чораларини кўриш.",
        DeadlineKind.THREE_DAYS,
    ),
)


_RELATIVE_DEADLINE_DAYS = {
    DeadlineKind.TWO_DAYS: 2,
    DeadlineKind.THREE_DAYS: 3,
    DeadlineKind.ONE_WEEK: 7,
    DeadlineKind.TWO_WEEKS: 14,
}


def resolve_deadline(kind: DeadlineKind, assigned_at: datetime) -> datetime | None:
    """Resolve the DOCX deadline from the actual time the seed assigns tasks."""
    if assigned_at.tzinfo is None:
        raise ValueError("assigned_at must be timezone-aware")
    if kind == DeadlineKind.AUGUST_14:
        # 2026-08-14 23:59:59 in Asia/Tashkent (UTC+05:00).
        return datetime(2026, 8, 14, 18, 59, 59, tzinfo=timezone.utc)
    if kind in _RELATIVE_DEADLINE_DAYS:
        local_due_date = assigned_at.astimezone(TASHKENT_TIMEZONE).date() + timedelta(
            days=_RELATIVE_DEADLINE_DAYS[kind]
        )
        local_deadline = datetime.combine(
            local_due_date,
            time(23, 59, 59),
            tzinfo=TASHKENT_TIMEZONE,
        )
        return local_deadline.astimezone(timezone.utc)
    return None


def task_title(sequence_number: int, content: str) -> str:
    """Prefix the DOCX row number and keep the title within 120 characters."""
    if sequence_number < 1:
        raise ValueError("sequence_number must be positive")

    number_prefix = f"{sequence_number}. "
    if len(number_prefix) + len(content) <= TASK_TITLE_MAX_LENGTH:
        return f"{number_prefix}{content}"

    content_limit = TASK_TITLE_MAX_LENGTH - len(number_prefix) - 3
    short_content = content[:content_limit].rstrip()
    if " " in short_content:
        short_content = short_content.rsplit(" ", 1)[0]
    return f"{number_prefix}{short_content.rstrip(' ,.;:-')}..."


def normalize_task_source_name(name: str) -> str:
    """Treat `O. Tursunov` and `O.Tursunov` as the same catalogue name."""
    return "".join(name.lower().split())
