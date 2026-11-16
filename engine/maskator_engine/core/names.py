"""Słowniki polskich imion i nazwisk (dane fikcyjne / publicznie znane listy popularnych imion)."""

from __future__ import annotations

from functools import lru_cache

_MALE = """
Adam Adrian Albert Aleksander Alan Alfred Andrzej Antoni Arkadiusz Artur Bartłomiej Bartosz Benedykt
Bernard Błażej Bogdan Bogusław Bolesław Borys Bronisław Cezary Czesław Damian Daniel Dariusz Dawid
Dominik Edward Emil Eryk Eugeniusz Fabian Feliks Filip Franciszek Gabriel Grzegorz Gustaw Henryk
Hubert Ignacy Igor Ireneusz Jacek Jakub Jan Janusz Jarosław Jerzy Józef Julian Juliusz Kacper Kamil
Karol Kazimierz Konrad Kornel Krystian Krzysztof Leon Leszek Lucjan Ludwik Łukasz Maciej Maksymilian
Marcel Marcin Marek Marian Mariusz Mateusz Michał Mieczysław Mikołaj Miłosz Mirosław Nikodem Norbert
Oliwer Oskar Patryk Paweł Piotr Przemysław Radosław Rafał Robert Roman Ryszard Sebastian Seweryn
Sławomir Stanisław Stefan Szymon Tadeusz Tomasz Tymon Tymoteusz Wacław Waldemar Wiesław Wiktor
Witold Władysław Włodzimierz Wojciech Zbigniew Zdzisław Zenon Zygmunt Kuba Bartek Ernest Rafał
"""

_FEMALE = """
Ada Adrianna Agata Agnieszka Aleksandra Alicja Amelia Anastazja Angelika Aniela Anita Anna Antonina
Barbara Beata Bogumiła Bożena Danuta Daria Dominika Dorota Edyta Elżbieta Emilia Ewa Ewelina
Gabriela Grażyna Halina Hanna Helena Irena Iwona Izabela Jadwiga Janina Joanna Jolanta Julia Justyna
Kamila Karolina Katarzyna Kinga Klaudia Krystyna Laura Lena Lidia Magdalena Maja Małgorzata Marianna
Maria Marta Martyna Milena Monika Natalia Nikola Oliwia Olga Patrycja Paulina Renata Róża Sandra
Sylwia Stanisława Teresa Urszula Wanda Weronika Wiktoria Wioletta Zofia Zuzanna Żaneta Kasia Basia
Zosia Ola Ania Gosia Jadwiga Celina Dagmara Eliza Ilona Inga Julita Kalina Klara Lucyna Marzena
Michalina Nina Roksana Sabina Sara Sonia Wiesława Bianka
"""

# Imiona do generowania fałszywek – wyłącznie o regularnej odmianie (zweryfikowane testami).
FAKE_FIRST_MALE = """
Adam Albert Bartosz Damian Dawid Dominik Filip Grzegorz Hubert Igor Jakub Kamil Konrad Krystian
Łukasz Maciej Mateusz Norbert Oskar Patryk Przemysław Radosław Robert Sebastian Szymon Wiktor
Witold Tomasz Michał Adrian Artur Bogdan Cezary Fabian Gustaw Julian Oliwer Seweryn Tymon
""".split()

FAKE_FIRST_FEMALE = """
Alicja Beata Dorota Edyta Ewelina Gabriela Iwona Joanna Justyna Karolina Klaudia Lena Magdalena
Marta Monika Natalia Patrycja Renata Sylwia Weronika Wioletta Zuzanna Paulina Aleksandra Izabela
Emilia Olga Agata Halina Milena Martyna Oliwia Kamila Laura Teresa Urszula Wanda Edyta Sabina
""".split()

# Nazwiska do fałszywek (forma męska). Przymiotnikowe (-ski/-cki) mają formę żeńską -ska/-cka.
FAKE_SURNAMES = """
Zieliński Wiśniewski Lewandowski Kamiński Dąbrowski Kozłowski Jankowski Wojciechowski Kwiatkowski
Piotrowski Grabowski Nowakowski Pawłowski Michalski Wróblewski Jabłoński Majewski Olszewski
Malinowski Górski Witkowski Rutkowski Ostrowski Tomaszewski Jasiński Zalewski Czarnecki Sawicki
Sokołowski Urbański Maciejewski Szczepański Kucharski Kalinowski Wysocki Adamski Wasilewski
Czerwiński Andrzejewski Głowacki Zakrzewski Sikorski Krajewski Gajewski Szymański Laskowski
Krawczyk Mazurkiewicz Zając Walczak Baran Michalak Szewczyk Pietrzak Kubiak Wilk Lis Mazur Sobczak
Cieślak Kołodziej Sikora Woźniak Adamczyk Pawlak Wójcik Kowalczyk Lewicki Borkowski Sadowski
""".split()

_MALE_A_NAMES = {"Kuba", "Barnaba", "Bonawentura", "Kosma", "Jarema"}


@lru_cache(maxsize=1)
def first_names() -> dict[str, str]:
    """Imię (mianownik) -> płeć 'm'/'f'."""
    out: dict[str, str] = {}
    try:  # uzupełnienie listami z Faker (jeśli dostępne)
        from faker.providers.person.pl_PL import Provider as P

        for n in P.first_names_male:
            if " " not in n:
                out[n] = "m"
        for n in P.first_names_female:
            if " " not in n:
                out[n] = "f"
    except Exception:  # pragma: no cover
        pass
    for n in _MALE.split():
        out[n] = "m"
    for n in _FEMALE.split():
        out[n] = "f"
    return out


def guess_gender(first: str) -> str:
    known = first_names().get(first)
    if known:
        return known
    if first.endswith("a") and first not in _MALE_A_NAMES:
        return "f"
    return "m"


def feminine_surname(male: str) -> str:
    for suf in ("ski", "cki", "dzki"):
        if male.endswith(suf):
            return male[:-1] + "a"
    return male


@lru_cache(maxsize=1)
def known_surnames() -> set[str]:
    common = """Nowak Kowalski Wiśniewski Wójcik Kowalczyk Kamiński Lewandowski Zieliński Szymański Woźniak Dąbrowski
    Kozłowski Jankowski Mazur Wojciechowski Kwiatkowski Krawczyk Kaczmarek Piotrowski Grabowski Zając Pawłowski
    Michalski Król Wieczorek Jabłoński Wróbel Nowakowski Majewski Olszewski Stępień Malinowski Jaworski Adamczyk
    Dudek Nowicki Pawlak Górski Witkowski Walczak Sikora Baran Rutkowski Michalak Szewczyk Ostrowski Tomaszewski
    Pietrzak Zalewski Wróblewski Jasiński Marciniak Bąk Zawadzki Sadowski Jakubowski Duda Włodarczyk Wilk Chmielewski
    Borkowski Sokołowski Szczepański Sawicki Lis Kucharski Kalinowski Wysocki Mazurek Kubiak Maciejewski Czarnecki""".split()
    out = set(FAKE_SURNAMES + common) | {feminine_surname(x) for x in FAKE_SURNAMES + common}
    try:
        from faker.providers.person.pl_PL import Provider as P

        out |= set(P.male_last_names) | {feminine_surname(x) for x in P.male_last_names}
    except Exception:  # pragma: no cover
        pass
    return out
