"""PPTX: pola tekstowe i tabele na slajdach, notatki prelegenta, komentarze (klasyczne i nowoczesne),
SmartArt, wykresy (z osadzonym arkuszem danych), układy/wzorce, tekst alternatywny, metadane.
"""

from __future__ import annotations

import posixpath

from lxml import etree

from .ooxml import NS, OoxmlDocument, Slot

P = NS["p"]
A = NS["a"]


class PptxDocument(OoxmlDocument):
    format = "pptx"

    def __init__(self, path: str, data: bytes | None = None):
        super().__init__(path, data)
        pkg = self.pkg
        self.sections: list[dict] = []
        self.slide_parts: list[str] = []
        pres = "ppt/presentation.xml"
        rels = pkg.rels(pres)
        if pkg.has(pres):
            for sid in pkg.xml(pres).iterfind("p:sldIdLst/p:sldId", NS):
                rid = sid.get(f"{{{NS['r']}}}id")
                target = rels.get(rid, ("", ""))[1]
                if pkg.has(target):
                    self.slide_parts.append(target)
        seen: set[str] = set()
        for n, slide in enumerate(self.slide_parts, 1):
            ids = self._scan(slide, f"slajd {n}")
            srels = pkg.rels(slide)
            for _, (rtype, target) in srels.items():
                if not pkg.has(target) or target in seen:
                    continue
                if rtype.endswith("/notesSlide"):
                    seen.add(target)
                    ids += self._scan(target, f"slajd {n} • notatki", notes=True)
                elif rtype.endswith("/comments"):
                    seen.add(target)
                    ids += self._scan_comments(target, f"slajd {n} • komentarz")
                elif rtype.endswith("/chart"):
                    seen.add(target)
                    ids += self._scan_chart(target, f"slajd {n} • wykres")
                elif "/diagram" in rtype and target.endswith(".xml"):
                    seen.add(target)
                    ids += self._scan(target, f"slajd {n} • SmartArt")
            self.sections.append({"title": f"Slajd {n}", "units": ids})
        # komentarze nowoczesne i pozostałe części, których nie podpięto do slajdów
        for part in pkg.glob("ppt/comments/*.xml"):
            if part not in seen:
                self._scan_comments(part, "komentarz")
        for part in pkg.glob("ppt/charts/chart*.xml"):
            if part not in seen:
                self._scan_chart(part, "wykres")
        for part in pkg.glob("ppt/diagrams/*.xml"):
            if part not in seen:
                self._scan(part, "SmartArt")
        for pattern, label in (("ppt/slideLayouts/*.xml", "układ slajdu"), ("ppt/slideMasters/*.xml", "wzorzec slajdów"),
                               ("ppt/notesMasters/*.xml", "wzorzec notatek"), ("ppt/handoutMasters/*.xml", "wzorzec materiałów")):
            for part in pkg.glob(pattern):
                if not part.endswith(".rels"):
                    for uid in self._scan(part, f"{label} {posixpath.basename(part)}"):
                        self.unit(uid).preview = False
        self.collect_metadata_units()
        self.collect_external_links()
        self.collect_embedded()

    # ------------------------------------------------------------ skanowanie

    def _scan(self, part: str, loc: str, notes: bool = False) -> list[str]:
        root = self.pkg.xml(part)
        ids = []
        for i, p in enumerate(root.iter(f"{{{A}}}p")):
            u = self.add_unit([Slot(t) for t in p.iter(f"{{{A}}}t")], f"{loc} • akapit {i + 1}")
            if u:
                ids.append(u.id)
        for el in root.iter(f"{{{P}}}cNvPr", f"{{{NS['xdr']}}}cNvPr"):
            for attr in ("descr", "title"):
                if el.get(attr):
                    u = self.add_unit([Slot(el, attr)], f"{loc} • tekst alternatywny", "meta", preview=False)
                    if u:
                        ids.append(u.id)
        return ids

    def _scan_comments(self, part: str, loc: str) -> list[str]:
        root = self.pkg.xml(part)
        ids = []
        for t in root.iter(f"{{{P}}}text"):  # komentarze klasyczne
            u = self.add_unit([Slot(t)], loc)
            if u:
                ids.append(u.id)
        for p in root.iter(f"{{{A}}}p"):  # komentarze nowoczesne (p188)
            u = self.add_unit([Slot(t) for t in p.iter(f"{{{A}}}t")], loc)
            if u:
                ids.append(u.id)
        return ids

    def _scan_chart(self, part: str, loc: str) -> list[str]:
        ids = self._scan(part, loc)
        for v in self.pkg.xml(part).iterfind(".//c:strCache/c:pt/c:v", NS):
            u = self.add_unit([Slot(v)], f"{loc} • etykieta")
            if u:
                ids.append(u.id)
        return ids

    def layout(self) -> dict:
        return {"type": "sections", "sections": self.sections}

    # ------------------------------------------------------------ metadane i ID

    def scrub_format_specific(self) -> None:
        pkg = self.pkg
        for part in ("ppt/commentAuthors.xml", "ppt/authors.xml"):
            if not pkg.has(part):
                continue
            for el in pkg.xml(part).iter():
                for k in list(el.attrib):
                    local = etree.QName(k).localname
                    if local == "name":
                        el.set(k, "Autor")
                    elif local == "initials":
                        el.set(k, "A")
                    elif local in ("userId", "providerId"):
                        el.set(k, "")

    def write_visible_id(self, sid: str) -> None:
        if not self.slide_parts:
            return
        pkg = self.pkg
        cx, cy = 9144000, 6858000
        if pkg.has("ppt/presentation.xml"):
            sz = pkg.xml("ppt/presentation.xml").find("p:sldSz", NS)
            if sz is not None:
                cx, cy = int(sz.get("cx", cx)), int(sz.get("cy", cy))
        root = pkg.xml(self.slide_parts[0])
        tree = root.find("p:cSld/p:spTree", NS)
        if tree is None:
            return
        ids = [int(e.get("id", "0")) for e in root.iter(f"{{{P}}}cNvPr") if (e.get("id") or "").isdigit()]
        new_id = max(ids + [1]) + 1
        w, h = 2400000, 260000
        xml = f"""<p:sp xmlns:p="{P}" xmlns:a="{A}">
  <p:nvSpPr><p:cNvPr id="{new_id}" name="Maskator ID"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>
  <p:spPr><a:xfrm><a:off x="{cx - w - 120000}" y="{cy - h - 60000}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>
    <a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>
  <p:txBody><a:bodyPr wrap="none" lIns="0" tIns="0" rIns="0" bIns="0"/><a:lstStyle/>
    <a:p><a:pPr algn="r"/><a:r><a:rPr lang="pl-PL" sz="800"><a:solidFill><a:srgbClr val="808080"/></a:solidFill></a:rPr>
    <a:t>ID: {sid}</a:t></a:r></a:p></p:txBody>
</p:sp>"""
        tree.append(etree.fromstring(xml))
