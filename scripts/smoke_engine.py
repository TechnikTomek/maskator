"""Test dymny SPAKOWANEGO silnika w warunkach jak w zainstalowanej aplikacji:
potoki stdin/stdout, stderr do pliku, brak okna konsoli, systemowa strona kodowa Windows.
Przechodzi pełny przepływ: meta → sejf → anonimizacja DOCX/PPTX/XLSX → eksport → przywrócenie.

Uruchom:  python scripts/smoke_engine.py engine/dist/maskator-engine/maskator-engine(.exe)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Engine:
    def __init__(self, exe: str, data_dir: str):
        self.log = open(os.path.join(data_dir, "engine.log"), "wb")
        flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW – jak w Tauri
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        self.p = subprocess.Popen([exe, "--data-dir", data_dir], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=self.log, creationflags=flags, env=env)
        self.n = 0
        ready = self._read()
        assert ready.get("event") == "ready", ready

    def _read(self) -> dict:
        line = self.p.stdout.readline()
        if not line:
            raise SystemExit(f"Silnik zakończył działanie (kod {self.p.poll()}). Log:\n" + open(self.log.name).read())
        return json.loads(line.decode("utf-8"))  # ścisłe UTF-8 – to był błąd na polskim Windowsie

    def call(self, method: str, **params):
        self.n += 1
        self.p.stdin.write((json.dumps({"id": self.n, "method": method, "params": params}, ensure_ascii=False) + "\n").encode("utf-8"))
        self.p.stdin.flush()
        msg = self._read()
        if "error" in msg:
            raise SystemExit(f"{method}: {msg['error']}")
        return msg["result"]


def main() -> None:
    exe = os.path.abspath(sys.argv[1])
    with tempfile.TemporaryDirectory() as tmp:
        data = os.path.join(tmp, "dane ąę")  # polskie znaki w ścieżce
        os.makedirs(data)
        eng = Engine(exe, data)
        meta = eng.call("meta")
        assert any(c["pl"] == "Miejscowość" for c in meta["categories"]), "brak polskich znaków w odpowiedzi"
        eng.call("vault.init", password="zażółć-gęślą-jaźń")
        files = [os.path.join(ROOT, "samples", n) for n in ("notatka.docx", "prezentacja.pptx", "lista_plac.xlsx", "umowa.txt", "umowa.pdf", "skan.pdf")]
        snap = eng.call("job.create", paths=files)
        assert not snap["errors"], snap["errors"]
        assert any(e["label"] == "Jan Kowalski" for e in snap["entities"])
        eng.call("job.set_mode", job_id=snap["job_id"], mode="fake", category="OSOBA")
        out_dir = os.path.join(tmp, "wynik")
        res = eng.call("job.export", job_id=snap["job_id"], out_dir=out_dir)
        assert not res["warnings"], res["warnings"]
        for f in res["files"]:
            rep = eng.call("restore.analyze", path=f)
            assert rep["session_id"] == res["session_id"], (f, rep["candidates"])
            eng.call("restore.commit", job_id=rep["job_id"])
        print(f"OK: {len(res['files'])} plików, sesja {res['session_id']}, {res['stats']}")
        eng.p.stdin.close()
        eng.p.wait(timeout=20)
        eng.log.close()


if __name__ == "__main__":
    main()
