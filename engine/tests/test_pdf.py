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


# ---------------------------------------------------------------- skany (OCR)

def _make_scan(src, dst, dpi=200):
    """„Skan”: strona PDF zamieniona na obraz bez warstwy tekstowej."""
    with pymupdf.open(src) as s:
        pix = s[0].get_pixmap(dpi=dpi)
        doc = pymupdf.open()
        page = doc.new_page(width=s[0].rect.width, height=s[0].rect.height)
        page.insert_image(page.rect, pixmap=pix)
        doc.save(dst)


def test_scan_is_recognized_with_ocr(work):
    scan = os.path.join(work, "skan.pdf")
    _make_scan(os.path.join(work, "umowa.pdf"), scan)
    d = open_document(scan)
    assert d.ocr_pages == {0}
    assert "OCR" in d.layout()["sections"][0]["title"]
    text = " ".join(u.text for u in d.units)
    assert "Jan Kowalski" in text and "Zając" in text and "Wiśniewsk" in text


@pytest.mark.parametrize("mode", ["token", "redact"])
def test_scan_zero_leaks_in_pixels(engine, work, samples, mode):
    facts = samples["facts"]
    scan = os.path.join(work, "skan.pdf")
    _make_scan(os.path.join(work, "umowa.pdf"), scan)
    snap = engine.job_create([scan])
    cats = {e["category"] for e in snap["entities"]}
    assert {"OSOBA", "PESEL", "EMAIL", "IBAN", "ADRES"} <= cats
    for cat in cats:
        engine.job_set_mode(snap["job_id"], mode, category=cat)
    res = engine.job_export(snap["job_id"], os.path.join(work, "out"))
    assert not res["warnings"], res["warnings"]  # kontrola wycieków czyta też obraz (OCR wyniku)
    _assert_no_leaks(res["files"][0], ["Jan Kowalski", "Kowalskim", "Anna Wiśniewska", "Zając",
                                       facts["PESEL_JAN"], facts["PESEL_ANNA"], facts["IBAN"], facts["DOWOD"]])
    with pymupdf.open(res["files"][0]) as pdf:
        assert pdf[0].get_images(), "strona ma zostać skanem (obrazem)"
    rep = engine.restore_analyze(path=res["files"][0])
    assert rep["session_id"] == res["session_id"]
