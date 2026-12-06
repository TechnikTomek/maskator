"""PDF: prawdziwa redakcja (tekst usunięty z treści strony), komentarze, pola formularzy, metadane,
dane złamane między wierszami i pełny cykl przywracania."""

import os

import pymupdf
import pytest

from maskator_engine.formats.base import EngineError
from maskator_engine.formats.registry import open_document
from test_roundtrip import _assert_no_leaks

ORIGINALS = ["Jan Kowalski", "Janem Kowalskim", "Kowalskiego", "Anna Wiśniewska", "Annę Wiśniewską",
             "Marek", "Zając", "jan.kowalski@poczta-testowa.pl", "601 234 567", "602-345-678",
             "Bystrzak Consulting"]


def test_pdf_units_and_layout(work):
    d = open_document(os.path.join(work, "umowa.pdf"))
    kinds = {u.loc.split(" • ")[-1].split()[0] for u in d.units}
    assert {"blok", "komentarz", "pole", "autor", "tytuł"} <= kinds
    # nazwisko złamane między wierszami jest w jednej jednostce
    assert any("jest Marek Zając" in u.text for u in d.units)
    lay = d.layout()
    assert lay["type"] == "sections" and lay["sections"][0]["title"] == "Strona 1"
    # tekst wyglądu pola formularza nie jest dublowany jako zwykły blok
    assert sum(u.text == "Jan Kowalski" for u in d.units) == 1


@pytest.mark.parametrize("mode", ["token", "fake", "redact"])
def test_pdf_zero_leaks(engine, work, samples, mode):
    facts = samples["facts"]
    snap = engine.job_create([os.path.join(work, "umowa.pdf")])
    for cat in {e["category"] for e in snap["entities"]}:
        engine.job_set_mode(snap["job_id"], mode, category=cat)
    res = engine.job_export(snap["job_id"], os.path.join(work, "out"))
    assert not res["warnings"], res["warnings"]
    out = res["files"][0]
    _assert_no_leaks(out, ORIGINALS + [facts["PESEL_JAN"], facts["PESEL_ANNA"], facts["IBAN"], facts["DOWOD"]])
    with pymupdf.open(out) as pdf:
        assert pdf.metadata["author"] == "" and pdf.metadata["creator"] == ""
        assert res["session_id"] in pdf.metadata["keywords"]
        text = pdf[0].get_text()
        assert "UMOWA ZLECENIA" in text and "Wynagrodzenie" in text  # reszta treści nietknięta
        if mode == "token":
            assert "[OSOBA_" in text and "[PESEL_" in text
        if mode == "redact":
            assert "[OSOBA_" not in text


def test_pdf_full_restore(engine, work):
    src = os.path.join(work, "umowa.pdf")
    snap = engine.job_create([src])
    res = engine.job_export(snap["job_id"], os.path.join(work, "out"))
    rep = engine.restore_analyze(path=res["files"][0])
    assert rep["session_id"] == res["session_id"]  # rozpoznana z metadanych PDF
    assert rep["stats"]["replacements"] > 10 and rep["stats"]["unknown"] == 0
    out = engine.restore_commit(rep["job_id"])["file"]
    with pymupdf.open(out) as pdf:
        text = pdf[0].get_text()
        assert "Jan Kowalski" in text and "jan.kowalski@poczta-testowa.pl" in text
        assert "[OSOBA_" not in text


def test_pdf_without_text_layer(tmp_path):
    p = tmp_path / "skan.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(50, 50, 200, 200), fill=(0.5, 0.5, 0.5))
    doc.save(str(p))
    with pytest.raises(EngineError) as exc:
        open_document(str(p))
    assert exc.value.code == "pdf_no_text"
