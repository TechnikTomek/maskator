"""Wspólna obsługa pakietów OOXML (XLSX/DOCX/PPTX): edycja XML bezpośrednio w ZIP.

Dzięki temu nie tracimy niczego, czego biblioteki wysokiego poziomu nie rozumieją
(wykresy, tabele przestawne, formatowanie warunkowe, makra itp.). Zmieniamy wyłącznie tekst.
"""

from __future__ import annotations

import fnmatch
import io
import posixpath
import zipfile

from lxml import etree

from ..core.session_id import find_session_ids
from ..core.textutil import Span, distribute
from .base import Document, EngineError, TextUnit, safe_write

NS = {
    "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
    "cp": "http://schemas.openxmlformats.org/package/2006/metadata/core-properties",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "ep": "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties",
    "cu": "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties",
    "vt": "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
    "s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "xdr": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
    "tc": "http://schemas.microsoft.com/office/spreadsheetml/2018/threadedcomments",
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
}
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
CUSTOM_FMTID = "{D5CDD505-2E9C-101B-9397-08002B2CF9AE}"
SID_PROP = "MaskatorSessionId"
REL_CUSTOM = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties"
CT_CUSTOM = "application/vnd.openxmlformats-officedocument.custom-properties+xml"

_PARSER = etree.XMLParser(remove_blank_text=False, resolve_entities=False, no_network=True, huge_tree=True)


class Slot:
    """Miejsce przechowujące fragment tekstu: tekst elementu albo wartość atrybutu."""

    __slots__ = ("el", "attr")

    def __init__(self, el, attr: str | None = None):
        self.el, self.attr = el, attr

    def get(self) -> str:
        if self.attr:
            return self.el.get(self.attr) or ""
        return self.el.text or ""

    def set(self, value: str) -> None:
        if self.attr:
            self.el.set(self.attr, value)
            return
        self.el.text = value
        tag = etree.QName(self.el).localname
        if tag in ("t", "delText", "instrText") and etree.QName(self.el).namespace in (NS["s"], NS["w"]):
            if value != value.strip():
                self.el.set(XML_SPACE, "preserve")


class OoxmlPackage:
    def __init__(self, path, data: bytes | None = None):
        try:
            with zipfile.ZipFile(io.BytesIO(data) if data is not None else path) as z:
                self.infos = z.infolist()
                self.parts: dict[str, bytes] = {i.filename: z.read(i.filename) for i in self.infos}
        except zipfile.BadZipFile as exc:
            raise EngineError("bad_file", "Plik jest uszkodzony albo nie jest dokumentem Office") from exc
        except PermissionError as exc:
            raise EngineError("file_locked", "Plik jest otwarty w innym programie") from exc
        self.order = [i.filename for i in self.infos]
        self._xml: dict[str, etree._Element] = {}

    # ------------------------------------------------------------ części

    def has(self, name: str) -> bool:
        return name in self.parts

    def glob(self, pattern: str) -> list[str]:
        return sorted((n for n in self.order if fnmatch.fnmatch(n, pattern)), key=_natural)

    def xml(self, name: str):
        if name not in self._xml:
            self._xml[name] = etree.fromstring(self.parts[name], _PARSER)
        return self._xml[name]

    def set_xml(self, name: str, root) -> None:
        self._xml[name] = root
        if name not in self.parts:
            self.parts[name] = b""
            self.order.append(name)

    def remove(self, name: str) -> None:
        self.parts.pop(name, None)
        self._xml.pop(name, None)
        if name in self.order:
            self.order.remove(name)

    def to_bytes(self) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for name in self.order:
                if name in self._xml:
                    data = etree.tostring(self._xml[name], xml_declaration=True, encoding="UTF-8", standalone=True)
                else:
                    data = self.parts[name]
                z.writestr(zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
        return buf.getvalue()

    # ------------------------------------------------------------ relacje i typy

    def rels_path(self, part: str) -> str:
        d, f = posixpath.split(part)
        return posixpath.join(d, "_rels", f + ".rels")

    def rels(self, part: str) -> dict[str, tuple[str, str]]:
        """rId -> (typ, ścieżka docelowa w pakiecie)"""
        rp = self.rels_path(part)
        if not self.has(rp):
            return {}
        base = posixpath.dirname(part)
        out = {}
        for rel in self.xml(rp).findall("pr:Relationship", NS):
            tgt = rel.get("Target", "")
            if rel.get("TargetMode") == "External":
                path = tgt
            elif tgt.startswith("/"):
                path = tgt[1:]
            else:
                path = posixpath.normpath(posixpath.join(base, tgt))
            out[rel.get("Id")] = (rel.get("Type", ""), path)
        return out

    def add_override(self, part: str, ctype: str) -> None:
        root = self.xml("[Content_Types].xml")
        pn = "/" + part
        for o in root.findall("ct:Override", NS):
            if o.get("PartName") == pn:
                return
        el = etree.SubElement(root, f"{{{NS['ct']}}}Override")
        el.set("PartName", pn)
        el.set("ContentType", ctype)

    def remove_override(self, part: str) -> None:
        root = self.xml("[Content_Types].xml")
        for o in root.findall("ct:Override", NS):
            if o.get("PartName") == "/" + part:
                root.remove(o)

    def add_package_rel(self, rtype: str, target: str) -> None:
        root = self.xml("_rels/.rels")
        ids = set()
        for rel in root.findall("pr:Relationship", NS):
            ids.add(rel.get("Id"))
            if rel.get("Type") == rtype:
                return
        n = 1
        while f"rId{n}" in ids or f"rIdMsk{n}" in ids:
            n += 1
        el = etree.SubElement(root, f"{{{NS['pr']}}}Relationship")
        el.set("Id", f"rIdMsk{n}")
        el.set("Type", rtype)
        el.set("Target", target)


def _natural(name: str):
    import re

    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", name)]


class OoxmlDocument(Document):
    """Baza dla XLSX/DOCX/PPTX: jednostki zbudowane ze slotów XML + metadane."""

    def __init__(self, path: str, data: bytes | None = None):
        super().__init__(path)
        self.pkg = OoxmlPackage(path, data)
        self.slots: dict[str, list[Slot]] = {}
        self._uid = 0
        self.children: list[tuple[str, "OoxmlDocument", str]] = []

    # ------------------------------------------------------------ osadzone dokumenty (np. arkusz z danymi wykresu)

    def collect_embedded(self) -> None:
        """Wykresy w DOCX/PPTX trzymają dane w osadzonym XLSX – to też trzeba zanonimizować."""
        from .registry import ooxml_class_for

        n = 0
        for name in list(self.pkg.order):
            if "/embeddings/" not in name:
                continue
            cls = ooxml_class_for(name)
            if cls is None:
                continue
            try:
                child = cls(name, data=self.pkg.parts[name])
            except Exception:  # noqa: BLE001 – uszkodzone osadzenie nie blokuje całego dokumentu
                continue
            n += 1
            prefix = f"X{n}."
            child.prefix_ids(prefix)
            for u in child.units:
                u.loc = f"osadzony plik {posixpath.basename(name)} • {u.loc}"
                u.preview = False
                self.units.append(u)
            self.children.append((name, child, prefix))

    def prefix_ids(self, prefix: str) -> None:
        mapping = {}
        for u in self.units:
            mapping[u.id] = prefix + u.id
            u.id = mapping[u.id]
        self.slots = {mapping.get(k, prefix + k): v for k, v in self.slots.items()}
        self.id_prefix = prefix

    def _uid_local(self, uid: str) -> str:
        p = getattr(self, "id_prefix", "")
        return uid[len(p):] if p and uid.startswith(p) else uid

    def _sync_children(self) -> None:
        for name, child, _ in self.children:
            self.pkg.parts[name] = child.pkg.to_bytes()

    # ------------------------------------------------------------ linki zewnętrzne (mailto:, http…) w relacjach

    def collect_external_links(self) -> None:
        for rp in self.pkg.glob("*.rels"):
            root = self.pkg.xml(rp)
            for rel in root.findall("pr:Relationship", NS):
                if rel.get("TargetMode") == "External" and rel.get("Target"):
                    self.add_unit([Slot(rel, "Target")], "hiperłącze", "link", preview=False)

    def add_unit(self, slots: list[Slot], loc: str, kind: str = "text", span_filter=None, preview: bool = True,
                 uid: str | None = None) -> TextUnit | None:
        text = "".join(s.get() for s in slots)
        if not text.strip():
            return None
        self._uid += 1
        uid = uid or f"U{self._uid}"
        self.slots[uid] = slots
        u = TextUnit(uid, text, loc, kind, span_filter, preview)
        self.units.append(u)
        return u

    def add_paragraph_units(self, part: str, para_xpath: str, text_xpath: str, loc: str) -> None:
        """Grupuje runy tekstu w akapity (a:p/a:t, w:p/w:t), żeby wykrywać tekst rozbity między runy."""
        root = self.pkg.xml(part)
        for i, p in enumerate(root.iterfind(para_xpath, NS)):
            slots = [Slot(t) for t in p.iterfind(text_xpath, NS)]
            if slots:
                self.add_unit(slots, f"{loc} • akapit {i + 1}")

    def apply(self, edits: dict[str, list[Span]]) -> None:
        for _, child, prefix in self.children:
            child.apply({k: v for k, v in edits.items() if k.startswith(prefix)})
        child_prefixes = tuple(p for _, _, p in self.children)
        for u in self.units:
            if child_prefixes and u.id.startswith(child_prefixes):
                continue
            spans = edits.get(u.id)
            if not spans:
                continue
            if u.span_filter:
                spans = [s for s in spans if u.span_filter(s[0], s[1])]
            slots = self.slots[u.id]
            new_runs = distribute([s.get() for s in slots], spans)
            for s, val in zip(slots, new_runs):
                s.set(val)
            u.text = "".join(new_runs)
            self.after_unit_edit(u)

    def after_unit_edit(self, unit: TextUnit) -> None:  # noqa: B027
        pass

    # ------------------------------------------------------------ metadane

    def collect_metadata_units(self) -> None:
        pkg = self.pkg
        if pkg.has("docProps/core.xml"):
            root = pkg.xml("docProps/core.xml")
            for tag, label in (("dc:title", "tytuł"), ("dc:subject", "temat"), ("dc:description", "opis"),
                               ("cp:keywords", "słowa kluczowe"), ("cp:category", "kategoria")):
                el = root.find(tag, NS)
                if el is not None and el.text:
                    self.add_unit([Slot(el)], f"Metadane: {label}", "meta", preview=False)
        if pkg.has("docProps/app.xml"):
            root = pkg.xml("docProps/app.xml")
            for el in root.iterfind(".//ep:TitlesOfParts//vt:lpstr", NS):
                self.add_unit([Slot(el)], "Metadane: części dokumentu", "meta", preview=False)
        if pkg.has("docProps/custom.xml"):
            root = pkg.xml("docProps/custom.xml")
            for prop in root.findall("cu:property", NS):
                if prop.get("name") == SID_PROP:
                    continue
                for val in prop:
                    if val.text and etree.QName(val).localname in ("lpwstr", "lpstr", "bstr"):
                        self.add_unit([Slot(val)], f"Metadane: {prop.get('name')}", "meta", preview=False)

    def scrub_metadata(self) -> None:
        pkg = self.pkg
        if pkg.has("docProps/core.xml"):
            root = pkg.xml("docProps/core.xml")
            for tag in ("dc:creator", "cp:lastModifiedBy"):
                el = root.find(tag, NS)
                if el is not None:
                    el.text = ""
            for tag in ("cp:lastPrinted", "cp:revision", "cp:identifier", "cp:contentStatus", "cp:version"):
                el = root.find(tag, NS)
                if el is not None:
                    root.remove(el)
        if pkg.has("docProps/app.xml"):
            root = pkg.xml("docProps/app.xml")
            for tag in ("ep:Company", "ep:Manager", "ep:HyperlinkBase", "ep:Template"):
                el = root.find(tag, NS)
                if el is not None:
                    el.text = ""
        # miniatura dokumentu pokazuje oryginalną treść – usuwamy
        for name in list(pkg.order):
            if name.startswith("docProps/thumbnail"):
                pkg.remove(name)
                pkg.remove_override(name)
        if pkg.has("_rels/.rels"):
            root = pkg.xml("_rels/.rels")
            for rel in root.findall("pr:Relationship", NS):
                if rel.get("Type", "").endswith("/thumbnail"):
                    root.remove(rel)
        # EXIF/XMP w obrazach (aparat, GPS, autor)
        from .imagemeta import strip_image_metadata

        for name in pkg.order:
            if "/media/" in name and name not in pkg._xml:
                pkg.parts[name] = strip_image_metadata(name, pkg.parts[name])
        for _, child, _ in self.children:
            child.scrub_metadata()
        self.scrub_format_specific()

    def scrub_format_specific(self) -> None:  # noqa: B027
        pass

    def read_session_ids(self) -> list[str]:
        pkg = self.pkg
        out: list[str] = []
        if pkg.has("docProps/custom.xml"):
            root = pkg.xml("docProps/custom.xml")
            for prop in root.findall("cu:property", NS):
                for val in prop:
                    for sid in find_session_ids(val.text or ""):
                        if sid not in out:
                            out.append(sid)
        if pkg.has("docProps/core.xml"):
            for el in pkg.xml("docProps/core.xml"):
                for sid in find_session_ids(el.text or ""):
                    if sid not in out:
                        out.append(sid)
        return out

    def write_session_property(self, sid: str) -> None:
        pkg = self.pkg
        name = "docProps/custom.xml"
        if pkg.has(name):
            root = pkg.xml(name)
        else:
            root = etree.Element(f"{{{NS['cu']}}}Properties", nsmap={None: NS["cu"], "vt": NS["vt"]})
            pkg.set_xml(name, root)
        pids = [int(p.get("pid", "1")) for p in root.findall("cu:property", NS)]
        for p in root.findall("cu:property", NS):
            if p.get("name") == SID_PROP:
                root.remove(p)
        prop = etree.SubElement(root, f"{{{NS['cu']}}}property")
        prop.set("fmtid", CUSTOM_FMTID)
        prop.set("pid", str(max(pids + [1]) + 1))
        prop.set("name", SID_PROP)
        val = etree.SubElement(prop, f"{{{NS['vt']}}}lpwstr")
        val.text = sid
        pkg.add_override(name, CT_CUSTOM)
        pkg.add_package_rel(REL_CUSTOM, "docProps/custom.xml")

    def set_session_id(self, sid: str, visible: bool) -> None:
        self.write_session_property(sid)
        if visible:
            self.write_visible_id(sid)

    def write_visible_id(self, sid: str) -> None:  # noqa: B027
        pass

    def save(self, path: str) -> None:
        self._sync_children()
        safe_write(path, self.pkg.to_bytes())
