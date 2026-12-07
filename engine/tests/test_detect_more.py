"""Osoby przy tytułach i inicjałach, hasła/klucze, KRS, adresy z „al.”."""

import pytest

from maskator_engine.detect.detector import Detector


def cats(text):
    return [(h.category, h.text) for h in Detector().detect(text)]


@pytest.mark.parametrize("text,expected", [
    ("Szanowny Panie Kowalski, dziękuję.", [("OSOBA", "Kowalski")]),
    ("Spotkanie u pana Jerzego w środę.", [("OSOBA", "Jerzego")]),
    ("Pani Ania napisała SMS.", [("OSOBA", "Ania")]),
    ("Opinię wydał mec. Nowak.", [("OSOBA", "Nowak")]),
    ("Podpisano: J. Mazur", [("OSOBA", "Mazur")]),
    ("Raport: W.Kowalczyk", [("OSOBA", "Kowalczyk")]),
    ("Pani Dyrektor zatwierdziła.", []),
    ("Hasło: Lato2024!  Login: anowak88", [("SEKRET", "Lato2024!"), ("SEKRET", "anowak88")]),
    ("password=s3cr3t_Value;", [("SEKRET", "s3cr3t_Value")]),
    ("klucz sk-ant-api03-AbCdEfGhIjKlMnOpQrStUvWx w kodzie", [("SEKRET", "sk-ant-api03-AbCdEfGhIjKlMnOpQrStUvWx")]),
    ("AWS: AKIAIOSFODNN7EXAMPLE", [("SEKRET", "AKIAIOSFODNN7EXAMPLE")]),
    ("DATABASE_URL=postgres://app:Tajne123@db.local/prod", [("SEKRET", "Tajne123")]),
    ("KRS 0000123456", [("KRS", "0000123456")]),
    ("przy al. Grunwaldzkiej 82. KRS 0000123456", [("ADRES", "al. Grunwaldzkiej 82"), ("KRS", "0000123456")]),
    ("ul. 3 Maja 5/2", [("ADRES", "ul. 3 Maja 5/2")]),
])
def test_detects(text, expected):
    assert cats(text) == expected


def test_private_key_block():
    key = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA7\nabc==\n-----END RSA PRIVATE KEY-----"
    assert cats("klucz:\n" + key) == [("SEKRET", key)]


def test_titled_surname_joins_full_person_and_roundtrips(engine, tmp_path):
    src = tmp_path / "list.txt"
    src.write_text("Szanowny Panie Kowalski,\nprzesyłam umowę dla Jana Kowalskiego. Kowalski podpisze ją jutro.\n"
                   "Hasło do portalu: Zima2025#", encoding="utf-8")
    snap = engine.job_create([str(src)])
    people = [e for e in snap["entities"] if e["category"] == "OSOBA"]
    assert len(people) == 1 and people[0]["count"] == 3
    assert any(e["category"] == "SEKRET" for e in snap["entities"])
    res = engine.job_export(snap["job_id"], str(tmp_path / "tok"))
    out = open(res["files"][0], encoding="utf-8").read()
    assert "Kowalsk" not in out and "Zima2025#" not in out
    assert out.count("[OSOBA_1]") == 3
    for c in ("OSOBA", "SEKRET"):
        engine.job_set_mode(snap["job_id"], "fake", category=c)
    res = engine.job_export(snap["job_id"], str(tmp_path / "fake"))
    out = open(res["files"][0], encoding="utf-8").read()
    assert "Kowalsk" not in out and "Zima2025#" not in out
    rep = engine.restore_analyze(path=res["files"][0])
    back = open(engine.restore_commit(rep["job_id"])["file"], encoding="utf-8").read()
    assert "Panie Kowalski" in back and "Jana Kowalskiego" in back and "Zima2025#" in back
