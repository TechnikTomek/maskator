"""CSV – zachowuje separator (także „;” z polskiego Excela), kodowanie i styl cytowania."""

from __future__ import annotations

import codecs
import csv
import io

from ..core.textutil import Span, apply_spans
from .base import Document, TextUnit, safe_write
from .txt import decode_bytes


class CsvDocument(Document):
    format = "csv"

    def __init__(self, path: str):
        super().__init__(path)
        with open(path, "rb") as fh:
            text, self.encoding = decode_bytes(fh.read())
        self.newline = "\r\n" if "\r\n" in text else "\n"
        sample = text[:20000]
        try:
            self.delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            self.delimiter = ";" if sample.count(";") > sample.count(",") else ","
        first_line = sample.split("\n", 1)[0]
        cells = first_line.split(self.delimiter)
        self.quote_all = bool(cells) and all(c.strip().startswith('"') for c in cells if c.strip())
        self.rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=self.delimiter))
        self.trailing_newline = text.endswith(("\n", "\r"))
        for r, row in enumerate(self.rows):
            for c, val in enumerate(row):
                if val:
                    self.units.append(TextUnit(f"R{r}C{c}", val, f"wiersz {r + 1}, kolumna {c + 1}"))

    def apply(self, edits: dict[str, list[Span]]) -> None:
        for u in self.units:
            if u.id in edits:
                u.text = apply_spans(u.text, edits[u.id])
                r, c = u.id[1:].split("C")
                self.rows[int(r)][int(c)] = u.text

    def save(self, path: str) -> None:
        buf = io.StringIO(newline="")
        w = csv.writer(buf, delimiter=self.delimiter, lineterminator=self.newline,
                       quoting=csv.QUOTE_ALL if self.quote_all else csv.QUOTE_MINIMAL)
        w.writerows(self.rows)
        out = buf.getvalue()
        if not self.trailing_newline:
            out = out[: -len(self.newline)] if out.endswith(self.newline) else out
        enc = self.encoding
        data = out.encode("utf-8" if enc == "utf-8-sig" else enc, errors="replace")
        if enc == "utf-8-sig":
            data = codecs.BOM_UTF8 + data
        safe_write(path, data)
