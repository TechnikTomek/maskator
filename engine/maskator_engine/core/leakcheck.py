"""Kontrola wycieków: czy w zapisanym pliku (łącznie z XML i metadanymi) nie został żaden oryginał."""

from __future__ import annotations

import html
import re
import zipfile

from ..formats.txt import decode_bytes
from .textutil import collapse_digit_separators, digits_only

NUMERIC = {"PESEL", "NIP", "REGON", "IBAN", "KARTA", "TELEFON", "DOWOD", "PASZPORT"}


def file_texts(path: str) -> list[tuple[str, str]]:
    """[(nazwa części, tekst)] – dla ZIP-ów (OOXML) każda część XML osobno."""
    if zipfile.is_zipfile(path):
        out = []
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                data = z.read(name)
                if name.endswith((".xml", ".rels", ".vml", ".txt")) or b"<?xml" in data[:100]:
                    out.append((name, html.unescape(data.decode("utf-8", errors="ignore"))))
        return out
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
