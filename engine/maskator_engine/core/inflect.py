"""Regułowa odmiana polskich imion i nazwisk przez przypadki (offline, bez słowników zewnętrznych).

Przypadki: 0 mianownik, 1 dopełniacz, 2 celownik, 3 biernik, 4 narzędnik, 5 miejscownik, 6 wołacz.

Odmiana służy do dwóch rzeczy:
* przy anonimizacji – „Jana Nowaka” zostaje rozpoznany jako ta sama osoba co „Jan Nowak”,
  a fałszywka trafia w tym samym przypadku („Piotra Zielińskiego”),
* przy przywracaniu – forma fałszywki w danym przypadku wraca jako oryginał w tym samym przypadku.

Każda funkcja zwraca (formy, pewność). Pewność False oznacza, że reguła była zgadywana –
takie miejsca raport przywracania oznacza do ręcznej weryfikacji.
"""

from __future__ import annotations

from functools import lru_cache

from .names import first_names, guess_gender, known_surnames

CASES = ("mianownik", "dopełniacz", "celownik", "biernik", "narzędnik", "miejscownik", "wołacz")
Forms = list[str]

_SOFTEN = {"ń": "ni", "ś": "si", "ć": "ci", "ź": "zi"}
# imiona z „e ruchomym” spoza reguły -ek/-eł (Kacper → Kacpra)
_FLEETING = {"Kacper": "Kacpr", "Aleksander": "Aleksandr", "Lew": "Lw", "Ksawer": "Ksawer"}


def _masc_loc(stem: str) -> tuple[str, bool]:
    if stem.endswith(("sz", "cz", "rz", "ż", "dz", "dż", "ch", "c", "j", "l", "k", "g", "h", "i")):
        return stem + "u", True
    if stem.endswith("ł"):
        return stem[:-1] + "le", True
    if stem.endswith("st"):
        return stem[:-2] + "ście", True
    if stem.endswith("r"):
        return stem + "ze", True
    if stem.endswith("t"):
        return stem[:-1] + "cie", True
    if stem.endswith("d"):
        return stem[:-1] + "dzie", True
    if stem.endswith(("n", "m", "s", "z", "w", "b", "p", "f")):
        return stem + "ie", True
    return stem + "ie", False


def _masc_noun(n: str, surname: bool) -> tuple[Forms, bool]:
    stem, certain = n, True
    if n in _FLEETING:
        stem = _FLEETING[n]
    elif n.endswith("ek") and len(n) > 3:
        stem = n[:-2] + "k"
    elif n.endswith("eł") and len(n) > 3:
        stem = n[:-2] + "ł"
    elif surname and n.endswith("el") and len(n) > 4:
        stem, certain = n[:-2] + "l", False
    elif surname and n.endswith("ec") and len(n) > 4:
        stem, certain = n[:-2] + "c", False
    elif n.endswith("ień") and len(n) > 4:
        stem, certain = n[:-3] + "ni", False
    elif n[-1] in _SOFTEN:
        stem = n[:-1] + _SOFTEN[n[-1]]
    gen = stem + "a"
    dat = stem + "owi"
    ins = stem + ("iem" if stem.endswith(("k", "g")) else "em")
    loc, ok = _masc_loc(stem)
    return [n, gen, dat, gen, ins, loc, loc], certain and ok


def _adj_masc(n: str) -> Forms:
    base = n[:-1] if n.endswith("y") else n
    return [n, base + "ego", base + "emu", base + "ego", n + "m", n + "m", n]


def _adj_fem(n: str) -> Forms:
    stem = n[:-1]
    return [n, stem + "iej", stem + "iej", stem + "ą", stem + "ą", stem + "iej", n]


def _fem_dat(stem: str) -> tuple[str, bool]:
    if stem.endswith("st"):
        return stem[:-2] + "ście", True
    if stem.endswith("k"):
        return stem[:-1] + "ce", True
    if stem.endswith("g"):
        return stem[:-1] + "dze", True
    if stem.endswith("ch"):
        return stem[:-2] + "sze", True
    if stem.endswith("t"):
        return stem[:-1] + "cie", True
    if stem.endswith("d"):
        return stem[:-1] + "dzie", True
    if stem.endswith("r"):
        return stem + "ze", True
    if stem.endswith("ł"):
        return stem[:-1] + "le", True
    if stem.endswith(("n", "m", "w", "b", "p", "f", "s", "z")):
        return stem + "ie", True
    return stem + "ie", False


def _fem_noun(n: str) -> tuple[Forms, bool]:
    """Rzeczowniki zakończone na -a (imiona żeńskie, nazwiska typu Sikora, imiona typu Kuba)."""
    stem = n[:-1]
    certain = True
    if stem.endswith("i"):
        dimin = stem.endswith(("si", "zi", "ci", "ni", "dzi"))
        gdl = stem if dimin else stem + "i"
        voc = stem + ("u" if dimin else "o")
        return [n, gdl, gdl, stem + "ę", stem + "ą", gdl, voc], True
    if stem.endswith(("j", "l")):
        gdl = stem + "i"
        voc = stem + ("u" if len(stem) <= 2 else "o")
        return [n, gdl, gdl, stem + "ę", stem + "ą", gdl, voc], True
    if stem.endswith(("cz", "rz", "sz", "ż", "c", "dz")):
        gdl = stem + "y"
        return [n, gdl, gdl, stem + "ę", stem + "ą", gdl, stem + "o"], True
    gen = stem + ("i" if stem.endswith(("k", "g")) else "y")
    dat, certain = _fem_dat(stem)
    return [n, gen, dat, stem + "ę", stem + "ą", dat, stem + "o"], certain


def _indecl(n: str) -> Forms:
    return [n] * 7


def _decline_part(part: str, gender: str, surname: bool) -> tuple[Forms, bool]:
    if len(part) < 2:
        return _indecl(part), False
    low = part.lower()
    if gender == "m":
        if surname and low.endswith(("ski", "cki", "dzki")) or low.endswith(("i", "y")):
            return _adj_masc(part), True
        if low.endswith("a"):
            return _fem_noun(part)
        if low.endswith(("o", "e", "u", "é")):
            return _indecl(part), False
        return _masc_noun(part, surname)
    # kobieta
    if surname:
        if low.endswith(("ska", "cka", "dzka")):
            return _adj_fem(part), True
        if low.endswith("a"):
            return _fem_noun(part)
        return _indecl(part), True  # Nowak, Krawczyk – nazwiska kobiet nie odmieniają się
    if low.endswith("a"):
        return _fem_noun(part)
    return _indecl(part), False


def decline(word: str, gender: str, surname: bool = False) -> tuple[Forms, bool]:
    """Odmienia imię lub nazwisko (także dwuczłonowe z łącznikiem)."""
    parts = word.split("-")
    all_forms: list[Forms] = []
    certain = True
    for p in parts:
        f, ok = _decline_part(p, gender, surname)
        all_forms.append(f)
        certain = certain and ok
    return ["-".join(f[c] for f in all_forms) for c in range(7)], certain


def person_forms(first: str, last: str, gender: str | None = None) -> dict:
    g = gender or guess_gender(first)
    ff, ok1 = decline(first, g) if first else ([""] * 7, True)
    lf, ok2 = decline(last, g, surname=True) if last else ([""] * 7, True)
    full = [f"{a} {b}".strip() for a, b in zip(ff, lf)]
    return {"gender": g, "first": ff, "last": lf, "full": full, "certain": ok1 and ok2}


@lru_cache(maxsize=1)
def first_name_index() -> dict[str, list[tuple[str, str, frozenset[int]]]]:
    """forma imienia -> [(mianownik, płeć, zbiór przypadków)]"""
    idx: dict[str, dict[tuple[str, str], set[int]]] = {}
    for name, g in first_names().items():
        forms, _ = decline(name, g)
        for c, f in enumerate(forms):
            idx.setdefault(f, {}).setdefault((name, g), set()).add(c)
    return {f: [(n, g, frozenset(cs)) for (n, g), cs in d.items()] for f, d in idx.items()}


_REVERSE_ENDINGS = [
    ("iego", ["i"]), ("iemu", ["i"]), ("ego", ["y", "i"]), ("emu", ["y", "i"]),
    ("iej", ["a"]), ("owi", [""]), ("iem", [""]), ("em", [""]), ("im", ["i"]), ("ym", ["y"]),
    ("ście", ["st"]), ("cie", ["t", "ta"]), ("dzie", ["d", "da"]), ("rze", ["r", "ra"]), ("le", ["ł", "ła"]),
    ("ce", ["ka"]), ("dze", ["ga"]), ("ie", ["", "a"]), ("ą", ["a"]), ("ę", ["a"]), ("y", ["a"]),
    ("i", ["a", "ia"]), ("a", ["", "ek", "eł", "el", "ec"]), ("u", ["", "ek"]), ("o", ["a"]),
]


def lemmatize_surname(form: str, gender: str, cases: frozenset[int] | set[int] | None = None) -> str | None:
    """Odtwarza mianownik nazwiska z formy przypadku (sprawdzając regułami odmiany)."""
    vowels = "aąeęioóuy"
    cands: list[str] = []
    for ending, repls in _REVERSE_ENDINGS:
        if form.endswith(ending) and len(form) - len(ending) >= 2:
            base = form[: -len(ending)]
            # e ruchome: Dudka → Dudek, Pawła → Paweł (gdy przed k/ł stoi spółgłoska)
            if len(base) >= 3 and base[-1] in "kł" and base[-2] not in vowels and base[-2] not in "sc":
                cands.append(base[:-1] + "e" + base[-1])
            for r in repls:
                if r in ("ek", "eł", "el", "ec"):
                    continue
                cands.append(base + r)
    cands.append(form)  # forma nieodmienna – sprawdzana na końcu
    seen = set()
    want = set(cases) if cases else set(range(7))
    matching = []
    for c in cands:
        if c in seen or len(c) < 2:
            continue
        seen.add(c)
        forms, _ = decline(c, gender, surname=True)
        if any(forms[k] == form for k in want):
            matching.append(c)
    if not matching:
        return None
    known = known_surnames()
    for c in matching:
        if c in known:
            return c
    return matching[0]


def cases_of(form: str, forms: Forms) -> frozenset[int]:
    return frozenset(i for i, f in enumerate(forms) if f == form)
