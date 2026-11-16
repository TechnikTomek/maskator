"""TYLKO DO DEWELOPMENTU: most HTTP (127.0.0.1) do silnika, żeby oglądać UI w zwykłej przeglądarce
(`npm run dev` bez Tauri). Nie jest dołączany do aplikacji – wersja produkcyjna używa wyłącznie stdin/stdout.

Uruchom: engine/.venv/bin/python scripts/dev_bridge.py --data-dir /tmp/maskator-dev
"""

import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine"))

from maskator_engine.formats.base import EngineError  # noqa: E402
from maskator_engine.rpc import Engine, dispatch  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--port", type=int, default=1421)
    args = ap.parse_args()
    engine = Engine(args.data_dir)

    class H(BaseHTTPRequestHandler):
        def _cors(self):
            self.send_header("Access-Control-Allow-Origin", "http://127.0.0.1:1420")
            self.send_header("Access-Control-Allow-Headers", "content-type")

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors()
            self.end_headers()

        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["content-length"])))
            try:
                body = {"result": dispatch(engine, req["method"], req.get("params") or {})}
            except EngineError as e:
                body = {"error": {"code": e.code, "message": str(e)}}
            except Exception as e:  # noqa: BLE001
                body = {"error": {"code": "internal", "message": str(e)}}
            data = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(200)
            self._cors()
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    HTTPServer(("127.0.0.1", args.port), H).serve_forever()


if __name__ == "__main__":
    main()
