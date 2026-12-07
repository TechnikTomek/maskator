"""Mapa encji sesji: oryginał ↔ token / fałszywka, wystąpienia w dokumentach i zapis do sejfu."""

from __future__ import annotations

from dataclasses import dataclass, field

from . import inflect
from .company import split_company
from .fakes import FakeFactory, reformat_like
from .textutil import digits_only, match_case, norm_key

_NUMERIC_FMT = {"TELEFON", "PESEL", "NIP", "REGON", "IBAN", "KARTA", "KRS"}

REDACT_CHAR = "█"


@dataclass
class Occurrence:
    doc_id: str
    unit_id: str
    start: int
    end: int
    surface: str
    case: int = 0
    part: str = "full"  # full | full_rev | first | last | value

    @property
    def oid(self) -> str:
        return f"{self.doc_id}|{self.unit_id}|{self.start}"


@dataclass
class Entity:
    eid: str
    category: str
    key: str
    label: str
    mode: str = "token"
    enabled: bool = True
    token: str = ""
    fake: str = ""
    person: dict | None = None  # {first,last,gender,forms}
    fake_person: dict | None = None
    occurrences: list[Occurrence] = field(default_factory=list)
    surfaces: set[str] = field(default_factory=set)

    # -------------------------------------------------------------- zamienniki

    def ensure_fake(self, factory: FakeFactory) -> None:
        if self.category == "OSOBA" and self.person:
            if not self.fake_person:
                p = self.person
                self.fake_person = factory.person(p["gender"], p["first"], p["last"])
                fp = self.fake_person
                self.fake = f"{fp['first']} {fp['last']}".strip()
        elif not self.fake:
            self.fake = factory.value(self.category, self.label)

    def replacement(self, occ: Occurrence) -> str:
        if self.mode == "redact":
            return REDACT_CHAR * max(3, len(occ.surface))
        if self.mode == "token":
            return self.token
        if self.category == "OSOBA" and self.fake_person:
            f = self.fake_person["forms"]
            c = occ.case
            if occ.part == "first":
                r = f["first"][c] or f["full"][c]
            elif occ.part == "last":
                r = f["last"][c] or f["full"][c]
            elif occ.part == "full_rev":
                r = f"{f['last'][c]} {f['first'][c]}".strip()
            else:
                r = f["full"][c]
            return match_case(occ.surface, r)
        return self.fake_for(occ.surface)

    def fake_for(self, surface: str) -> str:
        """Fałszywka w zapisie konkretnego wystąpienia („601 234 567” vs „+48 601-234-567”)."""
        if self.fake and self.category == "FIRMA":
            core, suffix = split_company(surface)
            if not suffix:  # wzmianka bez formy prawnej („InPost”) → fałszywka też bez niej
                return split_company(self.fake)[0] or self.fake
            return self.fake
        if not self.fake or self.category not in _NUMERIC_FMT:
            return self.fake
        fd, sd = digits_only(self.fake), digits_only(surface)
        if len(fd) == len(sd):
            return reformat_like(surface, fd)
        if self.category == "TELEFON" and len(sd) >= 9 and len(fd) >= 9:
            return reformat_like(surface, sd[: len(sd) - 9] + fd[-9:])
        return self.fake

    def preview(self) -> str:
        if self.mode == "redact":
            return REDACT_CHAR * max(3, len(self.label))
        if self.mode == "token":
            return self.token
        return self.fake or "…"

    # -------------------------------------------------------------- zapis do sejfu

    def vault_record(self) -> dict | None:
        """Rekord do zaszyfrowanego sejfu. Dla zaczernień NIE zapisujemy oryginału (nieodwracalność)."""
        if not self.enabled:
            return None
        rec: dict = {"cat": self.category, "mode": self.mode}
        if self.mode == "redact":
            rec["count"] = len(self.occurrences)
            return rec
        rec["orig"] = self.label
        rec["surfaces"] = sorted(self.surfaces)
        if self.category == "OSOBA" and self.person:
            pf = inflect.person_forms(self.person["first"], self.person["last"], self.person["gender"])
            rec["orig_forms"] = {"full": pf["full"], "first": pf["first"], "last": pf["last"],
                                 "certain": pf["certain"]}
        if self.mode == "token":
            rec["token"] = self.token
        else:
            rec["fake"] = self.fake
            rec["pairs"] = self.fake_pairs()
        return rec

    def fake_pairs(self) -> list[list]:
        """Lista [forma_fałszywki, forma_oryginału, rodzaj, pewność] – podstawa przywracania."""
        pairs: list[list] = []
        if self.category == "OSOBA" and self.person and self.fake_person:
            of = inflect.person_forms(self.person["first"], self.person["last"], self.person["gender"])
            ff = self.fake_person["forms"]
            certain = of["certain"]
            for c in range(7):
                if ff["full"][c] and of["full"][c]:
                    pairs.append([ff["full"][c], of["full"][c], "full", certain])
                if ff["last"][c] and ff["first"][c]:
                    pairs.append([f"{ff['last'][c]} {ff['first'][c]}", f"{of['last'][c]} {of['first'][c]}", "full_rev", certain])
                if ff["last"][c] and of["last"][c]:
                    pairs.append([ff["last"][c], of["last"][c], "last", certain])
                if ff["first"][c] and of["first"][c]:
                    pairs.append([ff["first"][c], of["first"][c], "first", certain])
            # oryginalne zapisy wprost z dokumentu (np. nietypowa odmiana) – pewne
            for occ in self.occurrences:
                pairs.append([self.replacement_fake_for(occ), occ.surface, occ.part, True])
        else:
            for s in sorted(self.surfaces) or [self.label]:
                pairs.append([self.fake_for(s), s, "value", True])
        uniq: dict[str, list] = {}
        for p in pairs:
            uniq.setdefault(norm_key(p[0]) + "|" + p[1], p)
        return list(uniq.values())

    def replacement_fake_for(self, occ: Occurrence) -> str:
        mode = self.mode
        self.mode = "fake"
        try:
            return self.replacement(occ)
        finally:
            self.mode = mode


def label_for(category: str, surface: str, meta: dict | None) -> str:
    if category == "OSOBA" and meta:
        return f"{meta.get('first', '')} {meta.get('last', '')}".strip()
    return surface.strip()
