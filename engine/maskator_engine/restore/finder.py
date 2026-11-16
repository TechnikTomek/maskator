"""Rozpoznawanie, z której sesji pochodzi plik/tekst odesłany przez AI.

Kolejność: (1) ID w metadanych, (2) ID w treści (z korektą literówek dzięki sumie kontrolnej),
(3) odciski fałszywek i tokeny obecne w treści, (4) lista ostatnich sesji do wyboru.
"""

from __future__ import annotations

import re

from ..core.session_id import find_session_ids
from ..core.textutil import digits_only, norm_key
from .matcher import TOKEN_RE


def _ngrams(text: str, max_n: int = 4) -> set[str]:
    words = re.findall(r"[\w@.\-+/:]+", text)
    out: set[str] = set()
    for n in range(1, max_n + 1):
        for i in range(len(words) - n + 1):
            out.add(norm_key(" ".join(words[i:i + n])).strip(".,;:"))
    for m in re.finditer(r"\d[\d  \-./]{4,}\d", text):
        d = digits_only(m.group())
        if len(d) >= 6:
            out.add("#d:" + d)
    return out


def find_candidates(vault, doc, recent_limit: int = 100) -> list[dict]:
    cands: dict[str, dict] = {}

    def add(sid: str, reason: str, score: float) -> None:
        if not vault.has_session(sid):
            return
        c = cands.setdefault(sid, {"id": sid, "reasons": [], "score": 0.0})
        if reason not in c["reasons"]:
            c["reasons"].append(reason)
        c["score"] += score

    for sid in doc.read_session_ids():
        add(sid, "metadata", 1000)
    full_text = "\n".join(u.text for u in doc.units)
    for sid in find_session_ids(full_text):
        add(sid, "content_id", 500)

    hits = vault.match_fingerprints(_ngrams(full_text))
    for sid, n in hits.items():
        add(sid, "fakes", 10 * n)

    tokens = set()
    for m in TOKEN_RE.finditer(full_text):
        if m.group(2).isupper() or (m.group(1) and m.group(5)):
            tokens.add(f"[{m.group(2).upper()}_{int(m.group(4))}]")
    summaries = vault.list_sessions(recent_limit)
    if tokens:
        for s in summaries:
            sess = vault.get_session(s["id"])
            if not sess:
                continue
            own = set(sess.get("token_map", {}))
            common = len(tokens & own)
            if common:
                # kara za tokeny nieznane tej sesji
                add(s["id"], "tokens", 5 * common - 2 * len(tokens - own))

    ranked = sorted(cands.values(), key=lambda c: -c["score"])
    by_id = {s["id"]: s for s in summaries}
    for c in ranked:
        c["summary"] = by_id.get(c["id"])
    return ranked
