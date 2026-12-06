"""Nazwy firm i organizacji: formy prawne (polskie i zagraniczne) oraz rdzeń nazwy bez formy prawnej."""

from __future__ import annotations

import re

_NBSP = "  "
_S = f"[{_NBSP}]?"

# Formy prawne – od najdłuższych. Wielkość liter dowolna, ale krótkie skróty (SA, AG, SE…) tylko wielkimi.
LEGAL_FORMS = (
    rf"(?i:sp\.{_S}z{_S}o\.{_S}o\.(?:{_S}sp\.{_S}k(?:\.|a\.?))?|sp\.{_S}z{_S}o\.{_S}o"
    r"|spółka z ograniczoną odpowiedzialnością(?: spółka komandytowa)?|prosta spółka akcyjna|spółka akcyjna"
    r"|spółka jawna|spółka komandytowo-akcyjna|spółka komandytowa|spółka partnerska|spółka cywilna"
    rf"|sp\.{_S}k\.{_S}a\.|s\.k\.a\.|sp\.{_S}k\.|sp\.{_S}j\.|sp\.{_S}p\.|s\.c\.|p\.s\.a\."
    r"|s\.a\.|s\.p\.a\.|s\.r\.l\.|s\.a\.s\.|b\.v\.|n\.v\.|a/s"
    rf"|gmbh(?:{_S}&{_S}co\.{_S}kg)?|ltd\.?|limited|llc|l\.l\.c\.|inc\.?|incorporated|corp\.?|corporation"
    r"|plc|sarl|s\.à\.r\.l\.|oy|kft\.?|s\.r\.o\.|a\.s\.)"
    r"|(?:SA|SKA|AG|SE|AB|KG|PSA|SpA|ASA|BV|NV)(?![\w])"
)
RE_LEGAL_TAIL = re.compile(rf"[{_NBSP},]*(?:{LEGAL_FORMS})\s*$")

# słowa rozpoczynające nazwę organizacji („Fundacja Dobre Serce”) – w różnych przypadkach
ORG_PREFIXES = (
    "Fundacja Fundacji Fundację Fundacją Stowarzyszenie Stowarzyszenia Stowarzyszeniu Stowarzyszeniem "
    "Spółdzielnia Spółdzielni Spółdzielnię Spółdzielnią Kancelaria Kancelarii Kancelarię Kancelarią "
    "Przedsiębiorstwo Przedsiębiorstwa Przedsiębiorstwu Przedsiębiorstwem Hurtownia Hurtowni Hurtownię Hurtownią "
    "Agencja Agencji Agencję Agencją Pracownia Pracowni Pracownię Pracownią Wydawnictwo Wydawnictwa "
    "Wydawnictwem Drukarnia Drukarni Drukarnię Drukarnią Piekarnia Piekarni Apteka Apteki Aptekę Apteką "
    "Klinika Kliniki Klinikę Kliniką Przychodnia Przychodni Przychodnię Przychodnią Gabinet Gabinetu Gabinetem "
    "Ośrodek Ośrodka Ośrodkiem"
).split()

# skróty działalności gospodarczej: P.H.U. „Marpol”, PPHU Janex, F.H.U. Kowalski
BUSINESS_ABBR = r"(?:Z\.?P\.?H\.?U\.?|P\.?P\.?H\.?U\.?|F\.?P\.?H\.?U\.?|P\.?H\.?U\.?|F\.?H\.?U\.?|P\.?H\.?|P\.?W\.?|F\.?H\.?|PUH|PTH)"

# słowa wyzwalające („firma X”, „spółką Y”) – nazwa po nich to firma, gdy nie jest osobą
TRIGGERS = (
    "firma firmy firmie firmę firmą spółka spółki spółce spółkę spółką kontrahent kontrahenta kontrahentem "
    "dostawca dostawcy dostawcą producent producenta producentem marka marki markę marką przewoźnik "
    "przewoźnika przewoźnikiem operator operatora operatorem bank banku bankiem ubezpieczyciel ubezpieczyciela"
).split()

# słowa, które nie są częścią nazwy, gdy stoją na jej początku
GENERIC_LEAD = {
    "umowa", "umowy", "umowę", "firma", "firmy", "firmą", "firmie", "spółka", "spółki", "spółką", "spółce", "klient",
    "klienta", "dostawca", "dostawcą", "dostawcy", "zamawiający", "zamawiającym", "wykonawca", "wykonawcą",
    "zleceniodawca", "zleceniodawcą", "zleceniobiorca", "zleceniobiorcą", "sprzedawca", "kupujący", "najemca",
    "wynajmujący", "pożyczkodawca", "pożyczkobiorca", "z", "w", "dla", "przez", "oraz", "między", "pomiędzy",
    "a", "i", "do", "od", "na", "po", "przy", "jest", "dalej", "zwana", "zwaną", "zwanym", "reprezentowana",
    "the", "and", "of", "by", "with", "from", "to", "for", "between",
}

# rdzenie, których nie propagujemy jako samodzielnej nazwy (zbyt ogólne)
_GENERIC_CORES = {"bank", "grupa", "polska", "polski", "firma", "spółka", "holding", "consulting", "studio", "group"}


def split_company(name: str) -> tuple[str, str]:
    """(rdzeń nazwy, forma prawna) – „„Alfa” sp. z o.o.” → („Alfa”, „sp. z o.o.”)."""
    m = RE_LEGAL_TAIL.search(name)
    core, suffix = (name[:m.start()], name[m.start():].strip(" ,  ")) if m and m.start() > 0 else (name, "")
    core = core.strip().strip("„”\"'«»“").strip()
    return core, suffix


def short_name(name: str) -> str | None:
    """Rdzeń nazwy nadający się do szukania samodzielnych wzmianek („InPost” z „InPost sp. z o.o.”)."""
    core, _ = split_company(name)
    if len(core) < 3 or core.casefold() in _GENERIC_CORES:
        return None
    if not re.search(r"[A-ZĄĆĘŁŃÓŚŹŻ]", core):
        return None
    return core
