"""Wybór adaptera formatu po rozszerzeniu pliku."""

from __future__ import annotations

import os

from .base import Document, EngineError

SUPPORTED = {
    ".txt": "txt", ".md": "txt", ".markdown": "txt", ".log": "txt",
    ".csv": "csv",
    ".xlsx": "xlsx", ".xlsm": "xlsx",
    ".docx": "docx", ".docm": "docx",
    ".pptx": "pptx", ".pptm": "pptx",
    ".pdf": "pdf",
}
PLANNED: dict[str, str] = {}


def ooxml_class_for(name: str):
    ext = os.path.splitext(name)[1].lower()
    kind = SUPPORTED.get(ext)
    if kind == "xlsx":
        from .xlsx import XlsxDocument

        return XlsxDocument
    if kind == "docx":
        from .docx import DocxDocument

        return DocxDocument
    if kind == "pptx":
        from .pptx import PptxDocument

        return PptxDocument
    return None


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
    if kind == "pdf":
        from .pdf import PdfDocument

        return PdfDocument(path)
    if kind in ("xlsx", "docx", "pptx"):
        return ooxml_class_for(path)(path)
    if ext in PLANNED:
        raise EngineError("format_planned", f"Format {ext} będzie obsługiwany w kolejnym etapie ({PLANNED[ext]}).")
    raise EngineError("unsupported_format", f"Nieobsługiwany format pliku: {ext or '(brak rozszerzenia)'}")


def output_name(path: str, suffix: str) -> str:
    base, ext = os.path.splitext(os.path.basename(path))
    return f"{base}{suffix}{ext}"
