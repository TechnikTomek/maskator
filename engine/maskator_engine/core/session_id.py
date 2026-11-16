"""Identyfikatory sesji w formacie MSK-XXXX-XXXX (Crockford base32 + znak kontrolny).

Ostatni znak jest sumą kontrolną, dzięki czemu literówki wprowadzone przez AI
(np. zamiana O/0, I/1 albo przestawienie znaków) są wykrywane lub naprawiane.
"""

from __future__ import annotations

import re
import secrets

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_VAL = {ch: i for i, ch in enumerate(ALPHABET)}
_NORMALIZE = str.maketrans({"O": "0", "I": "1", "L": "1"})

SID_RE = re.compile(r"MSK[\s\-_–:]*([0-9A-Za-z]{4})[\s\-_–]*([0-9A-Za-z]{4})(?![0-9A-Za-z])", re.IGNORECASE)


def _check_char(body: str) -> str:
    total = sum((i + 1) * _VAL[ch] for i, ch in enumerate(body))
    return ALPHABET[total % 32]


def new_session_id() -> str:
    body = "".join(secrets.choice(ALPHABET) for _ in range(7))
    full = body + _check_char(body)
    return f"MSK-{full[:4]}-{full[4:]}"


def normalize(candidate: str) -> str | None:
    """Zwraca poprawny ID albo None, jeśli suma kontrolna się nie zgadza."""
    m = SID_RE.search(candidate)
    if not m:
        return None
    raw = (m.group(1) + m.group(2)).upper().translate(_NORMALIZE)
    if any(ch not in _VAL for ch in raw):
        return None
    if _check_char(raw[:7]) != raw[7]:
        return None
    return f"MSK-{raw[:4]}-{raw[4:]}"


def is_valid(sid: str) -> bool:
    return normalize(sid) == sid


def find_session_ids(text: str) -> list[str]:
    found: list[str] = []
    for m in SID_RE.finditer(text):
        sid = normalize(m.group(0))
        if sid and sid not in found:
            found.append(sid)
    return found
