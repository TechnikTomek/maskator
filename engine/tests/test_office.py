"""DOCX i PPTX: zero wycieków (także śledzone zmiany, komentarze, hiperłącza, EXIF, osadzone arkusze wykresów),
poprawność plików po eksporcie i pełny cykl przywracania – również gdy AI rozbije token na kilka runów."""

import os
import re
import zipfile

import docx
import pptx
import pytest
from lxml import etree

from maskator_engine.formats.registry import open_document
from test_roundtrip import _assert_no_leaks

ORIGINALS = ["Jan Kowalski", "Janem Kowalskim", "Jana Kowalskiego", "Kowalski", "Anna Wiśniewska",
             "Anny Wiśniewskiej", "Marek Zając", "Markiem Zającem", "jan.kowalski@poczta-testowa.pl",
             "anna.wisniewska@bystrzak-consulting.pl", "601 234 567", "602-345-678", "Bystrzak Consulting"]


def _texts(path):
    d = open_document(path)
    return [u.text for u in d.units]


@pytest.mark.parametrize("name", ["notatka.docx", "prezentacja.pptx"])
def test_office_zero_leaks_and_valid_file(engine, work, samples, name):
    facts = samples["facts"]
    src = os.path.join(work, name)
    snap = engine.job_create([src])
    res = engine.job_export(snap["job_id"], os.path.join(work, "out"))
    out = res["files"][0]
    assert not res["warnings"], res["warnings"]
    _assert_no_leaks(out, ORIGINALS + [facts["PESEL_JAN"], facts["PESEL_ANNA"], facts["IBAN"], facts["DOWOD"]])
    # plik otwiera się w bibliotekach Office
    if name.endswith(".docx"):
        d = docx.Document(out)
        assert d.core_properties.author == "" and d.core_properties.last_modified_by == ""
        assert any(res["session_id"] in p.text for p in d.paragraphs)
    else:
        prs = pptx.Presentation(out)
        assert prs.core_properties.author == ""
        texts = [sh.text_frame.text for sh in prs.slides[0].shapes if sh.has_text_frame]
        assert any(res["session_id"] in t for t in texts)
    with zipfile.ZipFile(out) as z:
        assert res["session_id"] in z.read("docProps/custom.xml").decode()
        for n in z.namelist():
            if n.lower().endswith((".jpg", ".jpeg")):
                assert b"Exif" not in z.read(n)[:200], "EXIF nie został usunięty"


def test_docx_formatting_preserved(engine, work):
    src = os.path.join(work, "notatka.docx")
    snap = engine.job_create([src])
    out = engine.job_export(snap["job_id"], os.path.join(work, "out"))["files"][0]
    d = docx.Document(out)
    p = d.paragraphs[1]
    # „Janem ” (pogrubione) + „Kowal” (czerwone) → token w pierwszym runie, z jego formatowaniem
    assert p.runs[1].bold and p.runs[1].text.startswith("[OSOBA_")
    assert p.runs[2].text == ""
    assert d.tables[0].cell(1, 0).text.startswith("[OSOBA_")
    assert d.sections[0].header.paragraphs[0].text.startswith("[FIRMA_1]")


@pytest.mark.parametrize("name", ["notatka.docx", "prezentacja.pptx"])
def test_office_fake_roundtrip_identical(engine, work, name):
    src = os.path.join(work, name)
    before = _texts(src)
    snap = engine.job_create([src])
    jid = snap["job_id"]
    for cat in ("OSOBA", "PESEL", "EMAIL", "TELEFON", "IBAN", "FIRMA"):
        engine.job_set_mode(jid, "fake", category=cat)
    res = engine.job_export(jid, os.path.join(work, "out"), visible_id=False)
    rep = engine.restore_analyze(path=res["files"][0])
    assert rep["session_id"] == res["session_id"]
    assert rep["stats"]["uncertain"] == 0
    back = engine.restore_commit(rep["job_id"])["file"]
    after = _texts(back)
    # usunięty tekst i DOWÓD w trybie tokenu też wracają; metadane autora są celowo wyczyszczone
    assert after == before


def test_restore_token_split_across_runs(engine, work):
    """AI generuje nowy DOCX i rozbija [OSOBA_1] na runy „[OSO” + „BA_1]” – przywracanie i tak działa."""
    src = os.path.join(work, "notatka.docx")
    snap = engine.job_create([src])
    res = engine.job_export(snap["job_id"], os.path.join(work, "out"))
    out = res["files"][0]
    with zipfile.ZipFile(out) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    root = etree.fromstring(parts["word/document.xml"])
    t = next(t for t in root.iter(f"{{{W}}}t") if t.text and "[OSOBA_" in t.text)
    tok = re.search(r"\[OSOBA_\d+\]", t.text).group()
    pre, post = t.text.split(tok, 1)
    t.text = pre + tok[:4]
    r = t.getparent()
    r2 = etree.fromstring(etree.tostring(r))
    r2.find(f"{{{W}}}t").text = tok[4:] + post
    r.addnext(r2)
    parts["word/document.xml"] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    ai = os.path.join(work, "odpowiedz_ai.docx")
    with zipfile.ZipFile(ai, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in parts.items():
            z.writestr(n, data)
    rep = engine.restore_analyze(path=ai)
    back = engine.restore_commit(rep["job_id"])["file"]
    assert "Spotkanie z Panem Jan Kowalski odbyło" in docx.Document(back).paragraphs[1].text  # token = mianownik
