"""Generuje przykładowe pliki z FIKCYJNYMI danymi do folderu /samples.

Uruchom: engine/.venv/bin/python scripts/make_samples.py  (Windows: engine\\.venv\\Scripts\\python ...)
"""

from __future__ import annotations

import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))

from maskator_engine.detect import validators as v  # noqa: E402

OUT = os.path.join(ROOT, "samples")
rng = random.Random(2026)

PESEL_JAN = v.make_pesel(rng, female=False)
PESEL_ANNA = v.make_pesel(rng, female=True)
NIP = v.make_nip(rng)
NIP_FMT = f"{NIP[:3]}-{NIP[3:6]}-{NIP[6:8]}-{NIP[8:]}"
REGON = v.make_regon(rng)
NRB = v.make_iban_pl(rng)
IBAN = "PL" + NRB[:2] + " " + " ".join(NRB[i:i + 4] for i in range(2, 26, 4))
DOWOD = v.make_dowod(rng)
CARD = v.make_luhn(rng, 16, "4")
CARD_FMT = " ".join(CARD[i:i + 4] for i in range(0, 16, 4))

FACTS = {
    "PESEL_JAN": PESEL_JAN, "PESEL_ANNA": PESEL_ANNA, "NIP": NIP_FMT, "REGON": REGON, "IBAN": IBAN,
    "DOWOD": DOWOD, "CARD": CARD_FMT,
}

TEXT = f"""UMOWA ZLECENIA nr 14/2026

Zawarta w Krakowie pomiędzy firmą Bystrzak Consulting sp. z o.o. (NIP {NIP_FMT}, REGON {REGON}),
z siedzibą przy ul. Lipowej 14/3, 31-526 Kraków, reprezentowaną przez Annę Wiśniewską,
a Panem Janem Kowalskim (PESEL {PESEL_JAN}, dowód osobisty {DOWOD}), zamieszkałym przy ul. Słonecznej 7, 30-001 Kraków.

§1. Zleceniobiorca Jan Kowalski wykona audyt systemów IT. Kontakt: jan.kowalski@poczta-testowa.pl, tel. +48 601 234 567.
§2. Wynagrodzenie 12 500,00 zł zostanie przelane na rachunek {IBAN}.
§3. Koordynatorem po stronie zleceniodawcy jest Anna Wiśniewska (anna.wisniewska@bystrzak-consulting.pl, PESEL {PESEL_ANNA}).
§4. Kowalskiemu przysługuje dostęp do serwera 10.20.30.40 oraz do https://intranet.bystrzak-consulting.pl/audyt.

Podpisy:
Anna Wiśniewska                Jan Kowalski
"""


def make_txt():
    with open(os.path.join(OUT, "umowa.txt"), "w", encoding="utf-8", newline="\r\n") as fh:
        fh.write(TEXT)


def make_csv():
    rows = [
        ["Imię i nazwisko", "PESEL", "E-mail", "Telefon", "Miasto", "Kwota"],
        ["Jan Kowalski", PESEL_JAN, "jan.kowalski@poczta-testowa.pl", "601 234 567", "Kraków", "1 200,00 zł"],
        ["Anna Wiśniewska", PESEL_ANNA, "anna.wisniewska@bystrzak-consulting.pl", "602-345-678", "Kraków", "980,50 zł"],
        ["Marek Zając", v.make_pesel(rng, female=False), "marek.zajac@przyklad.pl", "+48 603 456 789", "Gdańsk", "15 000,00 zł"],
    ]
    with open(os.path.join(OUT, "lista_plac.csv"), "w", encoding="utf-8-sig", newline="") as fh:
        for r in rows:
            fh.write(";".join(r) + "\r\n")


def make_xlsx():
    from openpyxl import Workbook
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    from openpyxl.chart import BarChart, Reference
    from openpyxl.comments import Comment
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Pracownicy"
    head = ["Imię i nazwisko", "PESEL", "E-mail", "Telefon", "Konto", "Pensja"]
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
    data = [
        ["Jan Kowalski", int(PESEL_JAN), "jan.kowalski@poczta-testowa.pl", "601 234 567", IBAN, 8500],
        ["Anna Wiśniewska", PESEL_ANNA, "anna.wisniewska@bystrzak-consulting.pl", "602-345-678", "", 9200],
        ["Marek Zając", v.make_pesel(rng, female=False), "marek.zajac@przyklad.pl", "+48 603 456 789", "", 7400],
    ]
    for row in data:
        ws.append(row)
    ws["F5"] = "=SUM(F2:F4)"
    ws["G2"] = '=IF(A2="Jan Kowalski","kierownik","specjalista")'
    ws["A7"] = CellRichText([TextBlock(InlineFont(b=True), "Notatka: "), "przełożona ",
                             TextBlock(InlineFont(i=True, color="C00000"), "Anna Wiś"), "niewska zatwierdza urlopy."])
    ws["A2"].comment = Comment("Jan Kowalski – umowa do końca roku", "Anna Wiśniewska")
    ws.oddHeader.center.text = "Lista płac – Bystrzak Consulting sp. z o.o."
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["C"].width = 38
    ws.column_dimensions["E"].width = 34

    ch = BarChart()
    ch.title = "Pensje – zespół Anny Wiśniewskiej"
    ch.add_data(Reference(ws, min_col=6, min_row=1, max_row=4), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=1, min_row=2, max_row=4))
    ws.add_chart(ch, "I2")

    ws2 = wb.create_sheet("Kowalski")
    ws2["A1"] = "Rozliczenie: Jan Kowalski"
    ws2["A2"] = "Suma z arkusza Pracownicy"
    ws2["B2"] = "=Pracownicy!F5"
    ws2["A3"] = "Pensja"
    ws2["B3"] = "=Kowalski!B2/3"
    ws3 = wb.create_sheet("Podsumowanie")
    ws3["A1"] = "Pensja Kowalskiego"
    ws3["B1"] = "=Kowalski!B2"
    wb.properties.creator = "Anna Wiśniewska"
    wb.properties.lastModifiedBy = "Jan Kowalski"
    wb.properties.title = "Lista płac – Jan Kowalski"
    wb.save(os.path.join(OUT, "lista_plac.xlsx"))


def _exif_jpeg() -> bytes:
    """Mały obrazek JPEG z EXIF (autor = osoba z dokumentu) – test czyszczenia metadanych obrazów."""
    import io

    from PIL import Image

    img = Image.new("RGB", (64, 32), (58, 91, 217))
    exif = Image.Exif()
    exif[0x013B] = "Jan Kowalski"  # Artist
    exif[0x8298] = "Bystrzak Consulting"  # Copyright
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif.tobytes())
    return buf.getvalue()


def make_docx():
    import io

    from docx import Document
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
    from docx.shared import Pt, RGBColor

    doc = Document()
    doc.core_properties.author = "Anna Wiśniewska"
    doc.core_properties.last_modified_by = "Jan Kowalski"
    doc.core_properties.title = "Notatka – Jan Kowalski"
    doc.core_properties.comments = f"PESEL {PESEL_JAN}"
    sec = doc.sections[0]
    sec.header.paragraphs[0].text = "Bystrzak Consulting sp. z o.o. – poufne"
    sec.footer.paragraphs[0].text = "Kontakt: +48 601 234 567, anna.wisniewska@bystrzak-consulting.pl"

    doc.add_heading("Notatka służbowa", level=1)
    p = doc.add_paragraph("Spotkanie z Panem ")
    r = p.add_run("Janem ")
    r.bold = True
    r2 = p.add_run("Kowal")
    r2.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
    p.add_run("skim odbyło się w Krakowie. ")
    p.add_run(f"Jego PESEL to {PESEL_JAN}, a numer konta {IBAN}.")
    para = doc.add_paragraph("Koordynatorką projektu jest Anna Wiśniewska.")
    doc.add_comment(para.runs, text="Anna Wiśniewska potwierdzi termin z Markiem Zającem.", author="Anna Wiśniewska",
                    initials="AW")

    t = doc.add_table(rows=3, cols=3)
    t.style = "Table Grid"
    for i, row in enumerate([["Osoba", "E-mail", "Telefon"],
                             ["Jan Kowalski", "jan.kowalski@poczta-testowa.pl", "601 234 567"],
                             ["Anna Wiśniewska", "anna.wisniewska@bystrzak-consulting.pl", "602-345-678"]]):
        for j, val in enumerate(row):
            t.cell(i, j).text = val
            if i == 0:
                t.cell(i, j).paragraphs[0].runs[0].font.bold = True

    # śledzona zmiana: usunięty tekst nadal siedzi w pliku
    p3 = doc.add_paragraph("Do wiadomości: ")
    p3._p.append(parse_xml(
        f'<w:del {nsdecls("w")} w:id="1" w:author="Jan Kowalski" w:date="2026-11-01T10:00:00Z">'
        '<w:r><w:delText xml:space="preserve">Marek Zając (DOWÓD ' + DOWOD + ')</w:delText></w:r></w:del>'))
    # hiperłącze mailto
    rid = doc.part.relate_to("mailto:jan.kowalski@poczta-testowa.pl",
                             "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
                             is_external=True)
    p4 = doc.add_paragraph("Napisz: ")
    p4._p.append(parse_xml(
        f'<w:hyperlink {nsdecls("w", "r")} r:id="{rid}"><w:r><w:rPr><w:u w:val="single"/></w:rPr>'
        '<w:t>jan.kowalski@poczta-testowa.pl</w:t></w:r></w:hyperlink>'))
    doc.add_picture(io.BytesIO(_exif_jpeg()))
    for r in doc.paragraphs[-1].runs:
        r.font.size = Pt(10)
    doc.save(os.path.join(OUT, "notatka.docx"))


def make_pptx():
    import io

    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.core_properties.author = "Anna Wiśniewska"
    prs.core_properties.last_modified_by = "Jan Kowalski"
    s1 = prs.slides.add_slide(prs.slide_layouts[0])
    s1.shapes.title.text = "Oferta dla Jana Kowalskiego"
    s1.placeholders[1].text = "Przygotowała: Anna Wiśniewska, Bystrzak Consulting sp. z o.o."
    s1.notes_slide.notes_text_frame.text = "Zadzwonić do Anny Wiśniewskiej: +48 601 234 567. Klient: Jan Kowalski."

    s2 = prs.slides.add_slide(prs.slide_layouts[5])
    s2.shapes.title.text = "Zespół"
    rows = [["Osoba", "PESEL", "E-mail"], ["Jan Kowalski", PESEL_JAN, "jan.kowalski@poczta-testowa.pl"],
            ["Anna Wiśniewska", PESEL_ANNA, "anna.wisniewska@bystrzak-consulting.pl"]]
    tbl = s2.shapes.add_table(3, 3, Inches(0.5), Inches(1.6), Inches(9), Inches(1.5)).table
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            tbl.cell(i, j).text = val
            tbl.cell(i, j).text_frame.paragraphs[0].runs[0].font.size = Pt(14)
    pic = s2.shapes.add_picture(io.BytesIO(_exif_jpeg()), Inches(8.5), Inches(4.5))
    pic._element.nvPicPr.cNvPr.set("descr", "Zdjęcie: Jan Kowalski")

    s3 = prs.slides.add_slide(prs.slide_layouts[5])
    s3.shapes.title.text = "Wyniki – Marek Zając"
    data = CategoryChartData()
    data.categories = ["Jan Kowalski", "Anna Wiśniewska", "Marek Zając"]
    data.add_series("Sprzedaż", (120, 95, 60))
    s3.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1.5), Inches(8), Inches(5), data)
    prs.save(os.path.join(OUT, "prezentacja.pptx"))


def make_pdf():
    """Umowa jako PDF: tekst z polskimi znakami, nazwisko złamane między wierszami, komentarz,
    pole formularza i metadane z danymi osobowymi."""
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    font = pymupdf.Font("helv")
    page.insert_font(fontname="F0", fontbuffer=font.buffer)
    lines = [ln for ln in TEXT.splitlines()]
    lines.insert(3, "Pełnomocnikiem zleceniodawcy jest Marek")
    lines.insert(4, "Zając, tel. 602-345-678.")
    y = 60
    for ln in lines:
        while len(ln) > 95:  # proste łamanie wierszy
            cut = ln.rfind(" ", 0, 95)
            page.insert_text((50, y), ln[:cut], fontname="F0", fontsize=9)
            ln, y = ln[cut + 1:], y + 13
        page.insert_text((50, y), ln, fontname="F0", fontsize=9)
        y += 13
    annot = page.add_text_annot((400, 40), "Sprawdzić PESEL Jana Kowalskiego: " + PESEL_JAN)
    annot.set_info(title="Anna Wiśniewska")
    annot.update()
    w = pymupdf.Widget()
    w.field_name, w.field_type = "zleceniobiorca", pymupdf.PDF_WIDGET_TYPE_TEXT
    w.rect, w.field_value = pymupdf.Rect(50, y + 20, 300, y + 38), "Jan Kowalski"
    page.add_widget(w)
    doc.set_metadata({"author": "Anna Wiśniewska", "title": "Umowa – Jan Kowalski", "creator": "Bystrzak Consulting"})
    doc.save(os.path.join(OUT, "umowa.pdf"))


def make_scan():
    """Skan umowy: strona PDF jako sam obraz (bez warstwy tekstowej) – do testów OCR."""
    import pymupdf

    with pymupdf.open(os.path.join(OUT, "umowa.pdf")) as src:
        pix = src[0].get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
        doc = pymupdf.open()
        page = doc.new_page(width=src[0].rect.width, height=src[0].rect.height)
        page.insert_image(page.rect, stream=pix.tobytes("png"))
        doc.save(os.path.join(OUT, "skan.pdf"), deflate=True)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    make_txt()
    make_csv()
    make_xlsx()
    make_docx()
    make_pptx()
    make_pdf()
    make_scan()
    with open(os.path.join(OUT, "README.md"), "w", encoding="utf-8") as fh:
        fh.write("# Pliki przykładowe\n\nWszystkie dane są FIKCYJNE (numery wygenerowane z poprawnymi sumami kontrolnymi).\n"
                 "Pliki generuje `scripts/make_samples.py`.\n\n")
        for k, val in FACTS.items():
            fh.write(f"- {k}: `{val}`\n")
    print("Zapisano pliki w", OUT)
