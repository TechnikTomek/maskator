"""Pakuje silnik do samodzielnego katalogu (PyInstaller, tryb onedir) w engine/dist/maskator-engine/.

Tryb onedir zamiast onefile: szybszy start i znacznie rzadziej fałszywe alarmy Windows Defendera
(onefile rozpakowuje się przy każdym uruchomieniu do %TEMP%).

Uruchom z katalogu repozytorium:  python scripts/build_engine.py
"""

from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, "engine")


def main() -> None:
    entry = os.path.join(ENGINE, "maskator_entry.py")
    with open(entry, "w", encoding="utf-8") as fh:
        fh.write("from maskator_engine.__main__ import main\n\nif __name__ == '__main__':\n    main()\n")
    args = [
        sys.executable, "-m", "PyInstaller", entry,
        "--name", "maskator-engine",
        "--onedir", "--noconfirm", "--clean",
        "--console",  # stdin/stdout potrzebne do JSON-RPC; okno konsoli ukrywa Tauri (CREATE_NO_WINDOW)
        "--paths", ENGINE,
        "--collect-submodules", "faker.providers",
        "--collect-data", "faker",
        "--hidden-import", "_cffi_backend",
        # model języka polskiego dla OCR skanów (Tesseract wbudowany w PyMuPDF)
        "--add-data", os.pathsep.join([os.path.join(ENGINE, "maskator_engine", "tessdata"), "maskator_engine/tessdata"]),
        "--exclude-module", "tkinter",
        "--exclude-module", "unittest",
        "--exclude-module", "pytest",
        "--distpath", os.path.join(ENGINE, "dist"),
        "--workpath", os.path.join(ENGINE, "build"),
        "--specpath", os.path.join(ENGINE, "build"),
    ]
    icon = os.path.join(ROOT, "apps", "desktop", "src-tauri", "icons", "icon.ico")
    if sys.platform == "win32" and os.path.exists(icon):
        args += ["--icon", icon]
    print(" ".join(args))
    subprocess.check_call(args, cwd=ENGINE)
    os.remove(entry)
    print("Gotowe:", os.path.join(ENGINE, "dist", "maskator-engine"))


if __name__ == "__main__":
    main()
