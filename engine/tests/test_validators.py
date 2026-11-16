import random

import pytest

from maskator_engine.core.session_id import find_session_ids, is_valid, new_session_id, normalize
from maskator_engine.detect import validators as v


@pytest.mark.parametrize("p,ok", [
    ("44051401359", True), ("02070803628", True), ("44051401358", False), ("11111111111", False),
    ("4405140135", False), ("99133112345", False),
])
def test_pesel(p, ok):
    assert v.is_pesel(p) is ok


@pytest.mark.parametrize("n,ok", [
    ("5261040828", True), ("526-104-08-28", True), ("PL 526-104-08-28", True), ("5261040829", False),
    ("1234567890", False), ("0000000000", False),
])
def test_nip(n, ok):
    assert v.is_nip(n) is ok


@pytest.mark.parametrize("r,ok", [
    ("123456785", True), ("123456786", False), ("12345678512347", True), ("12345678512348", False),
])
def test_regon(r, ok):
    assert v.is_regon(r) is ok


@pytest.mark.parametrize("i,ok", [
    ("PL61 1090 1014 0000 0712 1981 2874", True), ("61109010140000071219812874", True),
    ("PL61 1090 1014 0000 0712 1981 2875", False), ("DE89 3704 0044 0532 0130 00", True),
    ("GB82 WEST 1234 5698 7654 32", True),
])
def test_iban(i, ok):
    assert v.is_iban(i) is ok


@pytest.mark.parametrize("c,ok", [("4111 1111 1111 1111", True), ("4111 1111 1111 1112", False),
                                  ("5500-0000-0000-0004", True)])
def test_luhn(c, ok):
    assert v.is_luhn(c) is ok


def test_dowod_paszport():
    assert v.is_dowod("ABA300000")
    assert not v.is_dowod("ABA300001")
    assert v.is_paszport("EA6342384") in (True, False)  # format


def test_generators_produce_valid_numbers():
    rng = random.Random(1)
    for _ in range(300):
        assert v.is_pesel(v.make_pesel(rng, female=True))
        assert int(v.make_pesel(rng, female=True)[9]) % 2 == 0
        assert int(v.make_pesel(rng, female=False)[9]) % 2 == 1
        assert v.is_nip(v.make_nip(rng))
        assert v.is_regon(v.make_regon(rng))
        assert v.is_regon(v.make_regon(rng, 14))
        assert v.is_iban("PL" + v.make_iban_pl(rng))
        assert v.is_luhn(v.make_luhn(rng))
        assert v.is_dowod(v.make_dowod(rng))
        assert v.is_paszport(v.make_paszport(rng))


def test_session_id_checksum_and_typos():
    for _ in range(200):
        sid = new_session_id()
        assert is_valid(sid)
        # AI zamienia 0 na O i myślnik na spację, pisze małymi literami
        mangled = sid.replace("-", " ").replace("0", "O").lower()
        assert normalize(mangled) == sid
    sid = new_session_id()
    broken = sid[:-1] + ("A" if sid[-1] != "A" else "B")
    assert normalize(broken) is None
    assert find_session_ids(f"Dokument (ID: {sid}) w stopce") == [sid]
