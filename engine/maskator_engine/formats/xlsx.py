"""XLSX: komórki, współdzielone ciągi, formuły (tylko literały), nagłówki/stopki, nazwy arkuszy,
komentarze, wykresy, pola tekstowe, tabele i tabele przestawne, metadane.

Formuły nie są psute: zmieniamy wyłącznie literały tekstowe w cudzysłowach i odwołania do
przemianowanych arkuszy. Excel przelicza skoroszyt przy otwarciu (fullCalcOnLoad).
"""

from __future__ import annotations

import re

from lxml import etree

from ..core.textutil import Span
from .base import TextUnit
from .ooxml import NS, OoxmlDocument, Slot

S = NS["s"]
_LITERAL = re.compile(r'"(?:[^"]|"")*"')
_BAD_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_NUM = re.compile(r"^-?\d+(?:\.\d+)?(?:E[+-]?\d+)?$", re.IGNORECASE)


def _col_letter(ref: str) -> str:
    return re.sub(r"\d", "", ref)


def _literal_filter(formula: str):
    ranges = [(m.start() + 1, m.end() - 1) for m in _LITERAL.finditer(formula)]
    return lambda s, e: any(a <= s and e <= b for a, b in ranges)


def _quote_sheet(name: str) -> str:
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", name) and not re.fullmatch(r"[A-Za-z]{1,3}\d+", name):
        return name
    return "'" + name.replace("'", "''") + "'"


def rename_sheet_refs(formula: str, old: str, new: str) -> str:
    q_old = "'" + old.replace("'", "''") + "'!"
    out = formula.replace(q_old, _quote_sheet(new) + "!")
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", old):
        out = re.sub(r"(?<![\w'.])" + re.escape(old) + r"!", lambda _m: _quote_sheet(new) + "!", out)
    return out


class XlsxDocument(OoxmlDocument):
    format = "xlsx"
    PREVIEW_ROWS = 400
    PREVIEW_COLS = 40

    def __init__(self, path: str, data: bytes | None = None):
        super().__init__(path, data)
        pkg = self.pkg
        self.sheets: list[dict] = []  # {name, part, el}
        wb = pkg.xml("xl/workbook.xml")
        rels = pkg.rels("xl/workbook.xml")
        for sh in wb.iterfind("s:sheets/s:sheet", NS):
            rid = sh.get(f"{{{NS['r']}}}id")
            part = rels.get(rid, ("", ""))[1]
            self.sheets.append({"name": sh.get("name"), "part": part, "el": sh})
        self.sheet_units: dict[str, str] = {}

        # --- współdzielone ciągi
        self.shared: list[TextUnit | None] = []
        self.shared_text: list[str] = []
        if pkg.has("xl/sharedStrings.xml"):
            for i, si in enumerate(pkg.xml("xl/sharedStrings.xml").iterfind("s:si", NS)):
                slots = [Slot(t) for t in si.iterfind("s:t", NS)] + [Slot(t) for t in si.iterfind("s:r/s:t", NS)]
                u = self.add_unit(slots, f"tekst #{i + 1}", uid=f"SS{i}")
                self.shared.append(u)
                self.shared_text.append("".join(s.get() for s in slots))

        # --- nazwy arkuszy
        for i, sh in enumerate(self.sheets):
            u = self.add_unit([Slot(sh["el"], "name")], f"nazwa arkusza {i + 1}", "sheetname", uid=f"SN{i}")
            if u:
                self.sheet_units[u.id] = sh["name"]

        # --- arkusze
        self.grid: list[dict] = []
        for si_, sh in enumerate(self.sheets):
            if not sh["part"] or not pkg.has(sh["part"]):
                continue
            self._scan_sheet(si_, sh)

        # --- komentarze, wątki, wykresy, rysunki, tabele, przestawne
        for part in pkg.glob("xl/comments*.xml"):
            root = pkg.xml(part)
            for c in root.iterfind("s:commentList/s:comment", NS):
                slots = [Slot(t) for t in c.iterfind("s:text//s:t", NS)]
                self.add_unit(slots, f"komentarz {c.get('ref')}")
        for part in pkg.glob("xl/threadedComments/*.xml"):
            root = pkg.xml(part)
            for c in root.iterfind("tc:threadedComment", NS):
                t = c.find("tc:text", NS)
                if t is not None:
                    self.add_unit([Slot(t)], f"komentarz wątkowy {c.get('ref')}")
        for part in pkg.glob("xl/charts/chart*.xml"):
            self.add_paragraph_units(part, ".//a:p", ".//a:t", "wykres")
            root = pkg.xml(part)
            for v in root.iterfind(".//c:strCache/c:pt/c:v", NS):
                self.add_unit([Slot(v)], "wykres • etykieta")
        for part in pkg.glob("xl/drawings/drawing*.xml"):
            self.add_paragraph_units(part, ".//a:p", ".//a:t", "pole tekstowe")
            root = pkg.xml(part)
            for el in root.iterfind(".//xdr:cNvPr", NS):
                for attr in ("descr", "title"):
                    if el.get(attr):
                        self.add_unit([Slot(el, attr)], "tekst alternatywny", preview=False)
        for part in pkg.glob("xl/tables/table*.xml"):
            root = pkg.xml(part)
            for col in root.iterfind(".//s:tableColumn", NS):
                self.add_unit([Slot(col, "name")], "kolumna tabeli", preview=False)
        for part in pkg.glob("xl/pivotCache/pivotCache*.xml"):
            root = pkg.xml(part)
            for el in root.iter(f"{{{S}}}s"):
                if el.get("v"):
                    self.add_unit([Slot(el, "v")], "tabela przestawna • wartość", preview=False)
            for el in root.iter(f"{{{S}}}cacheField"):
                if el.get("name"):
                    self.add_unit([Slot(el, "name")], "tabela przestawna • pole", preview=False)
        self.collect_metadata_units()
        self.collect_external_links()
        self.collect_embedded()

    # ------------------------------------------------------------ arkusz

    def _scan_sheet(self, idx: int, sh: dict) -> None:
        root = self.pkg.xml(sh["part"])
        name = sh["name"]
        rows_preview: list[list[dict]] = []
        for row in root.iterfind("s:sheetData/s:row", NS):
            prow: list[dict] = []
            for c in row.iterfind("s:c", NS):
                ref = c.get("r", "")
                t = c.get("t", "n")
                cell = {"ref": ref, "unit": None, "value": ""}
                v = c.find("s:v", NS)
                f = c.find("s:f", NS)
                if f is not None and f.text and '"' in f.text:
                    self.add_unit([Slot(f)], f"{name}!{ref} (formuła)", "formula", _literal_filter(f.text), preview=False)
                if t == "s" and v is not None and v.text and v.text.isdigit():
                    i = int(v.text)
                    if i < len(self.shared):
                        u = self.shared[i]
                        cell["value"] = self.shared_text[i]
                        if u:
                            cell["unit"] = u.id
                            if u.loc.startswith("tekst #"):
                                u.loc = f"{name}!{ref}"
                elif t == "inlineStr":
                    is_ = c.find("s:is", NS)
                    if is_ is not None:
                        slots = [Slot(x) for x in is_.iterfind(".//s:t", NS)]
                        u = self.add_unit(slots, f"{name}!{ref}")
                        cell["value"] = "".join(s.get() for s in slots)
                        cell["unit"] = u.id if u else None
                elif t == "str" and v is not None and v.text:
                    u = self.add_unit([Slot(v)], f"{name}!{ref} (wynik formuły)")
                    cell["value"] = v.text
                    cell["unit"] = u.id if u else None
                elif t == "n" and v is not None and v.text:
                    cell["value"] = v.text
                    if f is None and re.fullmatch(r"\d{6,}", v.text):
                        u = self.add_unit([Slot(v)], f"{name}!{ref}", "number")
                        cell["unit"] = u.id if u else None
                        if u:
                            self._num_cells[u.id] = c
                elif v is not None and v.text:
                    cell["value"] = v.text
                prow.append(cell)
            if len(rows_preview) < self.PREVIEW_ROWS:
                rows_preview.append(prow[: self.PREVIEW_COLS])
        hf = root.find("s:headerFooter", NS)
        if hf is not None:
            for el in hf:
                if el.text:
                    self.add_unit([Slot(el)], f"{name} • {etree.QName(el).localname}")
        self.grid.append({"name": name, "rows": rows_preview})

    @property
    def _num_cells(self) -> dict:
        if not hasattr(self, "_numc"):
            self._numc = {}
        return self._numc

    def layout(self) -> dict:
        return {"type": "sheets", "sheets": self.grid}

    # ------------------------------------------------------------ zapis zmian

    def after_unit_edit(self, unit: TextUnit) -> None:
        if unit.kind == "number" and not _NUM.match(unit.text):
            c = self._num_cells.get(unit.id)
            if c is not None:
                v = c.find("s:v", NS)
                c.remove(v)
                c.set("t", "inlineStr")
                is_ = etree.SubElement(c, f"{{{S}}}is")
                t = etree.SubElement(is_, f"{{{S}}}t")
                t.text = unit.text

    def apply(self, edits: dict[str, list[Span]]) -> None:
        super().apply(edits)
        # nazwy arkuszy: dozwolone znaki, max 31, unikalne + aktualizacja odwołań w formułach
        renames: dict[str, str] = {}
        taken: set[str] = set()
        for i, sh in enumerate(self.sheets):
            uid = getattr(self, "id_prefix", "") + f"SN{i}"
            new = sh["el"].get("name")
            if uid in self.sheet_units and new != self.sheet_units[uid]:
                clean = _BAD_SHEET_CHARS.sub("", new).strip().strip("'")[:31] or f"Arkusz{i + 1}"
                base, n = clean, 2
                while clean.lower() in taken:
                    clean = f"{base[:28]} ({n})"
                    n += 1
                sh["el"].set("name", clean)
                renames[self.sheet_units[uid]] = clean
                sh["name"] = clean
            taken.add(sh["el"].get("name").lower())
        if renames:
            self._rename_refs(renames)
        wb = self.pkg.xml("xl/workbook.xml")
        calc = wb.find("s:calcPr", NS)
        if calc is None:
            calc = etree.SubElement(wb, f"{{{S}}}calcPr")
            # calcPr musi stać po definedNames/sheets – przesuwamy przed elementy końcowe
            for tag in ("oleSize", "customWorkbookViews", "pivotCaches", "smartTagPr", "smartTagTypes",
                        "webPublishing", "fileRecoveryPr", "webPublishObjects", "extLst"):
                el = wb.find(f"s:{tag}", NS)
                if el is not None:
                    el.addprevious(calc)
                    break
        calc.set("fullCalcOnLoad", "1")

    def _rename_refs(self, renames: dict[str, str]) -> None:
        def fix(text: str) -> str:
            for old, new in renames.items():
                text = rename_sheet_refs(text, old, new)
            return text

        pkg = self.pkg
        wb = pkg.xml("xl/workbook.xml")
        for dn in wb.iterfind("s:definedNames/s:definedName", NS):
            if dn.text:
                dn.text = fix(dn.text)
        for sh in self.sheets:
            if sh["part"] and pkg.has(sh["part"]):
                for f in pkg.xml(sh["part"]).iter(f"{{{S}}}f"):
                    if f.text:
                        f.text = fix(f.text)
                for tag in ("formula", "formula1", "formula2", "sqref"):
                    for el in pkg.xml(sh["part"]).iter(f"{{{S}}}{tag}"):
                        if el.text:
                            el.text = fix(el.text)
        for part in pkg.glob("xl/charts/chart*.xml"):
            for f in pkg.xml(part).iter(f"{{{NS['c']}}}f"):
                if f.text:
                    f.text = fix(f.text)
        for part in pkg.glob("xl/pivotCache/pivotCacheDefinition*.xml"):
            for ws in pkg.xml(part).iter(f"{{{S}}}worksheetSource"):
                if ws.get("sheet") in renames:
                    ws.set("sheet", renames[ws.get("sheet")])

    # ------------------------------------------------------------ metadane i ID

    def scrub_format_specific(self) -> None:
        pkg = self.pkg
        wb = pkg.xml("xl/workbook.xml")
        # ścieżka pliku na dysku autora (C:\Users\Jan...) – usuwamy
        for ac in list(wb.iterfind("mc:AlternateContent", NS)):
            if b"absPath" in etree.tostring(ac):
                wb.remove(ac)
        fs = wb.find("s:fileSharing", NS)
        if fs is not None and fs.get("userName"):
            fs.set("userName", "")
        for part in pkg.glob("xl/comments*.xml"):
            for a in pkg.xml(part).iterfind("s:authors/s:author", NS):
                a.text = "Autor"
        for part in pkg.glob("xl/persons/*.xml"):
            for p in pkg.xml(part).iter():
                if p.get("displayName") is not None:
                    p.set("displayName", "Autor")
                if p.get("userId") is not None:
                    p.set("userId", "autor")
                if p.get("providerId") is not None:
                    p.set("providerId", "None")

    def write_visible_id(self, sid: str) -> None:
        if not self.sheets or not self.pkg.has(self.sheets[0]["part"]):
            return
        root = self.pkg.xml(self.sheets[0]["part"])
        hf = root.find("s:headerFooter", NS)
        if hf is None:
            hf = etree.Element(f"{{{S}}}headerFooter")
            after = ("rowBreaks", "colBreaks", "customProperties", "cellWatches", "ignoredErrors", "smartTags",
                     "drawing", "legacyDrawing", "legacyDrawingHF", "drawingHF", "picture", "oleObjects",
                     "controls", "webPublishItems", "tableParts", "extLst")
            for tag in after:
                el = root.find(f"s:{tag}", NS)
                if el is not None:
                    el.addprevious(hf)
                    break
            else:
                root.append(hf)
        footer = hf.find("s:oddFooter", NS)
        if footer is None:
            footer = etree.SubElement(hf, f"{{{S}}}oddFooter")
            # kolejność: oddHeader, oddFooter, evenHeader...
            odd_header = hf.find("s:oddHeader", NS)
            if odd_header is not None:
                odd_header.addnext(footer)
            else:
                hf.insert(0, footer)
        text = footer.text or ""
        footer.text = re.sub(r"&R[^&]*$", "", text) + f"&RID: {sid}"


    def prefix_ids(self, prefix: str) -> None:
        super().prefix_ids(prefix)
        self.sheet_units = {prefix + k: v for k, v in self.sheet_units.items()}
        self._numc = {prefix + k: v for k, v in self._num_cells.items()}
