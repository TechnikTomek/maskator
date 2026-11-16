"""Przywracanie: analiza (podgląd + raport) i zatwierdzenie (zapis pliku / tekstu)."""

from __future__ import annotations

import os
import uuid

from ..formats.base import EngineError
from ..formats.registry import open_document, output_name
from ..formats.txt import TextDocument
from .finder import find_candidates
from .matcher import Matcher, match_to_dict


class RestoreJob:
    def __init__(self, vault, path: str | None = None, text: str | None = None):
        self.vault = vault
        self.id = uuid.uuid4().hex[:12]
        self.path = path
        if path:
            self.doc = open_document(path)
        elif text is not None:
            self.doc = TextDocument("odpowiedz.txt", text=text)
        else:
            raise EngineError("no_input", "Podaj plik albo tekst")
        self.candidates = find_candidates(vault, self.doc)
        self.session: dict | None = None
        self.matches = []
        self.unknown = []

    def choose(self, session_id: str) -> dict:
        sess = self.vault.get_session(session_id)
        if sess is None:
            raise EngineError("session_not_found", f"Nie ma sesji {session_id} w sejfie")
        self.session = sess
        matcher = Matcher(sess)
        self.matches, self.unknown = matcher.find(self.doc.units)
        self.missing = matcher.missing(self.matches)
        return self.report()

    def report(self) -> dict:
        ms = [match_to_dict(m) for m in self.matches]
        return {
            "job_id": self.id,
            "session_id": self.session["id"] if self.session else None,
            "candidates": [{"id": c["id"], "reasons": c["reasons"], "score": c["score"], "summary": c.get("summary")}
                           for c in self.candidates],
            "matches": ms,
            "unknown_tokens": self.unknown,
            "missing": getattr(self, "missing", []),
            "stats": {
                "replacements": len(ms),
                "uncertain": sum(1 for m in ms if not m["sure"]),
                "unknown": len(self.unknown),
                "missing": len(getattr(self, "missing", [])),
            },
            "is_text": self.path is None,
        }

    def commit(self, overrides: dict | None = None, out_path: str | None = None) -> dict:
        if self.session is None:
            raise EngineError("no_session", "Najpierw wybierz sesję")
        overrides = overrides or {}
        edits: dict[str, list] = {}
        done = 0
        for m in self.matches:
            o = overrides.get(m.id)
            if o is not None and o.get("skip"):
                continue
            repl = o.get("replacement", m.replacement) if o else m.replacement
            edits.setdefault(m.unit_id, []).append((m.start, m.end, repl))
            done += 1
        # świeża kopia – można zatwierdzać wielokrotnie z innymi poprawkami
        doc = open_document(self.path) if self.path else TextDocument("odpowiedz.txt", text=self.doc.text())
        doc.apply(edits)
        if self.path:
            target = out_path or os.path.join(os.path.dirname(self.path), output_name(self.path, "_przywrocony"))
            doc.save(target)
            return {"file": target, "replacements": done}
        return {"text": doc.text(), "replacements": done}
