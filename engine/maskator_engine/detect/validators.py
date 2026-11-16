"""Walidatory polskich identyfikatorów z sumami kontrolnymi oraz ich generatory (dla fałszywek)."""

from __future__ import annotations

import datetime as _dt
import ipaddress
import random

from ..core.textutil import digits_only

# ---------------------------------------------------------------- PESEL

_PESEL_W = (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)


def pesel_birthdate(p: str) -> _dt.date | None:
    yy, mm, dd = int(p[0:2]), int(p[2:4]), int(p[4:6])
    for offset, century in ((80, 1800), (0, 1900), (20, 2000), (40, 2100), (60, 2200)):
        if offset < mm <= offset + 12:
            try:
                return _dt.date(century + yy, mm - offset, dd)
            except ValueError:
                return None
    return None


def pesel_check(p10: str) -> int:
    return (10 - sum(int(a) * w for a, w in zip(p10, _PESEL_W)) % 10) % 10


def is_pesel(value: str) -> bool:
    p = digits_only(value)
    if len(p) != 11 or p == p[0] * 11:
        return False
    return pesel_check(p[:10]) == int(p[10]) and pesel_birthdate(p) is not None


def make_pesel(rng: random.Random, female: bool | None = None, year_range=(1950, 2004)) -> str:
    y = rng.randint(*year_range)
    d = _dt.date(y, 1, 1) + _dt.timedelta(days=rng.randint(0, 364))
    mm = d.month + (20 if d.year >= 2000 else 0)
    serial = f"{rng.randint(0, 999):03d}"
    sex = rng.choice([0, 2, 4, 6, 8] if female else [1, 3, 5, 7, 9]) if female is not None else rng.randint(0, 9)
    body = f"{d.year % 100:02d}{mm:02d}{d.day:02d}{serial}{sex}"
    return body + str(pesel_check(body))


# ---------------------------------------------------------------- NIP

_NIP_W = (6, 5, 7, 2, 3, 4, 5, 6, 7)


def is_nip(value: str) -> bool:
    n = digits_only(value)
    if len(n) != 10 or n == n[0] * 10:
        return False
    c = sum(int(a) * w for a, w in zip(n, _NIP_W)) % 11
    return c != 10 and c == int(n[9])


def make_nip(rng: random.Random) -> str:
    while True:
        body = str(rng.randint(1, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(8))
        c = sum(int(a) * w for a, w in zip(body, _NIP_W)) % 11
        if c != 10:
            return body + str(c)


# ---------------------------------------------------------------- REGON

_REGON9_W = (8, 9, 2, 3, 4, 5, 6, 7)
_REGON14_W = (2, 4, 8, 5, 0, 9, 7, 3, 6, 1, 2, 4, 8)


def _regon_ok(r: str) -> bool:
    w = _REGON9_W if len(r) == 9 else _REGON14_W
    c = sum(int(a) * b for a, b in zip(r, w)) % 11 % 10
    return c == int(r[-1])


def is_regon(value: str) -> bool:
    r = digits_only(value)
    if len(r) not in (9, 14) or r == r[0] * len(r):
        return False
    if len(r) == 14 and not _regon_ok(r[:9]):
        return False
    return _regon_ok(r)


def make_regon(rng: random.Random, length: int = 9) -> str:
    body = str(rng.randint(1, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(7))
    r9 = body + str(sum(int(a) * b for a, b in zip(body, _REGON9_W)) % 11 % 10)
    if length == 9:
        return r9
    body14 = r9 + "".join(str(rng.randint(0, 9)) for _ in range(4))
    return body14 + str(sum(int(a) * b for a, b in zip(body14, _REGON14_W)) % 11 % 10)


# ---------------------------------------------------------------- IBAN / NRB

def _iban_mod97(s: str) -> int:
    num = "".join(str(int(ch, 36)) for ch in s)
    return int(num) % 97


def is_iban(value: str) -> bool:
    s = "".join(ch for ch in value.upper() if ch.isalnum())
    if s.isdigit() and len(s) == 26:
        s = "PL" + s
    if len(s) < 15 or len(s) > 34 or not s[:2].isalpha() or not s[2:4].isdigit():
        return False
    if s.startswith("PL") and len(s) != 28:
        return False
    return _iban_mod97(s[4:] + s[:4]) == 1


_SORT_W = (3, 9, 7, 1, 3, 9, 7)


def make_iban_pl(rng: random.Random) -> str:
    """Zwraca 26 cyfr NRB (bez 'PL') z poprawnym numerem rozliczeniowym i cyframi kontrolnymi."""
    bank = f"{rng.randint(101, 299):03d}" + f"{rng.randint(0, 9999):04d}"
    bank += str((10 - sum(int(a) * w for a, w in zip(bank, _SORT_W)) % 10) % 10)
    account = "".join(str(rng.randint(0, 9)) for _ in range(16))
    bban = bank + account
    check = 98 - _iban_mod97(bban + "PL00")
    return f"{check:02d}{bban}"


# ---------------------------------------------------------------- Luhn (karty)

def is_luhn(value: str) -> bool:
    d = digits_only(value)
    if not 13 <= len(d) <= 19 or d == d[0] * len(d):
        return False
    total = 0
    for i, ch in enumerate(reversed(d)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def make_luhn(rng: random.Random, length: int = 16, first: str = "4") -> str:
    body = first + "".join(str(rng.randint(0, 9)) for _ in range(length - 1 - len(first)))
    for c in range(10):
        if is_luhn(body + str(c)):
            return body + str(c)
    raise AssertionError("unreachable")


# ---------------------------------------------------------------- Dowód osobisty / paszport

def _letter_val(ch: str) -> int:
    return int(ch) if ch.isdigit() else ord(ch) - 55


_DOWOD_W = (7, 3, 1, 9, 7, 3, 1, 7, 3)  # cyfra kontrolna na pozycji 4 (indeks 3)


def is_dowod(value: str) -> bool:
    s = "".join(ch for ch in value.upper() if ch.isalnum())
    if len(s) != 9 or not s[:3].isalpha() or not s[3:].isdigit():
        return False
    total = sum(_letter_val(ch) * w for ch, w in zip(s, _DOWOD_W))
    return total % 10 == 0


def make_dowod(rng: random.Random) -> str:
    letters = "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(3))
    digits = "".join(str(rng.randint(0, 9)) for _ in range(5))
    partial = sum(_letter_val(ch) * w for ch, w in zip(letters, _DOWOD_W[:3]))
    partial += sum(int(ch) * w for ch, w in zip(digits, _DOWOD_W[4:]))
    check = (-partial * 9) % 10  # rozwiązanie 9*x ≡ -partial (mod 10)
    return letters + str(check) + digits


_PASS_W = (7, 3, 9, 1, 7, 3, 1, 7, 3)  # cyfra kontrolna na pozycji 3 (indeks 2)


def is_paszport(value: str) -> bool:
    s = "".join(ch for ch in value.upper() if ch.isalnum())
    if len(s) != 9 or not s[:2].isalpha() or not s[2:].isdigit():
        return False
    total = sum(_letter_val(ch) * w for ch, w in zip(s, _PASS_W))
    return total % 10 == 0


def make_paszport(rng: random.Random) -> str:
    letters = "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(2))
    digits = "".join(str(rng.randint(0, 9)) for _ in range(6))
    partial = sum(_letter_val(ch) * w for ch, w in zip(letters, _PASS_W[:2]))
    partial += sum(int(ch) * w for ch, w in zip(digits, _PASS_W[3:]))
    check = (-partial * 9) % 10  # waga cyfry kontrolnej = 9
    return letters + str(check) + digits


# ---------------------------------------------------------------- IP

def is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False
