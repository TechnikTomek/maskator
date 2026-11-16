import pytest

from maskator_engine.core import inflect
from maskator_engine.core.names import FAKE_FIRST_FEMALE, FAKE_FIRST_MALE, FAKE_SURNAMES, feminine_surname


@pytest.mark.parametrize("first,last,expected", [
    ("Jan", "Nowak", ["Jan Nowak", "Jana Nowaka", "Janowi Nowakowi", "Jana Nowaka", "Janem Nowakiem", "Janie Nowaku"]),
    ("Anna", "Kowalska", ["Anna Kowalska", "Anny Kowalskiej", "Annie Kowalskiej", "Annę Kowalską", "Anną Kowalską", "Annie Kowalskiej"]),
    ("Marek", "Wiśniewski", ["Marek Wiśniewski", "Marka Wiśniewskiego", "Markowi Wiśniewskiemu", "Marka Wiśniewskiego", "Markiem Wiśniewskim", "Marku Wiśniewskim"]),
    ("Agnieszka", "Sikora", ["Agnieszka Sikora", "Agnieszki Sikory", "Agnieszce Sikorze", "Agnieszkę Sikorę", "Agnieszką Sikorą", "Agnieszce Sikorze"]),
    ("Piotr", "Zieliński", ["Piotr Zieliński", "Piotra Zielińskiego", "Piotrowi Zielińskiemu", "Piotra Zielińskiego", "Piotrem Zielińskim", "Piotrze Zielińskim"]),
    ("Kacper", "Lis", ["Kacper Lis", "Kacpra Lisa", "Kacprowi Lisowi", "Kacpra Lisa", "Kacprem Lisem", "Kacprze Lisie"]),
    ("Maria", "Nowak", ["Maria Nowak", "Marii Nowak", "Marii Nowak", "Marię Nowak", "Marią Nowak", "Marii Nowak"]),
])
def test_person_forms(first, last, expected):
    assert inflect.person_forms(first, last)["full"][:6] == expected


@pytest.mark.parametrize("form,gender,cases,lemma", [
    ("Nowaka", "m", {1}, "Nowak"), ("Kowalskiej", "f", {1}, "Kowalska"), ("Dudka", "m", {1}, "Dudek"),
    ("Zielińskim", "m", {4}, "Zieliński"), ("Mazurze", "m", {5}, "Mazur"), ("Sikory", "f", {1}, "Sikora"),
])
def test_lemmatize(form, gender, cases, lemma):
    assert inflect.lemmatize_surname(form, gender, cases) == lemma


def test_fake_names_decline_with_certainty():
    for n in FAKE_FIRST_MALE:
        assert inflect.decline(n, "m")[1], n
    for n in FAKE_FIRST_FEMALE:
        assert inflect.decline(n, "f")[1], n
    for s in FAKE_SURNAMES:
        assert inflect.decline(s, "m", True)[1], s
        assert inflect.decline(feminine_surname(s), "f", True)[1], s


def test_fake_forms_roundtrip_to_lemma():
    """Każda forma fałszywego nazwiska musi dać się sprowadzić z powrotem do mianownika."""
    for s in FAKE_SURNAMES:
        forms, _ = inflect.decline(s, "m", True)
        for c, f in enumerate(forms):
            assert inflect.lemmatize_surname(f, "m", {c}) == s, (s, c, f)


def test_full_name_restore_uses_correct_genitive():
    """Regresja: „Kacper” → „Kacpra” (e ruchome), nie „Kacpera”."""
    assert inflect.person_forms("Kacper", "Górski")["full"][1] == "Kacpra Górskiego"
