"""DOCX: akapity (także w tabelach i polach tekstowych), nagłówki/stopki, przypisy, komentarze,
śledzone zmiany (usunięty tekst też jest danymi!), kody pól, hiperłącza, zmienne dokumentu,
dane powiązanych kontrolek (customXml), osadzone arkusze wykresów, metadane.
"""

from __future__ import annotations

import posixpath

from lxml import etree

from .ooxml import NS, OoxmlDocument, Slot

W = NS["w"]
_P = f"{{{W}}}p"


def _own(p, tag: str):
    """Elementy <tag> należące do tego akapitu (bez akapitów zagnieżdżonych, np. w polach tekstowych)."""
    for el in p.iter(f"{{{W}}}{tag}"):
        anc = el.getparent()
        while anc is not None and anc.tag != _P:
            anc = anc.getparent()
        if anc is p:
            yield el


class DocxDocument(OoxmlDocument):
    format = "docx"

    def __init__(self, path: str, data: bytes | None = None):
        super().__init__(path, data)
        pkg = self.pkg
        rels = pkg.rels("word/document.xml")
        main = "word/document.xml"
        self.sections: list[dict] = []

        self._scan_part(main, "Treść", "treść")
        headers, footers = [], []
        for _, (rtype, target) in rels.items():
            if rtype.endswith("/header") and pkg.has(target):
                headers.append(target)
            elif rtype.endswith("/footer") and pkg.has(target):
                footers.append(target)
        for part in sorted(set(headers)):
            self._scan_part(part, f"Nagłówek ({posixpath.basename(part)})", "nagłówek")
        for part in sorted(set(footers)):
            self._scan_part(part, f"Stopka ({posixpath.basename(part)})", "stopka")
        for part, title in (("word/footnotes.xml", "Przypisy dolne"), ("word/endnotes.xml", "Przypisy końcowe"),
                            ("word/comments.xml", "Komentarze")):
            if pkg.has(part):
                self._scan_part(part, title, title.lower())
        if pkg.has("word/settings.xml"):
            for dv in pkg.xml("word/settings.xml").iter(f"{{{W}}}docVar"):
                if dv.get(f"{{{W}}}val"):
                    self.add_unit([Slot(dv, f"{{{W}}}val")], f"zmienna dokumentu {dv.get(f'{{{W}}}name')}", "meta", preview=False)
        for part in pkg.glob("customXml/item*.xml"):
            for el in pkg.xml(part).iter():
                if isinstance(el.tag, str) and el.text and el.text.strip() and len(el) == 0:
                    self.add_unit([Slot(el)], "dane powiązanych kontrolek", "meta", preview=False)
        for part in pkg.glob("word/charts/chart*.xml"):
            self.add_paragraph_units(part, ".//a:p", ".//a:t", "wykres")
            for v in pkg.xml(part).iterfind(".//c:strCache/c:pt/c:v", NS):
                self.add_unit([Slot(v)], "wykres • etykieta", preview=False)
        for part in pkg.glob("word/diagrams/*.xml"):
            self.add_paragraph_units(part, ".//a:p", ".//a:t", "SmartArt")
        self.collect_metadata_units()
        self.collect_external_links()
        self.collect_embedded()
        for u in self.units:
            if u.kind in ("meta", "link") or u.loc.startswith(("wykres", "SmartArt", "osadzony")):
                u.preview = False

    def _scan_part(self, part: str, title: str, loc: str) -> None:
        root = self.pkg.xml(part)
        ids: list[str] = []
        for i, p in enumerate(root.iter(_P)):
            u = self.add_unit([Slot(t) for t in _own(p, "t")], f"{loc} • akapit {i + 1}")
            if u:
                ids.append(u.id)
            # tekst usunięty w trybie śledzenia zmian – nadal jest w pliku!
            d = self.add_unit([Slot(t) for t in _own(p, "delText")], f"{loc} • usunięty tekst (śledzenie zmian)", "meta",
                              preview=False)
            if d:
                ids.append(d.id)
            f = self.add_unit([Slot(t) for t in _own(p, "instrText")], f"{loc} • kod pola", "meta", preview=False)
            if f:
                ids.append(f.id)
        for fs in root.iter(f"{{{W}}}fldSimple"):
            if fs.get(f"{{{W}}}instr"):
                self.add_unit([Slot(fs, f"{{{W}}}instr")], f"{loc} • kod pola", "meta", preview=False)
        if ids:
            self.sections.append({"title": title, "units": ids})

    def layout(self) -> dict:
        return {"type": "sections", "sections": self.sections}

    def scrub_format_specific(self) -> None:
        pkg = self.pkg
        author_attrs = (f"{{{W}}}author", f"{{{W}}}initials")
        for name in pkg.order:
            if not name.startswith("word/") or not name.endswith(".xml"):
                continue
            root = pkg.xml(name)
            for el in root.iter():
                for a in author_attrs:
                    if el.get(a) is not None:
                        el.set(a, "Autor" if a.endswith("author") else "A")
        if pkg.has("word/people.xml"):
            root = pkg.xml("word/people.xml")
            for el in root.iter():
                for k in list(el.attrib):
                    local = etree.QName(k).localname
                    if local == "author":
                        el.set(k, "Autor")
                    elif local in ("userId", "providerId"):
                        el.set(k, "")
        if pkg.has("word/settings.xml"):
            root = pkg.xml("word/settings.xml")
            for tag in ("attachedTemplate",):
                for el in root.iter(f"{{{W}}}{tag}"):
                    el.getparent().remove(el)

    def write_visible_id(self, sid: str) -> None:
        root = self.pkg.xml("word/document.xml")
        body = root.find("w:body", NS)
        if body is None:
            return
        p = etree.Element(_P)
        r = etree.SubElement(p, f"{{{W}}}r")
        rpr = etree.SubElement(r, f"{{{W}}}rPr")
        etree.SubElement(rpr, f"{{{W}}}color").set(f"{{{W}}}val", "808080")
        etree.SubElement(rpr, f"{{{W}}}sz").set(f"{{{W}}}val", "16")
        t = etree.SubElement(r, f"{{{W}}}t")
        t.text = f"ID: {sid}"
        sect = body.find("w:sectPr", NS)
        if sect is not None:
            sect.addprevious(p)
        else:
            body.append(p)
