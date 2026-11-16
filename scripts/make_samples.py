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


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    make_txt()
    make_csv()
    make_xlsx()
    with open(os.path.join(OUT, "README.md"), "w", encoding="utf-8") as fh:
        fh.write("# Pliki przykładowe\n\nWszystkie dane są FIKCYJNE (numery wygenerowane z poprawnymi sumami kontrolnymi).\n"
                 "Pliki generuje `scripts/make_samples.py`.\n\n")
        for k, val in FACTS.items():
            fh.write(f"- {k}: `{val}`\n")
    print("Zapisano pliki w", OUT)
