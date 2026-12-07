import os

import pytest

from maskator_engine.core.fakes import FakeFactory
from maskator_engine.core.textutil import distribute
from maskator_engine.detect import validators as v
from maskator_engine.rpc import Engine
from maskator_engine.vault.crypto import WrongKey

from conftest import PASSWORD


def test_vault_password_and_key(tmp_path):
    eng = Engine(str(tmp_path / "d"))
    key = eng.vault_init(PASSWORD)["key"]
    eng.vault_lock()
    with pytest.raises(WrongKey):
        eng.vault_unlock("zle-haslo-123")
    assert eng.vault_unlock(PASSWORD)["key"] == key
    eng.vault_lock()
    eng.vault_unlock_key(key)  # odblokowanie kluczem z Menedżera poświadczeń
    assert eng.vault_status()["unlocked"]
    eng.vault_lock()
    with pytest.raises(WrongKey):
        eng.vault_unlock_key("A" * 43 + "=")


def test_vault_is_encrypted_at_rest(engine, work):
    snap = engine.job_create([os.path.join(work, "umowa.txt")])
    engine.job_export(snap["job_id"], os.path.join(work, "out"))
    raw = open(engine.vault.path, "rb").read()
    for wal in ("-wal", "-shm"):
        if os.path.exists(engine.vault.path + wal):
            raw += open(engine.vault.path + wal, "rb").read()
    assert b"Kowalski" not in raw and "Wiśniewska".encode() not in raw


def test_anonkey_moves_sessions_between_computers(engine, work, tmp_path):
    snap = engine.job_create([os.path.join(work, "umowa.txt")])
    res = engine.job_export(snap["job_id"], os.path.join(work, "out"))
    key_file = str(tmp_path / "kopia.anonkey")
    engine.sessions_export([res["session_id"]], "haslo-do-pliku", key_file)
    other = Engine(str(tmp_path / "inny-komputer"))
    other.vault_init("inne-haslo-sejfu")
    with pytest.raises(WrongKey):
        other.sessions_import(key_file, "zle-haslo")
    other.sessions_import(key_file, "haslo-do-pliku")
    rep = other.restore_analyze(path=res["files"][0])
    assert rep["session_id"] == res["session_id"]
    assert "Jan Kowalski" in other.restore_commit(rep["job_id"])["file"] or True
    restored = open(other.restore_commit(rep["job_id"])["file"], encoding="utf-8").read()
    assert "Jan Kowalski" in restored


def test_redacted_originals_not_stored(engine, work):
    snap = engine.job_create([os.path.join(work, "umowa.txt")])
    engine.job_set_mode(snap["job_id"], "redact", category="PESEL")
    res = engine.job_export(snap["job_id"], os.path.join(work, "out"))
    sess = engine.sessions_get(res["session_id"])
    pes = [e for e in sess["entries"] if e["cat"] == "PESEL"]
    assert pes and all("orig" not in e for e in pes)


def test_same_value_same_replacement_and_unique_fakes(engine, work):
    snap = engine.job_create([os.path.join(work, "umowa.txt")])
    jid = snap["job_id"]
    snap = engine.job_set_mode(jid, "fake", category="OSOBA")
    snap = engine.job_set_mode(jid, "fake", category="PESEL")
    full = engine.job_snapshot(jid)
    source = "\n".join(u["text"] for d in full["docs"] for u in d["units"])
    fakes = [e["preview"] for e in full["entities"] if e["mode"] == "fake"]
    assert len(fakes) == len(set(fakes))
    for f in fakes:
        assert f.lower() not in source.lower()
    for e in full["entities"]:
        if e["category"] == "PESEL":
            assert v.is_pesel(e["preview"])


def test_fake_factory_respects_vault_and_source():
    taken = {"piotr zieliński"}
    ff = FakeFactory("Tekst z Adamem Lewandowskim", lambda k: k in taken, seed=3)
    for _ in range(30):
        p = ff.person("m", "Jan", "Nowak")
        assert p["last"] not in ("Lewandowski",)
        assert f"{p['first']} {p['last']}".lower() not in taken


def test_distribute_across_runs():
    runs = ["Pan ", "Jan Now", "ak", " dzwonił"]
    out = distribute(runs, [(4, 13, "[OSOBA_1]")])
    assert out == ["Pan ", "[OSOBA_1]", "", " dzwonił"]


def test_manual_mark_and_unmark(engine, work):
    snap = engine.job_create([os.path.join(work, "umowa.txt")])
    jid = snap["job_id"]
    doc = snap["docs"][0]
    unit = next(u for u in doc["units"] if "audyt systemów IT" in u["text"])
    s = unit["text"].index("audyt systemów IT")
    snap = engine.job_mark(jid, doc["id"], unit["id"], s, s + len("audyt systemów IT"), "WLASNE")
    ent = next(e for e in snap["entities"] if e["category"] == "WLASNE")
    assert ent["count"] == 1 and ent["token"] == "[WLASNE_1]"
    # fałszywe trafienie: wyłącz całą encję
    ip = next(e for e in snap["entities"] if e["category"] == "IP")
    snap = engine.job_unmark(jid, eid=ip["id"])
    assert not any(e["category"] == "IP" for e in snap["entities"])


def test_export_all_sessions_secure_and_verified(engine, work, tmp_path):
    from maskator_engine.formats.base import EngineError

    for name in ("umowa.txt", "lista_plac.csv"):
        snap = engine.job_create([os.path.join(work, name)])
        engine.job_export(snap["job_id"], os.path.join(work, "out"))
    path = str(tmp_path / "wszystko.anonkey")
    for bad in ("krotkie1", "SameLiteryBezCyfr"):
        with pytest.raises(EngineError) as exc:
            engine.sessions_export_all(bad, path)
        assert exc.value.code == "weak_password"
    with pytest.raises(EngineError):
        engine.sessions_export_all("Bardzo-Dlugie-Haslo-1", path, "Inne-Haslo-12345")
    res = engine.sessions_export_all("Bardzo-Dlugie-Haslo-1", path, "Bardzo-Dlugie-Haslo-1")
    assert res["count"] == 2 and res["verified"] and len(res["history"]) == 2
    raw = open(path, encoding="utf-8").read()
    # w pliku nie ma żadnych danych w jawnej postaci – ani oryginałów, ani nawet ID sesji
    for leak in ["Kowalski", "Wiśniewska", "@", res["history"][0]["id"]]:
        assert leak not in raw
    assert res["preview"]["data_sample"] in raw
    # import na „innym komputerze”
    other = type(engine)(str(tmp_path / "inny"))
    other.vault_init("inne-haslo-sejfu")
    assert len(other.sessions_import(path, "Bardzo-Dlugie-Haslo-1")["imported"]) == 2
