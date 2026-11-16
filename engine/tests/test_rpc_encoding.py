"""Regresja: na polskim Windowsie stdout ma stronę kodową cp1250 – odpowiedzi RPC muszą i tak być w UTF-8."""

import json
import os
import subprocess
import sys

ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_rpc_output_is_utf8_regardless_of_console_encoding(tmp_path):
    env = {**os.environ, "PYTHONIOENCODING": "cp1250", "PYTHONUTF8": "0"}
    reqs = "\n".join(json.dumps(r, ensure_ascii=False) for r in [
        {"id": 1, "method": "meta"},
        {"id": 2, "method": "vault.init", "params": {"password": "zażółć-gęślą-jaźń"}},
    ]) + "\n"
    proc = subprocess.run([sys.executable, "-m", "maskator_engine", "--data-dir", str(tmp_path)],
                          input=reqs.encode("utf-8"), capture_output=True, cwd=ENGINE_DIR, env=env, timeout=60)
    text = proc.stdout.decode("utf-8")  # rzuci wyjątek, jeśli to nie UTF-8
    lines = [json.loads(x) for x in text.splitlines()]
    assert lines[0]["event"] == "ready"
    assert "Miejscowość" in json.dumps(lines[1]["result"], ensure_ascii=False)
    assert "key" in lines[2]["result"]  # hasło z polskimi znakami dotarło poprawnie
