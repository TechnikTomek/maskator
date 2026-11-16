"""Lokalny sejf sesji (SQLite) – wszystkie mapy zaszyfrowane AES-256-GCM.

Model kluczy:
* losowy klucz główny (DEK, 256 bit) szyfruje dane,
* DEK jest „owinięty” kluczem z hasła głównego (Argon2id),
* opcjonalnie aplikacja trzyma DEK w Menedżerze poświadczeń Windows (odblokowanie bez hasła).

W jawnej postaci w bazie są tylko: ID sesji, data utworzenia i odciski HMAC fałszywek
(do rozpoznawania sesji po treści odpowiedzi AI – bez ujawniania samych wartości).
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from collections import Counter

from . import crypto
from .crypto import WrongKey, b64d, b64e


class VaultLocked(Exception):
    pass


class Vault:
    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript(
            """
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions(
                id TEXT PRIMARY KEY, created INTEGER NOT NULL, summary BLOB NOT NULL, data BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS fingerprints(fp BLOB NOT NULL, session_id TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS fp_idx ON fingerprints(fp);
            CREATE INDEX IF NOT EXISTS fp_sess ON fingerprints(session_id);
            """
        )
        self.dek: bytes | None = None

    # ------------------------------------------------------------ meta

    def _meta(self, key: str) -> str | None:
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def _set_meta(self, key: str, value: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)", (key, value))

    @property
    def initialized(self) -> bool:
        return self._meta("wrapped_dek") is not None

    def status(self) -> dict:
        count = self.db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        return {"initialized": self.initialized, "unlocked": self.dek is not None, "sessions": count}

    # ------------------------------------------------------------ klucze

    def init(self, password: str) -> str:
        if self.initialized:
            raise ValueError("Sejf już istnieje")
        if len(password) < 8:
            raise ValueError("Hasło musi mieć co najmniej 8 znaków")
        dek = os.urandom(32)
        self._wrap(dek, password)
        self._set_meta("key_check", b64e(crypto.seal(dek, b"ok", b"maskator:check")))
        self.db.commit()
        self.dek = dek
        return b64e(dek)

    def _wrap(self, dek: bytes, password: str) -> None:
        salt = os.urandom(16)
        kek = crypto.derive_key(password, salt)
        self._set_meta("kdf", json.dumps({**crypto.KDF_DEFAULTS, "salt": b64e(salt)}))
        self._set_meta("wrapped_dek", b64e(crypto.seal(kek, dek, b"maskator:dek")))

    def unlock(self, password: str) -> str:
        kdf = json.loads(self._meta("kdf") or "{}")
        kek = crypto.derive_key(password, b64d(kdf["salt"]), kdf)
        try:
            self.dek = crypto.open_sealed(kek, b64d(self._meta("wrapped_dek")), b"maskator:dek")
        except WrongKey as exc:
            raise WrongKey("Nieprawidłowe hasło") from exc
        return b64e(self.dek)

    def unlock_with_key(self, dek_b64: str) -> None:
        dek = b64d(dek_b64)
        # weryfikacja: rozszyfrowanie dowolnej sesji albo kontrolnego znacznika
        check = self._meta("key_check")
        if check:
            crypto.open_sealed(dek, b64d(check), b"maskator:check")
        self.dek = dek

    def change_password(self, old: str, new: str) -> None:
        self.unlock(old)
        if len(new) < 8:
            raise ValueError("Hasło musi mieć co najmniej 8 znaków")
        self._wrap(self.dek, new)
        self.db.commit()

    def lock(self) -> None:
        self.dek = None

    def _key(self) -> bytes:
        if self.dek is None:
            raise VaultLocked("Sejf jest zablokowany")
        if not self._meta("key_check"):
            self._set_meta("key_check", b64e(crypto.seal(self.dek, b"ok", b"maskator:check")))
            self.db.commit()
        return self.dek

    @property
    def fp_key(self) -> bytes:
        return crypto.subkey(self._key(), "fingerprint")

    # ------------------------------------------------------------ sesje

    def save_session(self, session: dict, fingerprints: list[str]) -> None:
        key = self._key()
        sid = session["id"]
        summary = {
            "id": sid, "created": session["created"], "files": session.get("files", []),
            "counts": session.get("counts", {}), "label": session.get("label", ""),
        }
        aad = sid.encode()
        self.db.execute(
            "INSERT OR REPLACE INTO sessions(id, created, summary, data) VALUES(?,?,?,?)",
            (sid, int(session["created"]), crypto.seal_json(key, summary, b"summary:" + aad),
             crypto.seal_json(key, session, b"session:" + aad)),
        )
        self.db.execute("DELETE FROM fingerprints WHERE session_id=?", (sid,))
        fk = self.fp_key
        self.db.executemany(
            "INSERT INTO fingerprints(fp, session_id) VALUES(?, ?)",
            [(crypto.fingerprint(fk, f), sid) for f in set(fingerprints)],
        )
        self.db.commit()

    def get_session(self, sid: str) -> dict | None:
        row = self.db.execute("SELECT data FROM sessions WHERE id=?", (sid,)).fetchone()
        if not row:
            return None
        return crypto.open_json(self._key(), row[0], b"session:" + sid.encode())

    def has_session(self, sid: str) -> bool:
        return self.db.execute("SELECT 1 FROM sessions WHERE id=?", (sid,)).fetchone() is not None

    def list_sessions(self, limit: int = 500) -> list[dict]:
        key = self._key()
        out = []
        for sid, blob in self.db.execute("SELECT id, summary FROM sessions ORDER BY created DESC LIMIT ?", (limit,)):
            try:
                out.append(crypto.open_json(key, blob, b"summary:" + sid.encode()))
            except WrongKey:
                out.append({"id": sid, "error": "corrupted"})
        return out

    def delete_session(self, sid: str) -> None:
        self.db.execute("DELETE FROM sessions WHERE id=?", (sid,))
        self.db.execute("DELETE FROM fingerprints WHERE session_id=?", (sid,))
        self.db.commit()

    def purge_older_than(self, days: int) -> int:
        if days <= 0:
            return 0
        limit = int(time.time()) - days * 86400
        ids = [r[0] for r in self.db.execute("SELECT id FROM sessions WHERE created < ?", (limit,))]
        for sid in ids:
            self.delete_session(sid)
        if ids:
            self.db.execute("VACUUM")
        return len(ids)

    def fingerprint_taken(self, normalized: str) -> bool:
        fp = crypto.fingerprint(self.fp_key, normalized)
        return self.db.execute("SELECT 1 FROM fingerprints WHERE fp=? LIMIT 1", (fp,)).fetchone() is not None

    def match_fingerprints(self, normalized_candidates: set[str]) -> Counter:
        fk = self.fp_key
        hits: Counter = Counter()
        fps = [crypto.fingerprint(fk, c) for c in normalized_candidates]
        for i in range(0, len(fps), 500):
            chunk = fps[i:i + 500]
            q = "SELECT session_id, COUNT(*) FROM fingerprints WHERE fp IN (%s) GROUP BY session_id" % ",".join("?" * len(chunk))
            for sid, n in self.db.execute(q, chunk):
                hits[sid] += n
        return hits

    def close(self) -> None:
        self.db.close()
