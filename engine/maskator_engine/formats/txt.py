"""TXT / MD oraz tekst wklejony z czatu."""

from __future__ import annotations

import codecs

from ..core.textutil import Span, apply_spans
from .base import Document, TextUnit, safe_write


def decode_bytes(data: bytes) -> tuple[str, str]:
    """Rozpoznaje kodowanie typowe dla plików z Windows: UTF-8 (z BOM), UTF-16, Windows-1250."""
    if data.startswith(codecs.BOM_UTF8):
        return data[3:].decode("utf-8"), "utf-8-sig"
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16"), "utf-16"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("cp1250", errors="replace"), "cp1250"


class TextDocument(Document):
    format = "txt"

    def __init__(self, path: str, text: str | None = None, encoding: str = "utf-8"):
        super().__init__(path)
        if text is None:
            with open(path, "rb") as fh:
                text, encoding = decode_bytes(fh.read())
        self.encoding = encoding
        self.newline = "\r\n" if "\r\n" in text else "\n"
        lines = text.replace("\r\n", "\n").split("\n")
        self.units = [TextUnit(f"L{i}", line, f"wiersz {i + 1}") for i, line in enumerate(lines)]
        self.trailer: str | None = None

    def apply(self, edits: dict[str, list[Span]]) -> None:
        for u in self.units:
            if u.id in edits:
                u.text = apply_spans(u.text, edits[u.id])

    def text(self) -> str:
        body = self.newline.join(u.text for u in self.units)
        if self.trailer:
            body = body.rstrip("\r\n") + self.newline * 2 + self.trailer + self.newline
        return body

    def set_session_id(self, sid: str, visible: bool) -> None:
        if visible:
            self.trailer = f"[Maskator ID: {sid}]"

    def save(self, path: str) -> None:
        enc = self.encoding
        data = self.text().encode("utf-8" if enc == "utf-8-sig" else enc, errors="replace")
        if enc == "utf-8-sig":
            data = codecs.BOM_UTF8 + data
        safe_write(path, data)
