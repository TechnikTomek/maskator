"""Pełny cykl: anonimizacja → symulowana odpowiedź AI → przywrócenie → porównanie z oryginałem.
Plus test zera wycieków: eksportowany plik (z XML i metadanymi) nie zawiera żadnego oryginału.
"""

import os
import re
import zipfile

import openpyxl

from maskator_engine.core import inflect
from maskator_engine.core.leakcheck import file_texts


def _entity(snap, label):
    for e in snap["entities"]:
        if e["label"] == label:
            return e
    raise AssertionError(f"brak encji {label}: {[e['label'] for e in snap['entities']]}")


def _session_entry(engine, sid, orig):
    for e in engine.sessions_get(sid)["entries"]:
        if e.get("orig") == orig:
            return e
    raise AssertionError(orig)


def _assert_no_leaks(path, originals):
    blob = "\n".join(t for _, t in file_texts(path))
    digits = re.sub(r"(?<=\d)[ \-.]+(?=\d)", "", blob)
    for o in originals:
        if re.fullmatch(r"[\d \-+PL]+", o):
            d = re.sub(r"\D", "", o)
            assert d not in digits, f"wyciek numeru {o} w {path}"
        else:
            assert re.search(r"(?<!\w)" + re.escape(o.casefold()) + r"(?!\w)", blob.casefold()) is None, \
                f"wyciek '{o}' w {path}"


# ---------------------------------------------------------------- TXT

def test_txt_full_cycle_with_ai_mangling(engine, work, samples):
    facts = samples["facts"]
    src = os.path.join(work, "umowa.txt")
    with open(src, encoding="utf-8") as fh:
        original_text = fh.read()
    snap = engine.job_create([src])
    jid = snap["job_id"]
    jan = _entity(snap, "Jan Kowalski")
    anna = _entity(snap, "Anna Wiśniewska")
    engine.job_set_mode(jid, "fake", category="OSOBA")
    engine.job_set_mode(jid, "fake", category="PESEL")
    engine.job_set_mode(jid, "fake", category="TELEFON")
    engine.job_set_mode(jid, "redact", category="DOWOD")
    engine.job_set_enabled(jid, True, category="KWOTA")
    engine.job_set_mode(jid, "fake", category="KWOTA")
    res = engine.job_export(jid, os.path.join(work, "out"))
    out = res["files"][0]
    sid = res["session_id"]
    assert not res["warnings"], res["warnings"]
    with open(out, encoding="utf-8") as fh:
        anon = fh.read()

    # --- zero wycieków
    _assert_no_leaks(out, ["Jan Kowalski", "Janem Kowalskim", "Kowalskiemu", "Anna Wiśniewska", "Annę Wiśniewską",
                           "jan.kowalski@poczta-testowa.pl", facts["PESEL_JAN"], facts["PESEL_ANNA"], facts["NIP"],
                           facts["IBAN"], facts["DOWOD"], "601 234 567", "Lipowej 14/3", "Bystrzak Consulting"])
    assert "█" in anon and sid in anon
    assert "\r\n" in open(out, "rb").read().decode("utf-8")  # zachowane końce linii Windows

    # --- symulowana odpowiedź AI
    e_jan = _session_entry(engine, sid, "Jan Kowalski")
    e_anna = _session_entry(engine, sid, "Anna Wiśniewska")
    e_pesel = _session_entry(engine, sid, facts["PESEL_JAN"])
    e_tel = _session_entry(engine, sid, "+48 601 234 567")
    fj = e_jan["fake"].split()
    fa = e_anna["fake"].split()
    fj_forms = inflect.person_forms(fj[0], fj[1], "m")
    fa_forms = inflect.person_forms(fa[0], fa[1], "f")
    email_tok = _entity(snap, "jan.kowalski@poczta-testowa.pl")["token"]
    iban_tok = _entity(snap, facts["IBAN"])["token"]
    firm_tok = _entity(snap, "Bystrzak Consulting sp. z o.o.")["token"]
    pesel_fake_spaced = " ".join([e_pesel["fake"][:6], e_pesel["fake"][6:]])
    tel_fake_digits = re.sub(r"\D", "", e_tel["fake"])[-9:]
    num = lambda t: re.search(r"_(\d+)\]", t).group(1)  # noqa: E731

    ai = (
        f"Podsumowanie umowy z {firm_tok.replace('[', '[ ').title()}:\n"
        f"1. Zlecenie otrzymał {fj_forms['full'][0].upper()} – umowę podpisano z {fj_forms['full'][4]}.\n"
        f"2. Dane kontaktowe {fj_forms['full'][1]}: Email_{num(email_tok)}, tel. {tel_fake_digits}.\n"
        f"3. Przelew na konto [IBAN {num(iban_tok)}], PESEL zleceniobiorcy: {pesel_fake_spaced}.\n"
        f"4. Zadania koordynuje {fa_forms['full'][0]}; raporty trafiają do {fa_forms['full'][1]}.\n"
        f"5. Pytania kierować do [Firmy_{num(firm_tok)}] lub {fa_forms['last'][2]}.\n"
    )
    rep = engine.restore_analyze(text=ai)
    assert rep["session_id"] == sid, rep["candidates"]  # rozpoznane po fałszywkach i tokenach, bez ID w treści
    restored = engine.restore_commit(rep["job_id"])["text"]
    expected = (
        "Podsumowanie umowy z Bystrzak Consulting sp. z o.o.:\n"
        "1. Zlecenie otrzymał JAN KOWALSKI – umowę podpisano z Janem Kowalskim.\n"
        "2. Dane kontaktowe Jana Kowalskiego: jan.kowalski@poczta-testowa.pl, tel. +48 601 234 567.\n"
        f"3. Przelew na konto {facts['IBAN']}, PESEL zleceniobiorcy: {facts['PESEL_JAN']}.\n"
        "4. Zadania koordynuje Anna Wiśniewska; raporty trafiają do Anny Wiśniewskiej.\n"
        "5. Pytania kierować do Bystrzak Consulting sp. z o.o. lub Wiśniewskiej.\n"
    )
    assert restored == expected
    assert rep["stats"]["uncertain"] == 0, [m for m in rep["matches"] if not m["sure"]]

    # --- przywrócenie całego pliku = oryginał (poza zaczernieniem i linią z ID)
    rep2 = engine.restore_analyze(path=out)
    assert rep2["session_id"] == sid
    restored_file = engine.restore_commit(rep2["job_id"])["file"]
    with open(restored_file, encoding="utf-8") as fh:
        back = fh.read()
    back = back.replace(f"\n\n[Maskator ID: {sid}]\n", "\n")
    assert back.replace(re.search(r"█+", back).group(), facts["DOWOD"]) == original_text


def test_unknown_and_fuzzy_reported(engine, work):
    src = os.path.join(work, "umowa.txt")
    snap = engine.job_create([src])
    jid = snap["job_id"]
    engine.job_set_mode(jid, "fake", category="OSOBA")
    res = engine.job_export(jid, os.path.join(work, "out"))
    e_jan = _session_entry(engine, res["session_id"], "Jan Kowalski")
    last = e_jan["fake"].split()[1]
    text = f"ID {res['session_id']}. Zdrobniale: {last[:-2]}uś. Nieznany znacznik [OSOBA_99]."
    rep = engine.restore_analyze(text=text)
    assert rep["session_id"] == res["session_id"]
    assert rep["stats"]["unknown"] == 1
    assert rep["stats"]["uncertain"] == 1
    fuzzy = [m for m in rep["matches"] if m["kind"] == "fuzzy"][0]
    # ręczna poprawka w raporcie
    out = engine.restore_commit(rep["job_id"], {fuzzy["id"]: {"replacement": "Kowalskiuś"}})["text"]
    assert "Zdrobniale: Kowalskiuś." in out


# ---------------------------------------------------------------- CSV

def test_csv_cycle_keeps_dialect(engine, work):
    src = os.path.join(work, "lista_plac.csv")
    raw = open(src, "rb").read()
    snap = engine.job_create([src])
    res = engine.job_export(snap["job_id"], os.path.join(work, "out"))
    out = res["files"][0]
    data = open(out, "rb").read()
    assert data.startswith(b"\xef\xbb\xbf") and b";" in data and b"\r\n" in data
    _assert_no_leaks(out, ["Jan Kowalski", "anna.wisniewska@bystrzak-consulting.pl", "602-345-678"])
    rep = engine.restore_analyze(path=out)
    back = engine.restore_commit(rep["job_id"])["file"]
    assert open(back, "rb").read() == raw


# ---------------------------------------------------------------- XLSX

def _cells(path):
    wb = openpyxl.load_workbook(path)
    out = {}
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None:
                    out[(ws.title, c.coordinate)] = str(c.value)
    return wb, out


def test_xlsx_zero_leaks_and_formulas_intact(engine, work, samples):
    facts = samples["facts"]
    src = os.path.join(work, "lista_plac.xlsx")
    snap = engine.job_create([src])
    res = engine.job_export(snap["job_id"], os.path.join(work, "out"))
    out = res["files"][0]
    assert not res["warnings"], res["warnings"]
    _assert_no_leaks(out, ["Jan Kowalski", "Kowalski", "Kowalskiego", "Anna Wiśniewska", "Anny Wiśniewskiej",
                           "Wiśniewskiej", "Marek Zając", facts["PESEL_JAN"], facts["PESEL_ANNA"], facts["IBAN"],
                           "jan.kowalski@poczta-testowa.pl", "601 234 567", "Bystrzak Consulting"])
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        custom = z.read("docProps/custom.xml").decode()
        core = z.read("docProps/core.xml").decode()
    assert res["session_id"] in custom
    assert not re.search(r"<dc:creator>[^<]+", core) and "Wiśniewska" not in core
    assert not any(n.startswith("docProps/thumbnail") for n in names)
    wb, cells = _cells(out)
    titles = [ws.title for ws in wb.worksheets]
    assert titles[0] == "Pracownicy" and titles[2] == "Podsumowanie"
    kow = titles[1]
    assert kow.startswith("OSOBA_") and "[" not in kow
    assert cells[("Pracownicy", "F5")] == "=SUM(F2:F4)"
    assert cells[("Pracownicy", "G2")].startswith('=IF(A2="[OSOBA_')
    assert cells[(kow, "B2")] == "=Pracownicy!F5"
    assert cells[(kow, "B3")] == f"={kow}!B2/3"
    assert cells[("Podsumowanie", "B1")] == f"={kow}!B2"
    assert "ID: " + res["session_id"] in wb.worksheets[0].oddFooter.right.text


def test_xlsx_fake_mode_restores_identically(engine, work):
    src = os.path.join(work, "lista_plac.xlsx")
    _, orig_cells = _cells(src)
    snap = engine.job_create([src])
    jid = snap["job_id"]
    for cat in ("OSOBA", "PESEL", "EMAIL", "TELEFON", "IBAN"):
        engine.job_set_mode(jid, "fake", category=cat)
    res = engine.job_export(jid, os.path.join(work, "out"), visible_id=False)
    out = res["files"][0]
    rep = engine.restore_analyze(path=out)
    assert rep["session_id"] == res["session_id"]
    back = engine.restore_commit(rep["job_id"])["file"]
    _, back_cells = _cells(back)
    assert back_cells == orig_cells


def test_batch_shares_one_map(engine, work):
    snap = engine.job_create([os.path.join(work, "umowa.txt"), os.path.join(work, "lista_plac.xlsx"),
                              os.path.join(work, "lista_plac.csv")])
    jan = [e for e in snap["entities"] if e["label"] == "Jan Kowalski"]
    assert len(jan) == 1
    res = engine.job_export(snap["job_id"], os.path.join(work, "out"))
    token = jan[0]["token"]
    for f in res["files"]:
        assert token in "\n".join(t for _, t in file_texts(f)), f
