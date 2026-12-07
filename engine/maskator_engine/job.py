"""Zadanie anonimizacji: jeden lub wiele plików ze WSPÓLNĄ mapą (batch).

Stan trzyma silnik; interfejs wywołuje mutacje (mark/unmark/set_mode) i dostaje snapshot.
"""

from __future__ import annotations

import os
import re
import time
from collections import Counter

from .core import inflect
from .core.categories import CATEGORIES, MODES
from .core.company import short_name
from .core.fakes import FakeFactory
from .core.instructions import ai_instruction
from .core.leakcheck import NUMERIC, build_needles, leak_check
from .core.mapping import Entity, Occurrence, label_for
from .core.session_id import new_session_id
from .core.textutil import digits_only, norm_key
from .detect.detector import Detector, person_reading
from .formats.base import Document, EngineError
from .formats.registry import open_document, output_name


class AnonJob:
    def __init__(self, settings: dict, vault=None):
        self.settings = settings
        self.vault = vault
        self.docs: dict[str, Document] = {}
        self.entities: dict[str, Entity] = {}
        self.by_key: dict[str, Entity] = {}
        self.counters: Counter = Counter()
        self.ignored_keys: set[str] = set()
        self.ignored_oids: set[str] = set()
        enabled = {c for c, (_, _, _, on) in CATEGORIES.items()}
        self.detector = Detector(enabled, settings.get("custom_terms"), settings.get("custom_regex"))
        self._eid = 0
        self._factory: FakeFactory | None = None

    # ------------------------------------------------------------ pliki

    def add_files(self, paths: list[str]) -> list[dict]:
        errors = []
        for p in paths:
            try:
                self._add_file(p)
            except EngineError as e:
                errors.append({"path": p, "code": e.code, "message": str(e)})
        self._propagate()
        return errors

    def _add_file(self, path: str) -> None:
        for d in self.docs.values():
            if os.path.abspath(d.path) == os.path.abspath(path):
                return
        doc = open_document(path)
        doc_id = f"D{len(self.docs) + 1}"
        self.docs[doc_id] = doc
        self._factory = None
        for u in doc.units:
            for h in self.detector.detect(u.text, ocr=getattr(u, "ocr", False)):
                if u.span_filter and not u.span_filter(h.start, h.end):
                    continue
                self._add_occurrence(doc_id, u.id, h.start, h.end, h.category, h.key, h.text, h.meta)

    def remove_file(self, doc_id: str) -> None:
        self.docs.pop(doc_id, None)
        for e in list(self.entities.values()):
            e.occurrences = [o for o in e.occurrences if o.doc_id != doc_id]
            if not e.occurrences:
                self._drop_entity(e)
        self._factory = None

    # ------------------------------------------------------------ encje

    def _new_entity(self, category: str, key: str, label: str, meta: dict | None) -> Entity:
        self._eid += 1
        self.counters[category] += 1
        mode = self.settings.get("default_modes", {}).get(category, "token")
        enabled = CATEGORIES.get(category, ("", "", "", True))[3]
        enabled = self.settings.get("enabled_categories", {}).get(category, enabled)
        e = Entity(f"E{self._eid}", category, key, label, mode=mode, enabled=enabled,
                   token=f"[{category}_{self.counters[category]}]")
        if category == "OSOBA" and meta and meta.get("first") is not None:
            e.person = {"first": meta["first"], "last": meta["last"], "gender": meta["gender"]}
        self.entities[e.eid] = e
        self.by_key[key] = e
        return e

    def _drop_entity(self, e: Entity) -> None:
        self.entities.pop(e.eid, None)
        if self.by_key.get(e.key) is e:
            self.by_key.pop(e.key)

    def _overlaps(self, doc_id: str, unit_id: str, start: int, end: int) -> list[tuple[Entity, Occurrence]]:
        out = []
        for e in self.entities.values():
            for o in e.occurrences:
                if o.doc_id == doc_id and o.unit_id == unit_id and o.start < end and start < o.end:
                    out.append((e, o))
        return out

    def _add_occurrence(self, doc_id, unit_id, start, end, category, key, surface, meta=None, force=False) -> Entity | None:
        if key in self.ignored_keys and not force:
            return None
        occ = Occurrence(doc_id, unit_id, start, end, surface,
                         case=(meta or {}).get("case", 0), part=(meta or {}).get("part", "value"))
        if occ.oid in self.ignored_oids and not force:
            return None
        if category == "OSOBA" and occ.part == "value":
            occ.part = "full"
        clashes = self._overlaps(doc_id, unit_id, start, end)
        if clashes:
            if not force:
                return None
            for e, o in clashes:
                e.occurrences.remove(o)
                if not e.occurrences:
                    self._drop_entity(e)
        e = self.by_key.get(key) or self._new_entity(category, key, label_for(category, surface, meta), meta)
        self.ignored_keys.discard(key)
        e.occurrences.append(occ)
        e.surfaces.add(surface)
        self._factory = None if e.mode == "fake" else self._factory
        return e

    def _all_units(self):
        for doc_id, d in self.docs.items():
            for u in d.units:
                yield doc_id, u

    def _merge_single_names(self) -> None:
        """„Panie Kowalski” / „pana Jerzego” to ta sama osoba co „Jan Kowalski” / „Jerzy Nowak” w tym samym
        zadaniu (gdy pasuje dokładnie jedna) – scalamy, żeby miała jeden token i jedną fałszywkę."""
        full = [e for e in self.entities.values() if e.category == "OSOBA" and e.person
                and e.person["first"] and e.person["last"]]
        merged = False
        for e in [x for x in self.entities.values() if x.category == "OSOBA" and x.person
                  and bool(x.person["first"]) != bool(x.person["last"]) and not getattr(x, "manual", False)]:
            p = e.person
            if p["last"]:
                cand = [f for f in full if f.person["last"] == p["last"] and f.person["gender"] == p["gender"]]
            else:
                cand = [f for f in full if f.person["first"] == p["first"]]
            if len(cand) != 1:
                continue
            t = cand[0]
            for o in e.occurrences:
                if o.part == "full":
                    o.part = "last" if p["last"] else "first"
            t.occurrences.extend(e.occurrences)
            t.surfaces |= e.surfaces
            self._drop_entity(e)
            self.by_key[e.key] = t
            merged = True
        if merged:  # numeracja tokenów bez dziur: [OSOBA_1], [OSOBA_2], …
            n = 0
            for x in self.entities.values():
                if x.category == "OSOBA":
                    n += 1
                    x.token = f"[OSOBA_{n}]"
            self.counters["OSOBA"] = n

    def _propagate(self) -> None:
        """Dopisuje wystąpienia samych nazwisk/imion znanych osób oraz ręcznie zaznaczonych fraz."""
        self._merge_single_names()
        persons = [e for e in self.entities.values() if e.category == "OSOBA" and e.person]
        first_count = Counter(p.person["first"] for p in persons)
        for e in persons:
            p = e.person
            pf = inflect.person_forms(p["first"], p["last"], p["gender"])
            words: dict[str, tuple[str, int]] = {}
            for c, f in enumerate(pf["last"]):
                if f and len(f) >= 3:
                    words.setdefault(f, ("last", c))
            if first_count[p["first"]] == 1:
                for c, f in enumerate(pf["first"]):
                    if f and len(f) >= 3:
                        words.setdefault(f, ("first", c))
            if not words:
                continue
            rx = re.compile(r"(?<![\w])(" + "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) + r")(?![\w])")
            for doc_id, u in self._all_units():
                for m in rx.finditer(u.text):
                    part, case = words[m.group(1)]
                    self._add_occurrence(doc_id, u.id, m.start(), m.end(), "OSOBA", e.key, m.group(),
                                         {"case": case, "part": part})
        # firmy: sama nazwa bez formy prawnej („InPost” po „InPost sp. z o.o.”), także odmieniona („InPostu”)
        for e in [x for x in self.entities.values() if x.category == "FIRMA"]:
            cores = {c for c in (short_name(s) for s in e.surfaces | {e.label}) if c}
            if not cores:
                continue
            alts = []
            for c in sorted(cores, key=len, reverse=True):
                alt = re.escape(c)
                if " " not in c and re.search(r"[bcdfghjklłmnprstwzBCDFGHJKLŁMNPRSTWZ]$", c):
                    alt += r"(?:u|owi|em|ie|a|y)?"  # Orlen → Orlenu, Orlenem; InPost → InPostu
                alts.append(alt)
            rx = re.compile(r"(?<![\w„“\"])(?:" + "|".join(alts) + r")(?![\w])")
            for doc_id, u in self._all_units():
                for m in rx.finditer(u.text):
                    self._add_occurrence(doc_id, u.id, m.start(), m.end(), "FIRMA", e.key, m.group(), {"part": "short"})
        for e in [x for x in self.entities.values() if getattr(x, "manual", False) and x.category != "OSOBA"]:
            for s in list(e.surfaces):
                rx = re.compile(r"(?<![\w])" + re.escape(s) + r"(?![\w])", re.IGNORECASE)
                for doc_id, u in self._all_units():
                    for m in rx.finditer(u.text):
                        self._add_occurrence(doc_id, u.id, m.start(), m.end(), e.category, e.key, m.group())

    # ------------------------------------------------------------ operacje użytkownika

    def mark(self, doc_id: str, unit_id: str, start: int, end: int, category: str) -> None:
        if category not in CATEGORIES:
            raise EngineError("bad_category", category)
        u = self.docs[doc_id].unit(unit_id)
        # przytnij białe znaki
        while start < end and u.text[start].isspace():
            start += 1
        while end > start and u.text[end - 1].isspace():
            end -= 1
        if end <= start:
            return
        surface = u.text[start:end]
        meta = None
        key = f"{category}:{norm_key(surface)}"
        if category == "OSOBA":
            parts = surface.split()
            r = person_reading(parts[0], parts[1]) if len(parts) == 2 else None
            if r:
                first, last, gender, cases, order = r
                meta = {"first": first, "last": last, "gender": gender, "case": min(cases), "part": order}
                key = f"OSOBA:{norm_key(first + ' ' + last)}"
            else:
                meta = {"first": "", "last": surface, "gender": "m", "case": 0, "part": "last"}
                if len(parts) == 1:
                    gender = "f" if surface.endswith(("ska", "cka", "dzka")) else "m"
                    lemma = inflect.lemmatize_surname(surface, gender) or surface
                    meta.update(last=lemma, gender=gender)
                    key = f"OSOBA:{norm_key(lemma)}"
                else:
                    meta = None
        if category in NUMERIC:
            key = f"{category}:{digits_only(surface) or norm_key(surface)}"
        self.ignored_oids.discard(f"{doc_id}|{unit_id}|{start}")
        e = self._add_occurrence(doc_id, unit_id, start, end, category, key, surface, meta, force=True)
        if e is not None:
            e.manual = True  # type: ignore[attr-defined]
        self._propagate()

    def unmark(self, oid: str | None = None, eid: str | None = None) -> None:
        if eid and eid in self.entities:
            e = self.entities[eid]
            self.ignored_keys.add(e.key)
            for o in e.occurrences:
                self.ignored_oids.add(o.oid)
            self._drop_entity(e)
        if oid:
            for e in list(self.entities.values()):
                for o in list(e.occurrences):
                    if o.oid == oid:
                        e.occurrences.remove(o)
                        self.ignored_oids.add(oid)
                if not e.occurrences:
                    self.ignored_keys.add(e.key)
                    self._drop_entity(e)

    def set_mode(self, mode: str, eids: list[str] | None = None, category: str | None = None) -> None:
        if mode not in MODES:
            raise EngineError("bad_mode", mode)
        for e in self._select(eids, category):
            e.mode = mode
        if mode == "fake":
            self._ensure_fakes()

    def set_enabled(self, enabled: bool, eids: list[str] | None = None, category: str | None = None) -> None:
        for e in self._select(eids, category):
            e.enabled = enabled

    def _select(self, eids, category):
        if eids:
            return [self.entities[i] for i in eids if i in self.entities]
        if category:
            return [e for e in self.entities.values() if e.category == category]
        return []

    # ------------------------------------------------------------ fałszywki

    def source_text(self) -> str:
        return "\n".join(u.text for _, u in self._all_units())

    def _ensure_fakes(self) -> None:
        if self._factory is None:
            taken = self.vault.fingerprint_taken if self.vault is not None and self.vault.dek else None
            self._factory = FakeFactory(self.source_text(), taken)
            for e in self.entities.values():  # zarezerwuj już wygenerowane
                if e.fake:
                    self._factory.used.add(norm_key(e.fake))
        for e in self.entities.values():
            if e.mode == "fake":
                e.ensure_fake(self._factory)

    # ------------------------------------------------------------ snapshot dla UI

    def snapshot(self, include_docs: bool = True) -> dict:
        ents = []
        for e in sorted(self.entities.values(), key=lambda x: (list(CATEGORIES).index(x.category) if x.category in CATEGORIES else 99, x.eid)):
            ents.append({
                "id": e.eid, "category": e.category, "label": e.label, "count": len(e.occurrences),
                "mode": e.mode, "enabled": e.enabled, "token": e.token, "preview": e.preview(),
                "manual": getattr(e, "manual", False),
            })
        out = {"entities": ents}
        if include_docs:
            docs = []
            for doc_id, d in self.docs.items():
                occ_by_unit: dict[str, list] = {}
                for e in self.entities.values():
                    for o in e.occurrences:
                        if o.doc_id == doc_id:
                            occ_by_unit.setdefault(o.unit_id, []).append(
                                {"oid": o.oid, "eid": e.eid, "start": o.start, "end": o.end})
                units = [{"id": u.id, "text": u.text, "loc": u.loc, "kind": u.kind, "preview": u.preview,
                          "occ": sorted(occ_by_unit.get(u.id, []), key=lambda x: x["start"])}
                         for u in d.units]
                layout = d.layout() if hasattr(d, "layout") else None
                docs.append({"id": doc_id, "name": d.name, "path": d.path, "format": d.format,
                             "units": units, "layout": layout})
            out["docs"] = docs
        return out

    # ------------------------------------------------------------ eksport

    def export(self, out_dir: str, visible_id: bool | None = None, suffix: str = "_anon", lang: str = "pl") -> dict:
        if not self.docs:
            raise EngineError("no_files", "Brak plików do eksportu")
        if self.vault is None or self.vault.dek is None:
            raise EngineError("vault_locked", "Odblokuj sejf przed eksportem")
        visible = self.settings.get("visible_id", True) if visible_id is None else visible_id
        self._ensure_fakes()
        sid = new_session_id()
        while self.vault.has_session(sid):
            sid = new_session_id()
        os.makedirs(out_dir, exist_ok=True)
        active = [e for e in self.entities.values() if e.enabled and e.occurrences]
        needles = build_needles(active)
        files, warnings = [], []
        for doc_id in list(self.docs):
            # każdy eksport startuje od świeżo wczytanego pliku (stan edytora zostaje nietknięty)
            fresh = open_document(self.docs[doc_id].path)
            edits: dict[str, list] = {}
            for e in active:
                for o in e.occurrences:
                    if o.doc_id == doc_id:
                        edits.setdefault(o.unit_id, []).append((o.start, o.end, e.replacement(o)))
            fresh.apply(edits)
            fresh.scrub_metadata()
            fresh.set_session_id(sid, visible)
            target = os.path.join(out_dir, output_name(fresh.path, suffix))
            fresh.save(target)
            leaks = leak_check(target, needles)
            if leaks:
                warnings.append({"file": target, "leaks": len(leaks), "parts": sorted({x["part"] for x in leaks})})
            files.append(target)

        entries = []
        token_map: dict[str, int] = {}
        fingerprints: list[str] = []
        for e in active:
            rec = e.vault_record()
            if rec is None:
                continue
            if rec.get("token"):
                token_map[rec["token"]] = len(entries)
            for fake_form, *_ in rec.get("pairs", []):
                fingerprints.append(norm_key(fake_form))
                if e.category in NUMERIC and digits_only(fake_form):
                    fingerprints.append("#d:" + digits_only(fake_form))
            entries.append(rec)
        counts = Counter(e.category for e in active)
        session = {
            "id": sid, "created": int(time.time()), "files": [os.path.basename(f) for f in files],
            "counts": dict(counts), "entries": entries, "token_map": token_map, "version": 1,
        }
        self.vault.save_session(session, fingerprints)
        tokens = [e.token for e in active if e.mode == "token"]
        return {
            "session_id": sid, "files": files, "warnings": warnings,
            "instruction": ai_instruction(sid, tokens, any(e.mode == "fake" for e in active),
                                          any(e.mode == "redact" for e in active), lang),
            "stats": {"entities": len(active), "occurrences": sum(len(e.occurrences) for e in active),
                      "redacted": sum(1 for e in active if e.mode == "redact")},
        }
