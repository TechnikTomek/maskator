"""Wykrywanie wielu firm i organizacji w jednym tekście oraz samodzielnych wzmianek o nich."""

import os

import pytest

from maskator_engine.detect.detector import Detector


def _firms(text):
    return [h.text for h in Detector().detect(text) if h.category == "FIRMA"]


@pytest.mark.parametrize("text, expected", [
    ("Umowa między Alfa sp. z o.o. a Beta S.A. oraz Gamma Sp. z o.o. sp.k.",
     ["Alfa sp. z o.o.", "Beta S.A.", "Gamma Sp. z o.o. sp.k."]),
    ("Dostawcy: Orlen SA, PKO Bank Polski S.A., Allegro.pl sp. z o.o. i mBank S.A.",
     ["Orlen SA", "PKO Bank Polski S.A.", "Allegro.pl sp. z o.o.", "mBank S.A."]),
    ("Usługi świadczy Microsoft Corporation, Google LLC, Siemens GmbH oraz Tesco Ltd.",
     ["Microsoft Corporation", "Google LLC", "Siemens GmbH", "Tesco Ltd."]),
    ("Fundacja Dobre Serce i Stowarzyszenie Przyjaciół Lasu złożyły wniosek.",
     ["Fundacja Dobre Serce", "Stowarzyszenie Przyjaciół Lasu"]),
    ("Spółka „Bystrzak Consulting” sp. z o.o. i firma \"Słoneczko\" s.c.",
     ["„Bystrzak Consulting” sp. z o.o.", "\"Słoneczko\" s.c."]),
    ("Faktury wystawiają P.H.U. MARPOL oraz F.H.U. Kowalski.", ["P.H.U. MARPOL", "F.H.U. Kowalski"]),
    ("ALFA SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ, BETA SPÓŁKA AKCYJNA",
     ["ALFA SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ", "BETA SPÓŁKA AKCYJNA"]),
    ("Dostawcą jest firma Comarch. Faktury przyjdą później.", ["Comarch"]),
    ("Zamawiający Alfa S.A. reprezentowany przez Prezesa Zarządu.", ["Alfa S.A."]),
    ("Tesco Ltd. i Alfa S.A.", ["Tesco Ltd.", "Alfa S.A."]),
])
def test_many_companies(text, expected):
    assert _firms(text) == expected


def test_trigger_word_does_not_swallow_people():
    hits = Detector().detect("Klient Jan Kowalski zamówił. Firma Anna Nowak też. Spółka zapłaci.")
    assert [(h.category, h.text) for h in hits] == [("OSOBA", "Jan Kowalski"), ("OSOBA", "Anna Nowak")]


def test_short_mentions_and_inflection_roundtrip(engine, tmp_path):
    src = tmp_path / "a.txt"
    src.write_text("Umowa z InPost sp. z o.o. (dalej: InPost). InPostu nie obciążają szkody. "
                   "Dostawcą jest firma XYZ Software, a XYZ Software wystawi fakturę.\n"
                   "Orlen SA zapłaci; Orlenowi przysługuje zwrot.", encoding="utf-8")
    snap = engine.job_create([str(src)])
    counts = {e["label"]: e["count"] for e in snap["entities"] if e["category"] == "FIRMA"}
    assert counts == {"InPost sp. z o.o.": 3, "XYZ Software": 2, "Orlen SA": 2}
    engine.job_set_mode(snap["job_id"], "fake", category="FIRMA")
    res = engine.job_export(snap["job_id"], str(tmp_path / "out"))
    out = open(res["files"][0], encoding="utf-8").read()
    for orig in ("InPost", "XYZ Software", "Orlen"):
        assert orig not in out
    assert "sp. z o.o. (dalej:" in out  # forma prawna zostaje tylko tam, gdzie była
    rep = engine.restore_analyze(path=res["files"][0])
    back = open(engine.restore_commit(rep["job_id"])["file"], encoding="utf-8").read()
    assert "Umowa z InPost sp. z o.o. (dalej: InPost)" in back
    assert "Orlenowi przysługuje" in back and "a XYZ Software wystawi" in back
