"""Wybór adaptera formatu po rozszerzeniu pliku."""

from __future__ import annotations

import os

from .base import Document, EngineError

SUPPORTED = {
    ".txt": "txt", ".md": "txt", ".markdown": "txt", ".log": "txt",
    ".csv": "csv",
    ".xlsx": "xlsx", ".xlsm": "xlsx",
}
PLANNED = {".docx": "etap 2", ".pptx": "etap 2", ".pdf": "etap 3"}


def open_document(path: str) -> Document:
    ext = os.path.splitext(path)[1].lower()
    kind = SUPPORTED.get(ext)
    if not os.path.exists(path):
        raise EngineError("not_found", f"Nie znaleziono pliku: {path}")
    if kind == "txt":
        from .txt import TextDocument

        return TextDocument(path)
    if kind == "csv":
        from .csv_ import CsvDocument

        return CsvDocument(path)
    if kind == "xlsx":
        from .xlsx import XlsxDocument

        return XlsxDocument(path)
    if ext in PLANNED:
        raise EngineError("format_planned", f"Format {ext} będzie obsługiwany w kolejnym etapie ({PLANNED[ext]}).")
    raise EngineError("unsupported_format", f"Nieobsługiwany format pliku: {ext or '(brak rozszerzenia)'}")


def output_name(path: str, suffix: str) -> str:
    base, ext = os.path.splitext(os.path.basename(path))
    return f"{base}{suffix}{ext}"
