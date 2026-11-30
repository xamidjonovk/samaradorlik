from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


OUTPUT = Path("/Users/macbooki/Desktop/projects/samaradorlik-platform/Zamonaviy_IT_va_AI_mutaxassisi_kurs_rejasi.docx")

NAVY = "17365D"
BLUE = "2E74B5"
DARK_BLUE = "1F4D78"
LIGHT_BLUE = "E8EEF5"
PALE_BLUE = "F4F7FB"
LIGHT_GRAY = "F2F4F7"
MID_GRAY = "6B7280"
WHITE = "FFFFFF"
BLACK = "111827"
GOLD = "B7791F"
BORDER = "CBD5E1"


MODULES = [
    (
        "1-modul. Zamonaviy kompyuter savodxonligi",
        [
            (1, "Kompyuter parametrlari", "Protsessor, RAM, disk, videokarta va operatsion tizimni aniqlash. Amaliyot: o‘z kompyuterining imkoniyatlari bo‘yicha qisqa texnik karta tuzish."),
            (2, "Fayl va papkalar bilan ishlash", "Tartibli papka tizimi, nomlash, qidirish, ZIP, nusxalash, tezkor tugmalar va zaxira nusxa. Amaliyot: namunaviy loyiha arxivini to‘g‘ri tashkil qilish."),
            (3, "Google Workspace", "Drive, Docs, Sheets, Slides va Forms; ulashish huquqlari hamda birgalikda tahrirlash. Amaliyot: jamoaviy ish papkasini yaratish va ulashish."),
            (4, "Uchrashuv va ish yozishmalari", "Google Calendar’da tadbir, Meet havolasi, ishtirokchilar, eslatmalar va Gmail xabari. Amaliyot: to‘liq onlayn uchrashuv oqimini rejalashtirish."),
        ],
    ),
    (
        "2-modul. Professional ofis ko‘nikmalari",
        [
            (5, "Professional hujjatlar va PDF", "Word/Docs’da xizmat xati, hisobot, jadval va sahifa raqami; PDF yaratish, birlashtirish va skanerlash. Amaliyot: rasmiy hujjat paketini tayyorlash."),
            (6, "Excel va Google Sheets asoslari", "Jadval, formatlash, saralash, filtr, data validation va ma’lumotlarni tozalash. Amaliyot: xodimlar yoki xarajatlar jadvalini tartibga keltirish."),
            (7, "Excel formulalari va dashboard", "IF, SUMIF, COUNTIF, XLOOKUP, Pivot Table va diagrammalar. Amaliyot: avtomatik hisob-kitobli mini-dashboard yaratish."),
            (8, "Taqdimot va data storytelling", "PowerPoint/Slides, vizual iyerarxiya, diagramma, qisqa matn va taqdimot ssenariysi. Amaliyot: 5 slayddan iborat rahbariyat taqdimoti."),
            (9, "Ofis texnikasi va troubleshooting", "Printer, skaner, proyektor, mikrofon, kamera, internet va dastur qotishini tekshirish. Amaliyot: keng tarqalgan nosozliklar chek-listi."),
        ],
    ),
    (
        "3-modul. AI bilan professional ishlash",
        [
            (10, "Generativ AI qanday ishlaydi?", "LLM, token, context window, multimodal AI, hallucination va vazifaga mos model tanlash. Amaliyot: besh vazifa uchun mos AI vositasini asoslab tanlash."),
            (11, "Prompt engineering", "Rol, vazifa, kontekst, cheklov va natija formati. Amaliyot: oddiy so‘rovni qayta ishlatiladigan professional promptga aylantirish."),
            (12, "Context engineering: asoslar", "Instruction, ma’lumot, namuna, reference file, output schema va context pack tuzilishi. Amaliyot: tashkilot hisoboti uchun context pack tayyorlash."),
            (13, "Context engineering: chuqurlashtirish", "Katta hujjatlarni qismlash, kerakli kontekstni tanlash, Projects, xotira, RAG va context pollution. Amaliyot: ko‘p faylli tahlil oqimini loyihalash."),
            (14, "AI bilan izlanish va fact-checking", "Web research, manbalarni solishtirish, iqtibos va raqamlarni tekshirish. Amaliyot: manbalari ko‘rsatilgan qisqa tahliliy ma’lumotnoma."),
            (15, "AI bilan hujjat va ma’lumot tahlili", "PDF, Word, Excel va CSV fayllari; xulosa, formula, diagramma va hisobot. Amaliyot: bir nechta fayldan boshqaruv hisoboti tayyorlash."),
        ],
    ),
    (
        "4-modul. Claude va AI-agentlar",
        [
            (16, "Claude ekotizimi", "Claude Chat, Projects, Research va Artifacts; Word, Excel, PowerPoint va PDF yaratish hamda tahrirlash. Amaliyot: bitta manbadan uch xil ish mahsuloti olish."),
            (17, "Claude Cowork va avtomatlashtirish", "Ko‘p bosqichli vazifalar, Connectors, Plugins, Skills, rejalashtirilgan topshiriqlar va Microsoft 365. Amaliyot: haftalik hisobot oqimini avtomatlashtirish."),
        ],
    ),
    (
        "5-modul. AI yordamida media yaratish",
        [
            (18, "AI yordamida rasm yaratish", "Higgsfield’da prompt, uslub, kompozitsiya, yorug‘lik, reference image va personaj izchilligi. Amaliyot: brend uchun bir xil uslubdagi rasmlar to‘plami."),
            (19, "AI yordamida video yaratish", "Higgsfield Cinema Studio, text-to-video, image-to-video, kamera harakati, storyboard va sahnalar izchilligi. Amaliyot: 15–30 soniyalik video."),
            (20, "AI ovoz, audio va qo‘shiq", "Higgsfield Audio’da voiceover, ovoz almashtirish, dubbing, tarjima va lip-sync; Higgsfield yoki Suno’da AI musiqa. Amaliyot: ovozli va musiqali klip."),
            (21, "Multimedia loyiha", "Rasm, video, ovoz va musiqani bitta ssenariyga birlashtirish. Amaliyot: 30–60 soniyalik reklama, ta’lim videosi yoki musiqiy klip."),
        ],
    ),
    (
        "6-modul. Vibe coding va yakuniy loyiha",
        [
            (22, "Web-ilovalar qanday ishlaydi?", "HTML, CSS, JavaScript, frontend, backend, API, ma’lumotlar bazasi, domen, hosting va Git tushunchalari. Amaliyot: web-ilova arxitekturasini chizish."),
            (23, "Claude yoki Codex bilan vibe coding", "Talab yozish, UI yaratish, agent bilan kodlash, xatoni topish, testlash va web-ilovani internetga joylash. Amaliyot: ishlaydigan mini web-ilova."),
            (24, "Axborot va AI xavfsizligi", "Parol, MFA, phishing, maxfiy ma’lumotlar, AI ruxsatlari, deepfake, mualliflik huquqi va AI natijasini tekshirish. Amaliyot: xavfsizlik auditi."),
        ],
    ),
]


EXPECTED = [
    ("Raqamli ish", "Kompyuter, bulutli fayllar, Google Workspace va ofis dasturlarida mustaqil ishlash."),
    ("AI savodxonligi", "Vazifaga mos model tanlash, professional prompt va context pack tuzish."),
    ("Tahlil", "Excel, CSV, Word va PDF fayllarini AI yordamida tahlil qilib, tekshirilgan xulosa chiqarish."),
    ("AI-agentlar", "Claude Projects, Artifacts, Research va Cowork orqali ko‘p bosqichli ishlarni tashkil etish."),
    ("Generativ media", "Higgsfield yordamida rasm, video, voiceover, tarjima va lip-sync; AI musiqa bilan yakuniy kontent yaratish."),
    ("Vibe coding", "Claude yoki Codex yordamida oddiy web-ilovani yaratish, testlash va nashr qilish."),
    ("Xavfsizlik", "AI natijasini tekshirish, maxfiylik, mualliflik huquqi va axborot xavfsizligi qoidalariga rioya qilish."),
]


PORTFOLIO = [
    (1, "Excel dashboard va AI tahliliy hisobot"),
    (2, "Professional Word/PDF hujjat va taqdimot"),
    (3, "AI yordamida yaratilgan brend rasmlari to‘plami"),
    (4, "Ovoz va musiqa qo‘shilgan 30–60 soniyalik AI video"),
    (5, "Claude Project yoki Cowork asosidagi avtomatlashtirilgan ish oqimi"),
    (6, "Claude yoki Codex yordamida yaratilgan ishlaydigan web-ilova"),
]


def set_run_font(run, size=11, bold=None, color=BLACK, name="Calibri", italic=None):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), name)
    run.font.size = Pt(size)
    run.font.color.rgb = RGBColor.from_string(color)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=90, start=120, bottom=90, end=120):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_cell_width(cell, width_dxa):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_w = tc_pr.find(qn("w:tcW"))
    if tc_w is None:
        tc_w = OxmlElement("w:tcW")
        tc_pr.append(tc_w)
    tc_w.set(qn("w:w"), str(width_dxa))
    tc_w.set(qn("w:type"), "dxa")


def set_table_geometry(table, widths, indent=120):
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(sum(widths)))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(indent))
    tbl_ind.set(qn("w:type"), "dxa")

    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)

    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            set_cell_width(cell, widths[min(idx, len(widths) - 1)])


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def prevent_row_split(row):
    tr_pr = row._tr.get_or_add_trPr()
    cant_split = OxmlElement("w:cantSplit")
    tr_pr.append(cant_split)


def add_page_field(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("Sahifa ")
    set_run_font(run, size=9, color=MID_GRAY)
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = "PAGE"
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "end")
    run._r.extend([fld_char1, instr_text, fld_char2])


def configure_styles(doc):
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    normal.font.size = Pt(11)
    normal.font.color.rgb = RGBColor.from_string(BLACK)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.25

    for style_name, size, color, before, after in (
        ("Heading 1", 16, BLUE, 18, 10),
        ("Heading 2", 13, BLUE, 14, 7),
        ("Heading 3", 12, DARK_BLUE, 10, 5),
    ):
        style = styles[style_name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
        style._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True


def add_title_block(doc):
    kicker = doc.add_paragraph()
    kicker.paragraph_format.space_after = Pt(2)
    run = kicker.add_run("KURS REJASI")
    set_run_font(run, size=10, bold=True, color=GOLD)

    title = doc.add_paragraph()
    title.paragraph_format.space_after = Pt(6)
    run = title.add_run("Zamonaviy IT va AI mutaxassisi")
    set_run_font(run, size=28, bold=True, color=NAVY)

    subtitle = doc.add_paragraph()
    subtitle.paragraph_format.space_after = Pt(16)
    run = subtitle.add_run("Ofis texnologiyalari, generativ AI, multimedia, context engineering va vibe coding bo‘yicha 24 darslik amaliy kurs")
    set_run_font(run, size=12.5, color=MID_GRAY)

    metric = doc.add_table(rows=1, cols=4)
    metric.style = "Table Grid"
    values = [
        ("24", "dars"),
        ("6", "modul"),
        ("16–24", "soatlik yuklama"),
        ("6", "portfolio ishi"),
    ]
    for cell, (number, label) in zip(metric.rows[0].cells, values):
        set_cell_shading(cell, PALE_BLUE)
        set_cell_margins(cell, top=130, bottom=130, start=100, end=100)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(1)
        r = p.add_run(number)
        set_run_font(r, size=15, bold=True, color=NAVY)
        p2 = cell.add_paragraph()
        p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p2.paragraph_format.space_after = Pt(0)
        r2 = p2.add_run(label)
        set_run_font(r2, size=8.5, color=MID_GRAY)
    set_table_geometry(metric, [2340, 2340, 2340, 2340], indent=120)

    note = doc.add_paragraph()
    note.paragraph_format.space_before = Pt(12)
    note.paragraph_format.space_after = Pt(8)
    note.paragraph_format.line_spacing = 1.15
    r1 = note.add_run("Format: ")
    set_run_font(r1, size=10.5, bold=True, color=NAVY)
    r2 = note.add_run("har bir videodars 15–20 daqiqa, majburiy amaliy topshiriq 20–40 daqiqa. Kurs yakunida bitiruvchi junior darajadagi AI-powered digital mutaxassis kompetensiyalariga ega bo‘ladi.")
    set_run_font(r2, size=10.5, color=BLACK)


def add_overview_table(doc):
    heading = doc.add_paragraph(style="Heading 1")
    heading.add_run("Kurs pasporti")
    rows = [
        ("Kurs maqsadi", "Ofis dasturlari, generativ AI, context engineering, AI-media va vibe coding’dan ish jarayonida erkin foydalanadigan zamonaviy raqamli mutaxassis tayyorlash."),
        ("Maqsadli auditoriya", "Ofis xodimlari, talabalar, yosh mutaxassislar, menejerlar va AI vositalarini tizimli o‘rganishni istaganlar."),
        ("O‘qitish usuli", "Qisqa nazariya, ekrandagi namoyish, amaliy topshiriq, mini-loyiha va yakuniy portfolio."),
        ("Asosiy vositalar", "Google Workspace, Microsoft Office, ChatGPT/Gemini/Copilot, Claude, Codex, Higgsfield va AI musiqa vositalari."),
        ("Yakuniy malaka", "Junior darajadagi AI-powered digital mutaxassis: tahlil, kontent, avtomatlashtirish va oddiy web-ilova yaratish."),
    ]
    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    table.rows[0].cells[0].text = "Ko‘rsatkich"
    table.rows[0].cells[1].text = "Tavsif"
    set_repeat_table_header(table.rows[0])
    for cell in table.rows[0].cells:
        set_cell_shading(cell, NAVY)
        set_cell_margins(cell)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        for run in cell.paragraphs[0].runs:
            set_run_font(run, size=10, bold=True, color=WHITE)
    for label, text in rows:
        cells = table.add_row().cells
        cells[0].text = label
        cells[1].text = text
        for idx, cell in enumerate(cells):
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.15
                for run in p.runs:
                    set_run_font(run, size=9.5, bold=(idx == 0), color=NAVY if idx == 0 else BLACK)
        prevent_row_split(table.rows[-1])
    set_table_geometry(table, [2600, 6760], indent=120)


def add_course_table(doc):
    heading = doc.add_paragraph(style="Heading 1")
    heading.add_run("24 darslik kurs rejasi")
    table = doc.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    headers = ["№", "Dars mavzusi", "Mazmuni va amaliy natija"]
    for cell, value in zip(table.rows[0].cells, headers):
        cell.text = value
        set_cell_shading(cell, NAVY)
        set_cell_margins(cell, top=110, bottom=110)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        for run in p.runs:
            set_run_font(run, size=9.5, bold=True, color=WHITE)
    set_repeat_table_header(table.rows[0])

    for module_title, lessons in MODULES:
        module_cells = table.add_row().cells
        merged = module_cells[0].merge(module_cells[1]).merge(module_cells[2])
        merged.text = module_title
        set_cell_shading(merged, LIGHT_BLUE)
        set_cell_margins(merged, top=110, bottom=110)
        p = merged.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        for run in p.runs:
            set_run_font(run, size=10, bold=True, color=NAVY)
        prevent_row_split(table.rows[-1])

        for number, title, description in lessons:
            cells = table.add_row().cells
            cells[0].text = str(number)
            cells[1].text = title
            cells[2].text = description
            if number % 2 == 0:
                for cell in cells:
                    set_cell_shading(cell, "FAFBFC")
            for idx, cell in enumerate(cells):
                set_cell_margins(cell, top=100, bottom=100)
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                p = cell.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if idx == 0 else WD_ALIGN_PARAGRAPH.LEFT
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.12
                for run in p.runs:
                    set_run_font(run, size=9.2, bold=(idx == 1), color=NAVY if idx == 1 else BLACK)
            prevent_row_split(table.rows[-1])

    set_table_geometry(table, [620, 2700, 6040], indent=120)


def add_expected_results(doc):
    heading = doc.add_paragraph(style="Heading 1")
    heading.add_run("Kutiladigan natijalar")
    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    for cell, value in zip(table.rows[0].cells, ("Kompetensiya", "Bitiruvchi bajara oladigan ish")):
        cell.text = value
        set_cell_shading(cell, NAVY)
        set_cell_margins(cell)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        for run in p.runs:
            set_run_font(run, size=9.5, bold=True, color=WHITE)
    set_repeat_table_header(table.rows[0])
    for label, description in EXPECTED:
        cells = table.add_row().cells
        cells[0].text = label
        cells[1].text = description
        for idx, cell in enumerate(cells):
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            for run in p.runs:
                set_run_font(run, size=9.5, bold=(idx == 0), color=NAVY if idx == 0 else BLACK)
        prevent_row_split(table.rows[-1])
    set_table_geometry(table, [2400, 6960], indent=120)


def add_portfolio(doc):
    heading = doc.add_paragraph(style="Heading 1")
    heading.add_run("Yakuniy portfolio")
    intro = doc.add_paragraph("Kursni muvaffaqiyatli yakunlash uchun tinglovchi quyidagi ishlarni topshiradi:")
    intro.paragraph_format.space_after = Pt(8)
    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    for cell, value in zip(table.rows[0].cells, ("№", "Portfolio ishi")):
        cell.text = value
        set_cell_shading(cell, NAVY)
        set_cell_margins(cell)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        for run in p.runs:
            set_run_font(run, size=9.5, bold=True, color=WHITE)
    set_repeat_table_header(table.rows[0])
    for number, item in PORTFOLIO:
        cells = table.add_row().cells
        cells[0].text = str(number)
        cells[1].text = item
        for idx, cell in enumerate(cells):
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if idx == 0 else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_after = Pt(0)
            for run in p.runs:
                set_run_font(run, size=9.5, bold=False, color=BLACK)
        prevent_row_split(table.rows[-1])
    set_table_geometry(table, [620, 8740], indent=120)

    note = doc.add_paragraph()
    note.paragraph_format.space_before = Pt(10)
    note.paragraph_format.space_after = Pt(0)
    note.paragraph_format.line_spacing = 1.15
    r1 = note.add_run("Izoh: ")
    set_run_font(r1, size=9.5, bold=True, color=GOLD)
    r2 = note.add_run("AI platformalari tez yangilanadi. Kurs materiallari va interfeys namoyishlari kamida har olti oyda qayta ko‘rib chiqilishi tavsiya etiladi.")
    set_run_font(r2, size=9.5, italic=True, color=MID_GRAY)


def main():
    doc = Document()
    configure_styles(doc)
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    header = section.header
    hp = header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hr = hp.add_run("Zamonaviy IT va AI mutaxassisi  |  Kurs rejasi")
    set_run_font(hr, size=8.5, color=MID_GRAY)

    footer = section.footer
    fp = footer.paragraphs[0]
    add_page_field(fp)

    add_title_block(doc)
    add_overview_table(doc)
    add_course_table(doc)
    add_expected_results(doc)
    add_portfolio(doc)

    props = doc.core_properties
    props.title = "Zamonaviy IT va AI mutaxassisi — 24 darslik kurs rejasi"
    props.subject = "Ofis texnologiyalari, generativ AI, multimedia, context engineering va vibe coding"
    props.author = "Kurs rejasi"
    props.keywords = "IT, AI, Claude, Codex, Higgsfield, context engineering, vibe coding"

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    main()
