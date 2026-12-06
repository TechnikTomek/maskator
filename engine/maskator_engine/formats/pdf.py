"""PDF: prawdziwa redakcja (PyMuPDF) – oryginalny tekst jest usuwany z treści strony,
a w jego miejscu pojawia się zamiennik (token / fałszywka) albo czarny prostokąt.

Jednostką tekstu jest blok (akapit) strony, więc dane złamane między wierszami („Jan
/ Kowalski”) też są wykrywane. Każdy znak jednostki pamięta swój prostokąt na stronie.
Obsługiwane są też metadane, komentarze (adnotacje) i wartości pól formularzy.
"""

from __future__ import annotations

import pymupdf

from ..core.mapping import REDACT_CHAR
from ..core.session_id import find_session_ids
from ..core.textutil import Span, apply_spans
from .base import Document, EngineError, TextUnit, safe_write

_META_KEYS = {"title": "tytuł", "author": "autor", "subject": "temat", "keywords": "słowa kluczowe",
              "creator": "program źródłowy", "producer": "producent"}
_FONT = "MaskatorSans"
_ID_PREFIX = "Maskator ID: "


class _Char:
    __slots__ = ("rect", "line", "size", "color", "origin")

    def __init__(self, rect, line, size, color, origin):
        self.rect, self.line, self.size, self.color, self.origin = rect, line, size, color, origin


_FONT_OBJ: list = []


def _font() -> pymupdf.Font:
    """Wbudowana czcionka bezszeryfowa z polskimi znakami (osadzana w pliku wynikowym)."""
    if not _FONT_OBJ:
        _FONT_OBJ.append(pymupdf.Font("helv"))
    return _FONT_OBJ[0]


def _rgb(color: int) -> tuple[float, float, float]:
    return ((color >> 16) & 255) / 255, ((color >> 8) & 255) / 255, (color & 255) / 255


class PdfDocument(Document):
    format = "pdf"

    def __init__(self, path: str):
        super().__init__(path)
        try:
            self.pdf = pymupdf.open(path)
        except Exception as exc:  # uszkodzony lub nie-PDF
            raise EngineError("bad_file", f"Nie udało się otworzyć PDF: {exc}") from exc
        if self.pdf.needs_pass:
            raise EngineError("pdf_encrypted", "PDF jest chroniony hasłem – zdejmij hasło i spróbuj ponownie")
        self._chars: dict[str, list[_Char | None]] = {}
        self._page_of: dict[str, int] = {}
        self._sections: list[dict] = []
        self._annot: dict[str, tuple[int, int]] = {}   # uid -> (strona, xref adnotacji)
        self._widget: dict[str, tuple[int, int]] = {}  # uid -> (strona, xref pola)
        self._meta: dict[str, str] = {}                # uid -> klucz metadanych
        self._visible_id: str | None = None

        text_chars = 0
        for pno, page in enumerate(self.pdf):
            ids: list[str] = []
            # tekst wyglądu pól formularza obsługujemy osobno (jako wartość pola)
            widget_rects = [pymupdf.Rect(w.rect) for w in page.widgets() or []]
            raw = page.get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_PRESERVE_LIGATURES)
            for bno, block in enumerate(raw.get("blocks", [])):
                if block.get("type") != 0:
                    continue
                bb = pymupdf.Rect(block["bbox"])
                if any(wr.contains(bb) or (wr & bb).get_area() > 0.5 * max(bb.get_area(), 1e-6) for wr in widget_rects):
                    continue
                text, chars = [], []
                for lno, line in enumerate(block.get("lines", [])):
                    if text and not text[-1].isspace():
                        text.append(" ")  # łamanie wiersza = spacja (bez prostokąta)
                        chars.append(None)
                    for span in line.get("spans", []):
                        for ch in span.get("chars", []):
                            text.append(ch["c"])
                            chars.append(_Char(pymupdf.Rect(ch["bbox"]), lno, span["size"], span["color"], ch["origin"]))
                s = "".join(text)
                if not s.strip():
                    continue
                uid = f"P{pno}B{bno}"
                self.units.append(TextUnit(uid, s, f"strona {pno + 1} • blok {bno + 1}"))
                self._chars[uid] = chars
                self._page_of[uid] = pno
                ids.append(uid)
                text_chars += len(s.strip())
            for annot in page.annots() or []:
                content = (annot.info or {}).get("content", "")
                if content.strip():
                    uid = f"P{pno}A{annot.xref}"
                    self.units.append(TextUnit(uid, content, f"strona {pno + 1} • komentarz", "meta", preview=False))
                    self._annot[uid] = (pno, annot.xref)
                    ids.append(uid)
            for w in page.widgets() or []:
                val = w.field_value
                if isinstance(val, str) and val.strip() and w.field_type in (
                        pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.PDF_WIDGET_TYPE_COMBOBOX):
                    uid = f"P{pno}W{w.xref}"
                    self.units.append(TextUnit(uid, val, f"strona {pno + 1} • pole formularza {w.field_name or ''}".rstrip(), "meta"))
                    self._widget[uid] = (pno, w.xref)
                    ids.append(uid)
            self._sections.append({"title": f"Strona {pno + 1}", "units": ids})
        for key, label in _META_KEYS.items():
            val = (self.pdf.metadata or {}).get(key) or ""
            if val.strip():
                uid = f"M{key}"
                self.units.append(TextUnit(uid, val, f"metadane • {label}", "meta", preview=False))
                self._meta[uid] = key
        if text_chars == 0 and len(self.pdf):
            raise EngineError("pdf_no_text", "Ten PDF nie zawiera warstwy tekstowej (to prawdopodobnie skan). "
                                             "Rozpoznawanie tekstu ze skanów pojawi się w kolejnej wersji.")

    def layout(self) -> dict:
        return {"type": "sections", "sections": self._sections}

    # ------------------------------------------------------------ zamiany

    def _rects(self, uid: str, start: int, end: int) -> list[tuple[pymupdf.Rect, _Char, float]]:
        """Prostokąty zakresu – osobno dla każdego wiersza – z pierwszym znakiem wiersza (styl, linia bazowa)
        i prawą granicą wolnego miejsca (do następnego widocznego znaku w tym wierszu)."""
        chars = self._chars[uid]
        out: dict[int, list] = {}
        for i in range(start, min(end, len(chars))):
            c = chars[i]
            if c is None:
                continue
            if c.line not in out:
                out[c.line] = [pymupdf.Rect(c.rect), c, i]
            else:
                out[c.line][0] |= c.rect
                out[c.line][2] = i
        res = []
        page_right = self.pdf[self._page_of[uid]].rect.x1 - 18
        for rect, first, last in out.values():
            limit = page_right
            text = self.unit(uid).text
            for j in range(last + 1, len(chars)):
                c = chars[j]
                if c is None or c.line != first.line:
                    break
                if not text[j].isspace() and c.rect.x0 >= rect.x1 - 0.5:
                    limit = c.rect.x0 - 2
                    break
            res.append((rect, first, max(limit, rect.x1)))
        return res

    def apply(self, edits: dict[str, list[Span]]) -> None:
        inserts: dict[int, list] = {}
        touched: set[int] = set()
        for uid, spans in edits.items():
            if uid in self._meta:
                u = self.unit(uid)
                u.text = apply_spans(u.text, spans)
                md = dict(self.pdf.metadata or {})
                md[self._meta[uid]] = u.text
                self.pdf.set_metadata(md)
                continue
            if uid in self._annot or uid in self._widget:
                u = self.unit(uid)
                u.text = apply_spans(u.text, spans)
                pno, xref = self._annot.get(uid) or self._widget[uid]
                page = self.pdf[pno]
                if uid in self._annot:
                    a = page.load_annot(xref)
                    a.set_info(content=u.text)
                    a.update()
                else:
                    for w in page.widgets():
                        if w.xref == xref:
                            w.field_value = u.text
                            w.update()
                continue
            if uid not in self._chars:
                continue
            page = self.pdf[self._page_of[uid]]
            for start, end, repl in spans:
                redact = bool(repl) and set(repl) == {REDACT_CHAR}
                for i, (rect, first, limit) in enumerate(self._rects(uid, start, end)):
                    h = rect.height
                    # pas środkowy – nie zahacza o sąsiednie wiersze; drobny margines w poziomie
                    r = pymupdf.Rect(rect.x0 + 0.4, rect.y0 + h * 0.2, rect.x1 - 0.4, rect.y1 - h * 0.2)
                    page.add_redact_annot(r, fill=(0, 0, 0) if redact else False)
                    touched.add(page.number)
                    if not redact and i == 0:
                        inserts.setdefault(page.number, []).append((rect, first, limit, repl))
        for page in self.pdf:
            if page.number not in touched:
                continue
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
            items = [x for x in inserts.get(page.number, []) if x[3]]
            if items:
                page.insert_font(fontname=_FONT, fontbuffer=_font().buffer)
            for rect, first, limit, text in items:
                self._put_text(page, rect, first, limit, text)

    def _put_text(self, page, rect, first: _Char, limit: float, text: str) -> None:
        """Zamiennik w miejscu oryginału; gdy jest dłuższy – zajmuje wolne miejsce obok,
        a dopiero potem jest zmniejszany (najwyżej do 70% wielkości)."""
        size = first.size or rect.height * 0.8
        width = _font().text_length(text, fontsize=size)
        room = max(limit - rect.x0, 1)
        if width > room:
            size = max(size * 0.7, size * room / width)
        page.insert_text(pymupdf.Point(rect.x0, first.origin[1]), text, fontname=_FONT, fontsize=size,
                         color=_rgb(first.color))

    # ------------------------------------------------------------ metadane i ID sesji

    def scrub_metadata(self) -> None:
        self.pdf.set_metadata({})
        try:
            self.pdf.del_xml_metadata()
        except Exception:  # pragma: no cover - starsze wersje
            pass
        for name in list(self.pdf.embfile_names()):
            self.pdf.embfile_del(name)  # załączniki mogą zawierać oryginały

    def set_session_id(self, sid: str, visible: bool) -> None:
        md = dict(self.pdf.metadata or {})
        md["keywords"] = _ID_PREFIX + sid
        md["subject"] = _ID_PREFIX + sid
        self.pdf.set_metadata(md)
        if visible and len(self.pdf):
            page = self.pdf[0]
            page.insert_font(fontname=_FONT, fontbuffer=_font().buffer)
            r = page.rect
            page.insert_text(pymupdf.Point(r.x0 + 18, r.y1 - 12), f"[{_ID_PREFIX}{sid}]",
                             fontname=_FONT, fontsize=7, color=(0.4, 0.4, 0.4))

    def read_session_ids(self) -> list[str]:
        out: list[str] = []
        md = self.pdf.metadata or {}
        for key in ("keywords", "subject", "title"):
            for sid in find_session_ids(md.get(key) or ""):
                if sid not in out:
                    out.append(sid)
        return out

    def save(self, path: str) -> None:
        # garbage=4 + clean: usunięte obiekty (w tym stary tekst) nie zostają w pliku
        data = self.pdf.tobytes(garbage=4, deflate=True, clean=True, no_new_id=False)
        safe_write(path, data)


def pdf_texts(path: str) -> list[tuple[str, str]]:
    """Tekst PDF do kontroli wycieków: strony, komentarze, pola, metadane i XMP."""
    out: list[tuple[str, str]] = []
    with pymupdf.open(path) as pdf:
        for page in pdf:
            out.append((f"strona {page.number + 1}", page.get_text()))
            for a in page.annots() or []:
                out.append((f"strona {page.number + 1} komentarz", (a.info or {}).get("content", "")))
            for w in page.widgets() or []:
                if isinstance(w.field_value, str):
                    out.append((f"strona {page.number + 1} pole", w.field_value))
        out.append(("metadane", " | ".join(str(v) for v in (pdf.metadata or {}).values() if v)))
        out.append(("XMP", pdf.get_xml_metadata() or ""))
        for name in pdf.embfile_names():
            out.append((f"załącznik {name}", pdf.embfile_get(name).decode("utf-8", "ignore")))
    return out
