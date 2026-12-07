"""Pliki .anonkey – przenośna, zaszyfrowana hasłem kopia map sesji (przywracanie na innym komputerze)."""

from __future__ import annotations

import json
import os

from . import crypto
from .crypto import WrongKey, b64d, b64e

FORMAT = "maskator.anonkey"
AAD = b"maskator.anonkey.v1"


def export_anonkey(sessions: list[dict], password: str) -> bytes:
    if len(password) < 8:
        raise ValueError("Hasło musi mieć co najmniej 8 znaków")
    salt = os.urandom(16)
    key = crypto.derive_key(password, salt)
    blob = crypto.seal_json(key, {"sessions": sessions}, AAD)
    doc = {
        "format": FORMAT,
        "version": 1,
        "kdf": {**crypto.KDF_DEFAULTS, "salt": b64e(salt)},
        "data": b64e(blob),
        # bez jawnej listy sesji – poza nagłówkiem cała zawartość jest zaszyfrowana
    }
    return json.dumps(doc, indent=1).encode("utf-8")


def import_anonkey(data: bytes, password: str) -> list[dict]:
    try:
        doc = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("To nie jest plik .anonkey") from exc
    if doc.get("format") != FORMAT:
        raise ValueError("To nie jest plik .anonkey")
    key = crypto.derive_key(password, b64d(doc["kdf"]["salt"]), doc["kdf"])
    try:
        return crypto.open_json(key, b64d(doc["data"]), AAD)["sessions"]
    except WrongKey as exc:
        raise WrongKey("Nieprawidłowe hasło do pliku .anonkey") from exc
