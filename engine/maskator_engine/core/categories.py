"""Kategorie danych wrażliwych, ich kolory i domyślne ustawienia."""

from __future__ import annotations

# kod -> (nazwa PL, nazwa EN, kolor, domyślnie włączona)
CATEGORIES: dict[str, tuple[str, str, str, bool]] = {
    "OSOBA": ("Osoba", "Person", "#f08c00", True),
    "FIRMA": ("Firma", "Company", "#1c7ed6", True),
    "EMAIL": ("E-mail", "E-mail", "#2f9e44", True),
    "TELEFON": ("Telefon", "Phone", "#0c8599", True),
    "PESEL": ("PESEL", "PESEL", "#e03131", True),
    "NIP": ("NIP", "Tax ID (NIP)", "#c2255c", True),
    "REGON": ("REGON", "REGON", "#9c36b5", True),
    "IBAN": ("Nr konta", "Bank account", "#6741d9", True),
    "DOWOD": ("Dowód osobisty", "ID card", "#d6336c", True),
    "PASZPORT": ("Paszport", "Passport", "#a61e4d", True),
    "ADRES": ("Adres", "Address", "#5c940d", True),
    "KOD": ("Kod pocztowy", "Postal code", "#66a80f", True),
    "MIASTO": ("Miejscowość", "City", "#74b816", True),
    "DATA": ("Data urodzenia", "Date of birth", "#e8590c", True),
    "KARTA": ("Karta płatnicza", "Payment card", "#862e9c", True),
    "IP": ("Adres IP", "IP address", "#495057", True),
    "URL": ("URL", "URL", "#868e96", True),
    "KRS": ("KRS", "Court register (KRS)", "#7048e8", True),
    "SEKRET": ("Hasło / klucz", "Password / key", "#c92a2a", True),
    "KWOTA": ("Kwota", "Amount", "#fab005", False),
    "WLASNE": ("Własne", "Custom", "#343a40", True),
}

MODES = ("token", "redact", "fake")

DEFAULT_MODES: dict[str, str] = {c: "token" for c in CATEGORIES}

# Formy, w które AI potrafi odmienić nazwę kategorii w tokenie: forma -> (kategoria, przypadek)
# Przypadki: 0 mianownik, 1 dopełniacz, 2 celownik, 3 biernik, 4 narzędnik, 5 miejscownik, 6 wołacz
TOKEN_ALIASES: dict[str, tuple[str, int]] = {}
for _cat in CATEGORIES:
    TOKEN_ALIASES[_cat] = (_cat, 0)
for _cat, _forms in {
    "OSOBA": ["OSOBA", "OSOBY", "OSOBIE", "OSOBĘ", "OSOBĄ", "OSOBIE", "OSOBO"],
    "FIRMA": ["FIRMA", "FIRMY", "FIRMIE", "FIRMĘ", "FIRMĄ", "FIRMIE", "FIRMO"],
    "MIASTO": ["MIASTO", "MIASTA", "MIASTU", "MIASTO", "MIASTEM", "MIEŚCIE", "MIASTO"],
}.items():
    for _case, _f in enumerate(_forms):
        TOKEN_ALIASES.setdefault(_f, (_cat, _case))
        # wariant bez polskich znaków
        _ascii = _f.translate(str.maketrans("ĘĄŚĆŻŹŃÓŁ", "EASCZZNOL"))
        TOKEN_ALIASES.setdefault(_ascii, (_cat, _case))


def category_meta() -> list[dict]:
    return [
        {"code": c, "pl": pl, "en": en, "color": col, "default_enabled": on}
        for c, (pl, en, col, on) in CATEGORIES.items()
    ]
