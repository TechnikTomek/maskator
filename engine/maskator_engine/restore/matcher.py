"""Wyszukiwanie tokenów i fałszywek w odpowiedzi AI – odporne na to, co AI robi z tekstem.

Obsługiwane zniekształcenia:
* tokeny: [OSOBA_1], [Osoba_1], OSOBA_1, [OSOBA 1], OSOBA-1, [OSOBY_1] (odmiana nazwy kategorii),
* fałszywki: zmiana wielkości liter, inne odstępy/łączniki, numery bez separatorów lub z innymi,
  odmiana przez przypadki („Piotra Zielińskiego” → „Jana Nowaka”),
* nieznana forma nazwiska (np. zdrobnienie) → dopasowanie po rdzeniu, oznaczone jako NIEPEWNE.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from ..core.categories import TOKEN_ALIASES
from ..core.leakcheck import NUMERIC
from ..core.textutil import digit_pattern, digits_only, flexible_ws, match_case, norm_key

_ALIAS_ALT = "|".join(sorted((re.escape(a) for a in TOKEN_ALIASES), key=len, reverse=True))
TOKEN_RE = re.compile(
    rf"(\[\s*)?(?<![\w])({_ALIAS_ALT})([  ]*[_\-–][  ]*|[  ]+|)(\d{{1,4}})(?![\w])(\s*\])?",
    re.IGNORECASE,
)


@dataclass
class Match:
    id: str
    unit_id: str
    loc: str
    start: int
    end: int
    found: str
    replacement: str
    kind: str  # token | fake | fuzzy
    sure: bool
    entry: int
    context: str = ""
    note: str = ""


def _context(text: str, s: int, e: int, width: int = 40) -> str:
    return text[max(0, s - width):s] + "⟦" + text[s:e] + "⟧" + text[e:e + width]


class Matcher:
    def __init__(self, session: dict):
        self.session = session
        self.entries: list[dict] = session.get("entries", [])
        self.token_map: dict[str, int] = session.get("token_map", {})
        self._build_fake_index()

    def _build_fake_index(self) -> None:
        self.text_pairs: dict[str, list[tuple[str, int, bool, str]]] = {}
        self.digit_pairs: dict[str, list[tuple[str, int, bool, str]]] = {}
        self.digit_variants: dict[str, list[tuple[str, int, bool, str]]] = {}
        text_patterns, digit_patterns = [], []
        self.fuzzy: list[tuple[re.Pattern, str, int]] = []
        for idx, ent in enumerate(self.entries):
            if ent.get("mode") != "fake":
                continue
            numeric = ent["cat"] in NUMERIC
            for fake, orig, part, certain in ent.get("pairs", []):
                if not fake:
                    continue
                if numeric and len(digits_only(fake)) >= 6:
                    variants = [(digits_only(fake), self.digit_pairs)]
                    if ent["cat"] == "TELEFON" and len(variants[0][0]) > 9:
                        variants.append((variants[0][0][-9:], self.digit_variants))  # AI często pomija +48
                    for k, table in variants:
                        table.setdefault(k, []).append((orig, idx, certain, part))
                        if ent["cat"] == "IBAN":
                            prefix = r"(?:[A-Za-z]{2}[ \u00a0]?)?"  # PL… – AI może dopisać lub pominąć kod kraju
                        elif ent["cat"] == "TELEFON":
                            prefix = r"\+?"
                        else:
                            prefix = ""
                        digit_patterns.append(prefix + digit_pattern(k))
                else:
                    k = norm_key(fake)
                    self.text_pairs.setdefault(k, []).append((orig, idx, certain, part))
                    text_patterns.append(flexible_ws(fake))
            if ent["cat"] == "OSOBA" and ent.get("orig_forms"):
                fake_last = (ent.get("fake") or "").split(" ")[-1]
                if len(fake_last) >= 5:
                    stem = fake_last[:-2]
                    rx = re.compile(r"(?<![\w])" + re.escape(stem) + r"\w{0,5}(?![\w])", re.IGNORECASE)
                    self.fuzzy.append((rx, ent["orig_forms"]["last"][0], idx))
        uniq_t = sorted(set(text_patterns), key=len, reverse=True)
        uniq_d = sorted(set(digit_patterns), key=len, reverse=True)
        self.text_rx = re.compile(r"(?<![\w])(?:" + "|".join(uniq_t) + r")(?![\w])", re.IGNORECASE) if uniq_t else None
        self.digit_rx = re.compile(r"(?<![\w])(?:" + "|".join(uniq_d) + r")(?![\w])", re.IGNORECASE) if uniq_d else None

    # ------------------------------------------------------------ tokeny

    def _token(self, m: re.Match) -> tuple[int, int, int | None, str, bool]:
        open_b, alias, sep, num, close_b = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
        cat, case = TOKEN_ALIASES.get(alias.upper(), (None, 0))
        start, end = m.start(), m.end()
        # nawias zjadamy tylko w parze – pojedynczy należy do tekstu AI
        if bool(open_b) != bool(close_b):
            if open_b:
                start += len(open_b)
            else:
                end -= len(close_b)
        bracketed = bool(open_b and close_b)
        upper = alias.isupper()
        if bracketed or sep.strip():  # [Osoba_1], OSOBA_1, Email-2
            sure = True
        elif upper:
            sure = False  # „OSOBA 1” bez nawiasów
        else:
            return start, end, None, "", False  # „osoba 1” w zwykłym tekście – nie ruszamy
        token = f"[{cat}_{int(num)}]"
        idx = self.token_map.get(token)
        if idx is None:
            return start, end, -1, token, sure
        ent = self.entries[idx]
        orig = ent.get("orig", "")
        if ent["cat"] == "OSOBA" and ent.get("orig_forms") and case:
            orig = ent["orig_forms"]["full"][case] or orig
        return start, end, idx, orig, sure

    # ------------------------------------------------------------ główna funkcja

    def find(self, units) -> tuple[list[Match], list[dict]]:
        matches: list[Match] = []
        unknown: list[dict] = []
        n = 0
        for u in units:
            text = u.text
            cands: list[tuple[int, int, int, Match]] = []  # (priorytet, start, end, match)
            for m in TOKEN_RE.finditer(text):
                s, e, idx, repl, sure = self._token(m)
                if idx is None:
                    continue
                if idx == -1:
                    if not sure:
                        continue
                    unknown.append({"unit_id": u.id, "loc": u.loc, "found": text[s:e], "token": repl,
                                    "context": _context(text, s, e)})
                    continue
                cands.append((0, s, e, Match("", u.id, u.loc, s, e, text[s:e], repl, "token", sure, idx)))
            for rx, table, key_fn in ((self.text_rx, self.text_pairs, norm_key), (self.digit_rx, self.digit_pairs, digits_only)):
                if rx is None:
                    continue
                for m in rx.finditer(text):
                    found = m.group()
                    opts = table.get(key_fn(found))
                    if not opts and table is self.digit_pairs:
                        opts = self.digit_variants.get(key_fn(found))
                    if not opts:
                        continue
                    origs = {o[0] for o in opts}
                    orig, idx, certain, part = opts[0]
                    sure = certain and len(origs) == 1
                    note = "" if len(origs) == 1 else "kilka możliwych oryginałów: " + ", ".join(sorted(origs))
                    repl = match_case(found, orig) if key_fn is norm_key else orig
                    cands.append((1, m.start(), m.end(), Match("", u.id, u.loc, m.start(), m.end(), found, repl,
                                                                "fake", sure, idx, note=note)))
            for rx, orig_last, idx in self.fuzzy:
                for m in rx.finditer(text):
                    cands.append((2, m.start(), m.end(), Match("", u.id, u.loc, m.start(), m.end(), m.group(),
                                                                match_case(m.group(), orig_last), "fuzzy", False, idx,
                                                                note="nietypowa forma nazwiska – sprawdź odmianę")))
            # „sp. z o.o.” + kropka kończąca zdanie → jedna kropka
            for _, _, _, mt in cands:
                if mt.replacement.endswith(".") and text[mt.end:mt.end + 1] == "." and not mt.found.endswith("."):
                    mt.end += 1
                    mt.found += "."
            taken: list[tuple[int, int]] = []
            for prio, s, e, mt in sorted(cands, key=lambda c: (c[0], -(c[3].end - c[1]), c[1])):
                e = mt.end
                if any(s < te and ts < e for ts, te in taken):
                    continue
                taken.append((s, e))
                n += 1
                mt.id = f"M{n}"
                mt.context = _context(text, s, e)
                matches.append(mt)
        matches.sort(key=lambda m: (m.unit_id, m.start))
        return matches, unknown

    def missing(self, matches: list[Match]) -> list[dict]:
        hit = {m.entry for m in matches}
        out = []
        for idx, ent in enumerate(self.entries):
            if ent.get("mode") in ("token", "fake") and idx not in hit:
                out.append({"entry": idx, "category": ent["cat"], "mode": ent["mode"],
                            "replacement": ent.get("token") or ent.get("fake", ""), "original": ent.get("orig", "")})
        return out


def match_to_dict(m: Match) -> dict:
    return asdict(m)
