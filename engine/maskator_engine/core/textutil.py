"""Narzędzia tekstowe: nakładanie zamian na runy formatowania, normalizacja, wielkość liter."""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable

Span = tuple[int, int, str]  # (start, end, nowy_tekst)

UPPER = "A-ZĄĆĘŁŃÓŚŹŻ"
LOWER = "a-ząćęłńóśźż"
WORD_L = r"(?<![\w])"
WORD_R = r"(?![\w])"


def clean_spans(spans: Iterable[Span]) -> list[Span]:
    """Sortuje i odrzuca zachodzące na siebie zamiany (wygrywa pierwsza/dłuższa)."""
    out: list[Span] = []
    for s in sorted(spans, key=lambda x: (x[0], -(x[1] - x[0]))):
        if s[1] <= s[0]:
            continue
        if out and s[0] < out[-1][1]:
            continue
        out.append(s)
    return out


def apply_spans(text: str, spans: Iterable[Span]) -> str:
    parts: list[str] = []
    pos = 0
    for start, end, repl in clean_spans(spans):
        parts.append(text[pos:start])
        parts.append(repl)
        pos = end
    parts.append(text[pos:])
    return "".join(parts)


def distribute(runs: list[str], spans: Iterable[Span]) -> list[str]:
    """Nakłada zamiany na tekst podzielony na runy (fragmenty o różnym formatowaniu).

    Nowy tekst trafia do runu, w którym zaczyna się zamieniany fragment
    (dziedziczy jego formatowanie), a znaki z kolejnych runów są usuwane.
    """
    owner: list[int] = []
    for k, r in enumerate(runs):
        owner.extend([k] * len(r))
    text = "".join(runs)
    pieces: list[list[str]] = [[] for _ in runs]
    spans_l = clean_spans(spans)
    si = 0
    p = 0
    n = len(text)
    while p < n:
        if si < len(spans_l) and p == spans_l[si][0]:
            start, end, repl = spans_l[si]
            pieces[owner[p]].append(repl)
            p = end
            si += 1
            continue
        pieces[owner[p]].append(text[p])
        p += 1
    return ["".join(x) for x in pieces]


def match_case(template: str, repl: str) -> str:
    """Przenosi styl wielkości liter (WIELKIE / małe) ze znalezionego tekstu na zamiennik."""
    letters = [c for c in template if c.isalpha()]
    if len(letters) >= 2 and all(c.isupper() for c in letters):
        return repl.upper()
    if letters and all(c.islower() for c in letters):
        return repl.lower()
    return repl


def norm_key(text: str) -> str:
    """Klucz porównawczy: NFKC, małe litery, pojedyncze spacje, ujednolicone myślniki."""
    t = unicodedata.normalize("NFKC", text)
    t = t.replace("­", "")
    t = re.sub(r"[‐-―−]", "-", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t.casefold()


def digits_only(text: str) -> str:
    return re.sub(r"\D", "", text)


def collapse_digit_separators(text: str) -> str:
    """Usuwa separatory wewnątrz grup cyfr (spacje, myślniki, kropki) – do wyszukiwania numerów."""
    return re.sub(r"(?<=\d)[  \-./]+(?=\d)", "", text)


def flexible_ws(literal: str) -> str:
    """Wzorzec regex dopasowujący tekst z dowolnymi białymi znakami i łącznikami."""
    parts = re.split(r"\s+", literal.strip())
    return r"[\s ]+".join(re.escape(p).replace(r"\-", r"[\-‐-―]") for p in parts)


def digit_pattern(literal: str) -> str:
    """Wzorzec dopasowujący ciąg cyfr (i liter) niezależnie od separatorów."""
    chars = [c for c in literal if c.isalnum()]
    return r"[\s \-.]?".join(re.escape(c) for c in chars)
