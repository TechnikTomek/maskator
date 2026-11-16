"""Automatyczne wykrywanie danych wrażliwych (regex + sumy kontrolne + słownik imion).

Wynikiem są kandydaci Hit(start, end, kategoria, klucz, meta). Klucz identyfikuje encję –
różne zapisy tej samej wartości (np. „600 123 456” i „600-123-456”, „Jan Nowak” i „Jana Nowaka”)
dostają ten sam klucz, więc dostają ten sam token / tę samą fałszywkę.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from ..core import inflect
from ..core.names import known_surnames
from ..core.textutil import LOWER, UPPER, digits_only, norm_key
from . import validators as v


@dataclass
class Hit:
    start: int
    end: int
    category: str
    key: str
    text: str
    priority: int = 50
    meta: dict = field(default_factory=dict)


def _ctx(text: str, start: int, width: int = 30) -> str:
    return text[max(0, start - width):start].lower()


# ---------------------------------------------------------------- wzorce

RE_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}(?![\w-])")
RE_URL = re.compile(r"(?<![\w@])(?:https?://|www\.)[^\s<>\"'(){}\[\]]+", re.IGNORECASE)
RE_IBAN_PL = re.compile(r"(?<![\w])(?:PL[  ]?)?\d{2}(?:[  -]?\d{4}){6}(?!\d)", re.IGNORECASE)
RE_IBAN_ANY = re.compile(r"(?<![\w])[A-Z]{2}\d{2}(?:[  ]?[A-Z0-9]{4}){2,7}(?:[  ]?[A-Z0-9]{1,3})?(?![\w])")
RE_CARD = re.compile(r"(?<![\d\w])\d(?:[  -]?\d){12,18}(?![\d\w])")
RE_PESEL = re.compile(r"(?<!\d)\d{11}(?!\d)")
RE_NIP = re.compile(r"(?<![\w])(?:PL[  ]?)?(?:\d{3}[-  ]?\d{3}[-  ]?\d{2}[-  ]?\d{2}|\d{3}[-  ]\d{2}[-  ]\d{2}[-  ]\d{3})(?!\d)")
RE_REGON = re.compile(r"(?<!\d)(?:\d{14}|\d{9})(?!\d)")
RE_DOWOD = re.compile(r"(?<![\w])[A-Z]{3}[  ]?\d{6}(?![\w])")
RE_PASZPORT = re.compile(r"(?<![\w])[A-Z]{2}[  ]?\d{7}(?![\w])")
RE_PHONE = re.compile(
    r"(?<![\w+])(?:"
    r"(?:\+|00)48[  -]?\(?\d{2,3}\)?(?:[  -]?\d{2,3}){2,3}"  # +48 ...
    r"|(?:\+|00)(?!48)\d{1,3}[  -]?\(?\d{1,4}\)?(?:[  -]?\d{2,4}){2,4}"  # zagraniczne
    r"|\(?\d{2}\)?[  -]\d{3}[  -]\d{2}[  -]\d{2}"  # stacjonarny: 22 123 45 67
    r"|\d{3}[  -]\d{3}[  -]\d{3}"  # komórkowy: 600 123 456
    r")(?![\w])"
)
RE_POSTAL = re.compile(
    rf"(?<![\d\w-])\d{{2}}-\d{{3}}(?![\d\w])(?:[  ]+[{UPPER}][{LOWER}]+(?:[  -][{UPPER}][{LOWER}]+){{0,2}})?"
)
RE_STREET = re.compile(
    rf"(?<![\w])(?:ul\.|ulica|ulicy|al\.|aleja|alei|al|pl\.|plac|placu|os\.|osiedle|osiedlu)[  ]+"
    rf"[{UPPER}0-9][\w{LOWER}.\-]*(?:[  ]+[{UPPER}0-9][\w{LOWER}.\-]*){{0,3}}"
    r"[  ]+\d+[a-zA-Z]?(?:[  ]?(?:/|m\.?|lok\.?)[  ]?\d+[a-zA-Z]?)?",
)
RE_IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
RE_IPV6 = re.compile(r"(?<![\w:])(?:[0-9a-fA-F]{1,4}:){2,7}[0-9a-fA-F]{1,4}(?![\w:])")
_MONTHS = "stycznia|lutego|marca|kwietnia|maja|czerwca|lipca|sierpnia|września|października|listopada|grudnia"
RE_DATE = re.compile(
    rf"(?<!\d)(?:\d{{1,2}}[./-]\d{{1,2}}[./-](?:19|20)\d{{2}}|(?:19|20)\d{{2}}-\d{{2}}-\d{{2}}|\d{{1,2}}[  ]+(?:{_MONTHS})[  ]+(?:19|20)\d{{2}})(?:[  ]?r\.)?(?!\d)",
    re.IGNORECASE,
)
RE_AMOUNT = re.compile(
    r"(?<![\w,.])\d{1,3}(?:[  .]\d{3})*(?:,\d{1,2})?[  ]?(?:zł|PLN|złotych|EUR|euro|€|USD|\$)(?![\w])"
    r"|(?<![\w])(?:PLN|EUR|USD)[  ]?\d{1,3}(?:[  .]\d{3})*(?:,\d{1,2})?(?![\d])",
)
_COMPANY_SUFFIX = (
    r"(?i:sp\.[  ]?z[  ]?o\.[  ]?o\.(?:[  ]?sp\.[  ]?k\.)?|spółka z ograniczoną odpowiedzialnością"
    r"|spółka akcyjna|spółka jawna|spółka komandytowa|sp\.[  ]?k\.|sp\.[  ]?j\.|sp\.[  ]?p\.|s\.c\.|p\.s\.a\.)"
    r"|S\.A\.|SA(?![\w])"
)
RE_COMPANY = re.compile(
    rf"(?<![\w])(?:[„\"])?((?:[{UPPER}0-9&][\w{LOWER}&.'\-]*)(?:[  ]+(?:[{UPPER}0-9&][\w{LOWER}&.'\-]*|i|&)){{0,4}})(?:[”\"])?"
    rf"[  ]+({_COMPANY_SUFFIX})"
)
_WORD = rf"[{UPPER}][{LOWER}]+(?:-[{UPPER}][{LOWER}]+)?"
_WORD_UP = rf"[{UPPER}]{{2,}}(?:-[{UPPER}]{{2,}})?"
RE_NAME_PAIR = re.compile(rf"(?<![\w])({_WORD}|{_WORD_UP})[  ]+({_WORD}|{_WORD_UP})(?![\w])")

_NOT_SURNAME = {
    "Sp", "Pan", "Pani", "Państwo", "Ul", "Dział", "Firma", "Spółka", "Dyrektor", "Prezes", "Zarząd",
    "Umowa", "Projekt", "Faktura", "Biuro", "Oddział", "Polska", "Polski", "Bank", "Szanowny", "Szanowna",
    "Panem", "Pana", "Panu", "Panie", "Panią", "Panów", "Zleceniobiorca", "Zleceniodawca", "Kierownik", "Klient",
}


class Detector:
    def __init__(self, enabled: set[str] | None = None, custom_terms: list[tuple[str, str]] | None = None,
                 custom_regex: list[tuple[str, str]] | None = None):
        self.enabled = enabled
        self.custom_terms = custom_terms or []
        self.custom_regex = []
        for rx, cat in custom_regex or []:
            try:
                self.custom_regex.append((re.compile(rx), cat))
            except re.error:
                pass  # błędne wyrażenie użytkownika – pomijamy zamiast przerywać pracę

    def _on(self, cat: str) -> bool:
        return self.enabled is None or cat in self.enabled

    def detect(self, text: str) -> list[Hit]:
        hits: list[Hit] = []
        add = hits.append

        if self._on("EMAIL"):
            for m in RE_EMAIL.finditer(text):
                add(Hit(m.start(), m.end(), "EMAIL", "EMAIL:" + m.group().lower(), m.group(), 10))
        if self._on("URL"):
            for m in RE_URL.finditer(text):
                s = m.group().rstrip(".,;:!?")
                add(Hit(m.start(), m.start() + len(s), "URL", "URL:" + s.lower(), s, 12))
        if self._on("IBAN"):
            for rx in (RE_IBAN_PL, RE_IBAN_ANY):
                for m in rx.finditer(text):
                    if v.is_iban(m.group()):
                        d = re.sub(r"[^0-9A-Z]", "", m.group().upper())
                        d = d[2:] if d.startswith("PL") else d
                        add(Hit(m.start(), m.end(), "IBAN", "IBAN:" + d, m.group(), 15))
        if self._on("KARTA"):
            for m in RE_CARD.finditer(text):
                if v.is_luhn(m.group()) and not v.is_iban(m.group()):
                    add(Hit(m.start(), m.end(), "KARTA", "KARTA:" + digits_only(m.group()), m.group(), 18))
        if self._on("PESEL"):
            for m in RE_PESEL.finditer(text):
                if v.is_pesel(m.group()):
                    add(Hit(m.start(), m.end(), "PESEL", "PESEL:" + m.group(), m.group(), 20))
        if self._on("NIP"):
            for m in RE_NIP.finditer(text):
                if v.is_nip(m.group()):
                    add(Hit(m.start(), m.end(), "NIP", "NIP:" + digits_only(m.group()), m.group(), 22))
        if self._on("REGON") or self._on("TELEFON"):
            for m in RE_REGON.finditer(text):
                ctx = _ctx(text, m.start())
                g = m.group()
                if "regon" in ctx:
                    if v.is_regon(g):
                        add(Hit(m.start(), m.end(), "REGON", "REGON:" + g, g, 24))
                elif len(g) == 9 and re.search(r"tel|kom|fax|\+48|nr\.? kontakt", ctx):
                    add(Hit(m.start(), m.end(), "TELEFON", "TELEFON:" + g, g, 30))
                elif v.is_regon(g) and self._on("REGON"):
                    add(Hit(m.start(), m.end(), "REGON", "REGON:" + g, g, 40))
                elif len(g) == 9 and g[0] in "4567890" and self._on("TELEFON"):
                    add(Hit(m.start(), m.end(), "TELEFON", "TELEFON:" + g, g, 42))
        if self._on("DOWOD"):
            for m in RE_DOWOD.finditer(text):
                if v.is_dowod(m.group()):
                    add(Hit(m.start(), m.end(), "DOWOD", "DOWOD:" + re.sub(r"\s", "", m.group()), m.group(), 25))
        if self._on("PASZPORT"):
            for m in RE_PASZPORT.finditer(text):
                if v.is_paszport(m.group()):
                    add(Hit(m.start(), m.end(), "PASZPORT", "PASZPORT:" + re.sub(r"\s", "", m.group()), m.group(), 26))
        if self._on("TELEFON"):
            for m in RE_PHONE.finditer(text):
                d = digits_only(m.group())
                if 9 <= len(d) <= 15:
                    nat = d[2:] if d.startswith("48") and len(d) == 11 else d[4:] if d.startswith("0048") else d
                    add(Hit(m.start(), m.end(), "TELEFON", "TELEFON:" + nat, m.group(), 30))
        if self._on("ADRES"):
            for m in RE_STREET.finditer(text):
                end = m.end()
                pm = re.compile(r",?[  ]*").match(text, end)
                if pm:
                    post = RE_POSTAL.match(text, pm.end())
                    if post:
                        end = post.end()
                s = text[m.start():end]
                add(Hit(m.start(), end, "ADRES", "ADRES:" + norm_key(s), s, 32))
        if self._on("KOD"):
            for m in RE_POSTAL.finditer(text):
                add(Hit(m.start(), m.end(), "KOD", "KOD:" + norm_key(m.group()), m.group(), 34))
        if self._on("IP"):
            for m in RE_IPV4.finditer(text):
                if v.is_ip(m.group()) and m.group().count(".") == 3 and not _ctx(text, m.start(), 6).endswith(("v", "wersja ")):
                    add(Hit(m.start(), m.end(), "IP", "IP:" + m.group(), m.group(), 36))
            for m in RE_IPV6.finditer(text):
                if v.is_ip(m.group()):
                    add(Hit(m.start(), m.end(), "IP", "IP:" + m.group().lower(), m.group(), 36))
        if self._on("DATA"):
            for m in RE_DATE.finditer(text):
                ctx = _ctx(text, m.start(), 40)
                if re.search(r"ur\.|urodz|data ur", ctx):
                    add(Hit(m.start(), m.end(), "DATA", "DATA:" + norm_key(m.group()), m.group(), 38))
        if self._on("KWOTA"):
            for m in RE_AMOUNT.finditer(text):
                add(Hit(m.start(), m.end(), "KWOTA", "KWOTA:" + norm_key(m.group()), m.group(), 60))
        if self._on("FIRMA"):
            for m in RE_COMPANY.finditer(text):
                name = m.group(1)
                # odetnij słowa ogólne na początku („Umowa z ACME sp. z o.o.”)
                words = name.split()
                while len(words) > 1 and words[0].lower() in {"umowa", "firma", "spółka", "klient", "dostawca", "z", "w", "dla", "przez"}:
                    words = words[1:]
                start = m.start(1) + name.index(words[0])
                s = text[start:m.end()]
                add(Hit(start, m.end(), "FIRMA", "FIRMA:" + norm_key(s), s, 45))
        if self._on("OSOBA"):
            hits.extend(self._persons(text))
        for term, cat in self.custom_terms:
            if not term.strip():
                continue
            for m in re.finditer(r"(?<![\w])" + re.escape(term) + r"(?![\w])", text, re.IGNORECASE):
                add(Hit(m.start(), m.end(), cat, f"{cat}:" + norm_key(m.group()), m.group(), 5))
        for rx, cat in self.custom_regex:
            for m in rx.finditer(text):
                if m.end() > m.start():
                    add(Hit(m.start(), m.end(), cat, f"{cat}:" + norm_key(m.group()), m.group(), 6))
        return resolve_overlaps(hits)

    # ------------------------------------------------------------ osoby

    def _persons(self, text: str) -> list[Hit]:
        idx = inflect.first_name_index()
        words = list(re.finditer(rf"(?<![\w])(?:{_WORD}|{_WORD_UP})(?![\w])", text))
        cands = []
        for a, b in zip(words, words[1:]):
            gap = text[a.end():b.start()]
            if not gap or gap.strip(" \u00a0"):
                continue
            r = person_reading(a.group(), b.group(), idx, with_score=True)
            if r is None:
                continue
            score, first, last, gender, cases, order = r
            cands.append((score, a.start(), b.end(), first, last, gender, cases, order))
        out: list[Hit] = []
        taken: list[tuple[int, int]] = []
        for score, s, e, first, last, gender, cases, order in sorted(cands, key=lambda c: (-c[0], c[1])):
            if any(s < te and ts < e for ts, te in taken):
                continue
            taken.append((s, e))
            out.append(Hit(
                s, e, "OSOBA", f"OSOBA:{norm_key(first + ' ' + last)}", text[s:e], 47,
                {"first": first, "last": last, "gender": gender, "case": min(cases) if cases else 0, "part": order},
            ))
        return out


def _title(w: str) -> str:
    return "-".join(p[:1].upper() + p[1:].lower() for p in w.split("-"))


def person_reading(w1: str, w2: str, idx=None, with_score: bool = False):
    """Próbuje odczytać parę słów jako „Imię Nazwisko” lub „Nazwisko Imię” (w dowolnym przypadku)."""
    idx = idx or inflect.first_name_index()
    t1, t2 = _title(w1), _title(w2)
    best = None
    for fw, lw, order in ((t1, t2, "full"), (t2, t1, "full_rev")):
        if lw in _NOT_SURNAME or fw in _NOT_SURNAME:
            continue
        for lemma, gender, cases in idx.get(fw, []):
            last = inflect.lemmatize_surname(lw, gender, cases)
            score = 2
            if last is None:
                last, score = lw, 0
            if gender == "f" and 0 in cases and lw.endswith("a") and not lw.endswith(("ska", "cka", "dzka")) and last == lw:
                score -= 1  # „Jana Nowaka” raczej nie jest kobietą o nazwisku „Nowaka”
            if order == "full_rev":
                # odwrócona kolejność tylko dla rozpoznawalnych nazwisk („Kowalski Jan”)
                if not (last in known_surnames() or last.endswith(("ski", "cki", "dzki", "ska", "cka", "dzka"))):
                    continue
                score -= 1
            if lw in idx:  # dwa imiona obok siebie („Jan Paweł”)
                score -= 2
            if best is None or score > best[0]:
                best = (score, lemma, last, gender, cases, order)
    if best is None or best[0] < 0:
        return None
    return best if with_score else best[1:]


def resolve_overlaps(hits: list[Hit]) -> list[Hit]:
    hits = sorted(hits, key=lambda h: (h.priority, -(h.end - h.start), h.start))
    taken: list[tuple[int, int]] = []
    out: list[Hit] = []
    for h in hits:
        if any(h.start < e and s < h.end for s, e in taken):
            continue
        taken.append((h.start, h.end))
        out.append(h)
    return sorted(out, key=lambda h: h.start)
