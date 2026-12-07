"""Serwer JSON-RPC na stdin/stdout. Silnik NIE otwiera żadnych gniazd sieciowych.

Każda linia wejścia: {"id": 1, "method": "job.create", "params": {...}}
Każda linia wyjścia: {"id": 1, "result": ...} albo {"id": 1, "error": {"code": "...", "message": "..."}}
"""

from __future__ import annotations

import io
import json
import os
import sys
import traceback

from . import __version__
from .core.categories import category_meta
from .formats.base import EngineError
from .formats.registry import SUPPORTED
from .job import AnonJob
from .restore.engine import RestoreJob
from .settings import Settings
from .vault.anonkey import export_anonkey, import_anonkey
from .vault.crypto import WrongKey
from .vault.store import Vault, VaultLocked


class Engine:
    def __init__(self, data_dir: str):
        os.makedirs(data_dir, exist_ok=True)
        self.data_dir = data_dir
        self.settings = Settings(data_dir)
        self.vault = Vault(os.path.join(data_dir, "vault.sqlite"))
        self.jobs: dict[str, AnonJob] = {}
        self.restores: dict[str, RestoreJob] = {}
        self._job_seq = 0

    # ------------------------------------------------------------ ogólne

    def ping(self):
        return {"version": __version__, "formats": sorted(SUPPORTED)}

    def meta(self):
        return {"version": __version__, "categories": category_meta(), "formats": sorted(SUPPORTED),
                "settings": self.settings.data, "vault": self.vault.status()}

    def settings_update(self, patch: dict):
        return self.settings.update(patch)

    # ------------------------------------------------------------ sejf

    def vault_status(self):
        return self.vault.status()

    def vault_init(self, password: str):
        return {"key": self.vault.init(password)}

    def vault_unlock(self, password: str):
        key = self.vault.unlock(password)
        self._auto_purge()
        return {"key": key}

    def vault_unlock_key(self, key: str):
        self.vault.unlock_with_key(key)
        self._auto_purge()
        return self.vault.status()

    def vault_lock(self):
        self.vault.lock()
        return self.vault.status()

    def vault_change_password(self, old: str, new: str):
        self.vault.change_password(old, new)
        return {"ok": True}

    def _auto_purge(self):
        days = int(self.settings.data.get("auto_delete_days") or 0)
        if days:
            self.vault.purge_older_than(days)

    # ------------------------------------------------------------ anonimizacja

    def job_create(self, paths: list[str] | None = None):
        self._job_seq += 1
        jid = f"J{self._job_seq}"
        job = AnonJob(self.settings.data, self.vault)
        self.jobs[jid] = job
        errors = job.add_files(paths or [])
        return {"job_id": jid, "errors": errors, **job.snapshot()}

    def _job(self, job_id: str) -> AnonJob:
        if job_id not in self.jobs:
            raise EngineError("no_job", "Zadanie nie istnieje")
        return self.jobs[job_id]

    def job_add_files(self, job_id: str, paths: list[str]):
        job = self._job(job_id)
        errors = job.add_files(paths)
        return {"errors": errors, **job.snapshot()}

    def job_remove_file(self, job_id: str, doc_id: str):
        job = self._job(job_id)
        job.remove_file(doc_id)
        return job.snapshot()

    def job_snapshot(self, job_id: str, include_docs: bool = True):
        return self._job(job_id).snapshot(include_docs)

    def job_mark(self, job_id: str, doc_id: str, unit_id: str, start: int, end: int, category: str):
        job = self._job(job_id)
        job.mark(doc_id, unit_id, start, end, category)
        return job.snapshot()

    def job_unmark(self, job_id: str, oid: str | None = None, eid: str | None = None):
        job = self._job(job_id)
        job.unmark(oid, eid)
        return job.snapshot()

    def job_set_mode(self, job_id: str, mode: str, eids: list[str] | None = None, category: str | None = None):
        job = self._job(job_id)
        job.set_mode(mode, eids, category)
        return job.snapshot(include_docs=False)

    def job_set_enabled(self, job_id: str, enabled: bool, eids: list[str] | None = None, category: str | None = None):
        job = self._job(job_id)
        job.set_enabled(enabled, eids, category)
        return job.snapshot(include_docs=False)

    def job_export(self, job_id: str, out_dir: str, visible_id: bool | None = None):
        job = self._job(job_id)
        return job.export(out_dir, visible_id, self.settings.data.get("output_suffix", "_anon"),
                          self.settings.data.get("language", "pl"))

    def job_close(self, job_id: str):
        self.jobs.pop(job_id, None)
        return {"ok": True}

    # ------------------------------------------------------------ przywracanie

    def restore_analyze(self, path: str | None = None, text: str | None = None, session_id: str | None = None):
        rj = RestoreJob(self.vault, path, text)
        self.restores[rj.id] = rj
        sid = session_id or (rj.candidates[0]["id"] if rj.candidates else None)
        if sid:
            return rj.choose(sid)
        report = rj.report()
        report["recent"] = self.vault.list_sessions(30)
        return report

    def restore_choose(self, job_id: str, session_id: str):
        return self._restore(job_id).choose(session_id)

    def restore_commit(self, job_id: str, overrides: dict | None = None, out_path: str | None = None):
        return self._restore(job_id).commit(overrides, out_path)

    def _restore(self, job_id: str) -> RestoreJob:
        if job_id not in self.restores:
            raise EngineError("no_job", "Zadanie przywracania nie istnieje")
        return self.restores[job_id]

    # ------------------------------------------------------------ historia sesji

    def sessions_list(self, limit: int = 500):
        return self.vault.list_sessions(limit)

    def sessions_get(self, session_id: str):
        s = self.vault.get_session(session_id)
        if s is None:
            raise EngineError("session_not_found", session_id)
        return s

    def sessions_delete(self, ids: list[str]):
        for sid in ids:
            self.vault.delete_session(sid)
        return {"ok": True}

    def sessions_purge(self, days: int):
        return {"deleted": self.vault.purge_older_than(days)}

    def sessions_export(self, ids: list[str], password: str, path: str):
        sessions = [s for s in (self.vault.get_session(i) for i in ids) if s]
        data = export_anonkey(sessions, password)
        with open(path, "wb") as fh:
            fh.write(data)
        return {"file": path, "count": len(sessions)}

    def sessions_export_all(self, password: str, path: str, password2: str | None = None):
        """Kopia całej historii sesji do jednego pliku .anonkey – z kontrolą siły hasła
        i weryfikacją (plik jest od razu odczytywany i odszyfrowywany ponownie)."""
        if password2 is not None and password != password2:
            raise EngineError("password_mismatch", "Hasła nie są takie same")
        if len(password) < 12 or not (any(c.isalpha() for c in password) and any(not c.isalpha() for c in password)):
            raise EngineError("weak_password", "Hasło musi mieć co najmniej 12 znaków, w tym litery i cyfry lub znaki")
        summaries = [s for s in self.vault.list_sessions(10**9) if not s.get("error")]
        sessions = [s for s in (self.vault.get_session(x["id"]) for x in summaries) if s]
        if not sessions:
            raise EngineError("no_sessions", "Historia jest pusta – nie ma czego eksportować")
        data = export_anonkey(sessions, password)
        from .formats.base import safe_write

        safe_write(path, data)
        with open(path, "rb") as fh:  # weryfikacja: zapisany plik da się odszyfrować i jest kompletny
            back = import_anonkey(fh.read(), password)
        verified = sorted(s["id"] for s in back) == sorted(s["id"] for s in sessions)
        if not verified:
            raise EngineError("export_verify", "Weryfikacja kopii nie powiodła się – plik jest niekompletny")
        doc = json.loads(data.decode("utf-8"))
        return {
            "file": path, "count": len(sessions), "verified": verified, "size": len(data),
            # tak wygląda plik w środku: jawny jest tylko nagłówek, reszta to szyfrogram (Base64)
            "preview": {"header": {"format": doc["format"], "version": doc["version"], "kdf": doc["kdf"]},
                        "data_sample": doc["data"][:360], "data_len": len(doc["data"])},
            # a to widzi właściciel hasła po odszyfrowaniu: historia sesji
            "history": [{"id": s["id"], "created": s.get("created"), "files": s.get("files", []),
                         "counts": s.get("counts", {})} for s in summaries],
        }

    def sessions_import(self, path: str, password: str):
        with open(path, "rb") as fh:
            sessions = import_anonkey(fh.read(), password)
        from .core.leakcheck import NUMERIC
        from .core.textutil import digits_only, norm_key

        for s in sessions:
            fps = []
            for e in s.get("entries", []):
                for fake, *_ in e.get("pairs", []):
                    fps.append(norm_key(fake))
                    if e["cat"] in NUMERIC and digits_only(fake):
                        fps.append("#d:" + digits_only(fake))
            self.vault.save_session(s, fps)
        return {"imported": [s["id"] for s in sessions]}


ERROR_MAP = {VaultLocked: "vault_locked", WrongKey: "wrong_password", ValueError: "invalid", KeyError: "not_found",
             FileNotFoundError: "not_found", PermissionError: "file_locked"}


def dispatch(engine: Engine, method: str, params: dict):
    name = method.replace(".", "_")
    fn = getattr(engine, name, None)
    if fn is None or name.startswith("_"):
        raise EngineError("no_method", f"Nieznana metoda: {method}")
    return fn(**(params or {}))


def serve(data_dir: str) -> None:
    # Zawsze UTF-8 na potokach – niezależnie od strony kodowej Windows (cp1250/cp1252) i od tego,
    # że spakowany PyInstallerem silnik ignoruje PYTHONIOENCODING/PYTHONUTF8.
    out = sys.stdout.buffer
    stdin = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8", errors="replace")
    if sys.stderr is None:  # proces bez konsoli – stderr może nie istnieć
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    # wszystko, co biblioteki wypiszą na stdout, trafi na stderr – stdout jest tylko dla RPC
    sys.stdout = sys.stderr

    def send(obj) -> None:
        out.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
        out.flush()

    try:
        engine = Engine(data_dir)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc(file=sys.stderr)
        send({"event": "fatal", "error": {"code": "engine_start", "message": str(e)}})
        raise
    send({"event": "ready", "version": __version__})
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        rid = None
        try:
            req = json.loads(line)
            rid = req.get("id")
            result = dispatch(engine, req["method"], req.get("params") or {})
            resp = {"id": rid, "result": result}
        except EngineError as e:
            resp = {"id": rid, "error": {"code": e.code, "message": str(e)}}
        except Exception as e:  # noqa: BLE001
            code = next((c for t, c in ERROR_MAP.items() if isinstance(e, t)), "internal")
            if code == "internal":
                traceback.print_exc(file=sys.stderr)
            resp = {"id": rid, "error": {"code": code, "message": str(e)}}
        send(resp)
