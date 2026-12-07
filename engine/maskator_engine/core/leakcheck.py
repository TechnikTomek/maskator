"""Kontrola wycieków: czy w zapisanym pliku (łącznie z XML i metadanymi) nie został żaden oryginał."""

from __future__ import annotations

import html
import io
import re
import zipfile

from ..formats.txt import decode_bytes
from .textutil import collapse_digit_separators, digits_only

NUMERIC = {"PESEL", "NIP", "REGON", "IBAN", "KARTA", "TELEFON", "DOWOD", "PASZPORT", "KRS"}


def _zip_texts(src, prefix: str = "") -> list[tuple[str, str]]:
    out = []
    with zipfile.ZipFile(src) as z:
        for name in z.namelist():
            data = z.read(name)
            if name.lower().endswith((".xlsx", ".xlsm", ".docx", ".pptx")) and data[:2] == b"PK":
                out += _zip_texts(io.BytesIO(data), f"{prefix}{name}/")  # osadzony dokument (np. dane wykresu)
            elif name.endswith((".xml", ".rels", ".vml", ".txt")) or b"<?xml" in data[:100]:
                raw = data.decode("utf-8", errors="ignore")
                out.append((prefix + name, html.unescape(raw)))
                # wersja bez znaczników – łapie tekst rozbity między runy formatowania
                out.append((prefix + name + "#tekst", html.unescape(re.sub(r"<[^>]+>", "", raw))))
            elif name.lower().endswith((".jpg", ".jpeg", ".png")):
                out.append((prefix + name, data.decode("latin-1")))  # EXIF/XMP zapisane jako tekst
    return out


def file_texts(path: str) -> list[tuple[str, str]]:
    """[(nazwa części, tekst)] – dla ZIP-ów (OOXML) każda część XML osobno, także w osadzonych plikach."""
    if path.lower().endswith(".pdf"):
        from ..formats.pdf import pdf_texts

        return pdf_texts(path)
    if zipfile.is_zipfile(path):
        return _zip_texts(path)
    with open(path, "rb") as fh:
        return [("", decode_bytes(fh.read())[0])]


def build_needles(entities) -> list[tuple[str, str]]:
    """[(rodzaj, igła)] – 'w' = słowo/fraza, 'd' = ciąg cyfr."""
    needles: set[tuple[str, str]] = set()
    for e in entities:
        if not e.enabled:
            continue
        for s in e.surfaces | {e.label}:
            s = s.strip()
            if e.category in NUMERIC and len(digits_only(s)) >= 6:
                needles.add(("d", digits_only(s)))
            elif len(s) >= 4:
                needles.add(("w", s.casefold()))
    return sorted(needles)


def leak_check(path: str, needles: list[tuple[str, str]]) -> list[dict]:
    found = []
    for part, text in file_texts(path):
        cf = text.casefold()
        digits = collapse_digit_separators(text)
        for kind, n in needles:
            if kind == "d":
                hit = re.search(r"(?<!\d)" + re.escape(n) + r"(?!\d)", digits)
            else:
                hit = re.search(r"(?<![\w])" + re.escape(n) + r"(?![\w])", cf)
            if hit:
                found.append({"part": part, "needle_len": len(n)})
    return found
