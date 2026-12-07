"""Generowanie realistycznych, spójnych i UNIKALNYCH fałszywych danych (Faker pl_PL + generatory z sumami kontrolnymi).

Zasady:
* ta sama wartość oryginalna -> ta sama fałszywka (pilnuje tego mapa sesji),
* fałszywka (we wszystkich formach odmiany) nie może występować w oryginalnych dokumentach
  ani w innych sesjach w sejfie – inaczej przywracanie byłoby niejednoznaczne,
* zachowujemy format oryginału (spacje, myślniki, prefiks PL / +48).
"""

from __future__ import annotations

import random
import re
from typing import Callable

from faker import Faker

from ..detect import validators as v
from . import inflect
from .names import FAKE_FIRST_FEMALE, FAKE_FIRST_MALE, FAKE_SURNAMES, feminine_surname
from .textutil import collapse_digit_separators, digits_only, norm_key

FREE_DOMAINS = {"gmail.com", "wp.pl", "onet.pl", "o2.pl", "interia.pl", "op.pl", "poczta.fm", "tlen.pl",
                "outlook.com", "hotmail.com", "yahoo.com", "icloud.com", "proton.me", "protonmail.com", "gazeta.pl"}


def reformat_like(original: str, new_chars: str) -> str:
    """Wstawia nowe cyfry/znaki w miejsce cyfr oryginału, zachowując separatory i prefiksy."""
    out = []
    it = iter(new_chars)
    for ch in original:
        if ch.isdigit():
            out.append(next(it, "0"))
        else:
            out.append(ch)
    rest = "".join(it)
    return "".join(out) + rest


def _compatible(fake: dict, orig: dict) -> bool:
    """Fałszywka nie może mieć „zlewających się” przypadków tam, gdzie oryginał je rozróżnia
    (np. „Alicji” = dopełniacz i celownik, a „Anny” ≠ „Annie”) – inaczej przywracanie nie wie, którą formę wstawić."""
    for key in ("full", "first", "last"):
        f, o = fake[key], orig[key]
        for a in range(7):
            for b in range(a + 1, 7):
                if f[a] == f[b] and o[a] != o[b] and f[a]:
                    return False
    return True


class FakeFactory:
    def __init__(self, source_text: str, is_taken: Callable[[str], bool] | None = None, seed: int | None = None):
        self.rng = random.Random(seed)
        self.faker = Faker("pl_PL")
        self.faker.seed_instance(self.rng.randint(0, 2**31))
        self.source_cf = source_text.casefold()
        self.source_digits = collapse_digit_separators(source_text)
        self.is_taken = is_taken or (lambda _k: False)
        self.used: set[str] = set()
        self.used_first: set[str] = set()

    # ------------------------------------------------------------ unikalność

    def _word_in_source(self, value: str) -> bool:
        return re.search(r"(?<![\w])" + re.escape(value.casefold()) + r"(?![\w])", self.source_cf) is not None

    def _free(self, forms: list[str], numeric: bool = False) -> bool:
        for f in set(forms):
            if not f:
                continue
            k = norm_key(f)
            if k in self.used or self.is_taken(k):
                return False
            if numeric:
                d = digits_only(f)
                if d and d in self.source_digits:
                    return False
            elif self._word_in_source(f):
                return False
        return True

    def _claim(self, forms: list[str]) -> None:
        for f in forms:
            self.used.add(norm_key(f))

    def _unique(self, gen: Callable[[], str], numeric: bool = False, tries: int = 200) -> str:
        for _ in range(tries):
            val = gen()
            if self._free([val], numeric):
                self._claim([val])
                return val
        raise RuntimeError("Nie udało się wygenerować unikalnej fałszywki")

    # ------------------------------------------------------------ osoby

    def person(self, gender: str, orig_first: str, orig_last: str) -> dict:
        orig_forms = inflect.person_forms(orig_first, orig_last, gender)
        firsts = FAKE_FIRST_FEMALE if gender == "f" else FAKE_FIRST_MALE
        for attempt in range(400):
            first = self.rng.choice(firsts) if orig_first else ""
            if first and first in self.used_first and attempt < 200:
                continue
            last_m = self.rng.choice(FAKE_SURNAMES) if orig_last else ""
            if gender == "f" and orig_last and not last_m.endswith(("ski", "cki", "dzki")):
                continue  # nazwiska kobiet typu „Kubiak” się nie odmieniają – tracilibyśmy przypadek
            last = feminine_surname(last_m) if gender == "f" else last_m
            if first and first == orig_first or last and last == orig_last:
                continue
            pf = inflect.person_forms(first, last, gender)
            if not _compatible(pf, orig_forms) and attempt < 350:
                continue
            forms = [f for f in pf["full"] + pf["last"] if f]
            # imię samo nie musi być unikalne globalnie – unikalność zapewnia nazwisko
            if not self._free(forms):
                continue
            self._claim(forms)
            if first:
                self.used_first.add(first)
            return {"first": first, "last": last, "gender": gender, "forms": pf}
        raise RuntimeError("Nie udało się wygenerować unikalnej osoby")

    # ------------------------------------------------------------ pozostałe kategorie

    def value(self, category: str, original: str) -> str:
        f, rng = self.faker, self.rng
        d = digits_only(original)
        if category == "EMAIL":
            domain = original.rsplit("@", 1)[-1].lower()

            def gen():
                user = f.user_name()
                dom = f.free_email_domain() if domain in FREE_DOMAINS else f.domain_name()
                return f"{user}@{dom}"
            return self._unique(gen)
        if category == "TELEFON":
            def gen():
                nat = d[-9:] if len(d) >= 9 else d
                head = nat[:1] if nat[:1] in "45678" else str(rng.choice([5, 6, 7, 8]))
                new = head + "".join(str(rng.randint(0, 9)) for _ in range(len(nat) - 1))
                prefix = d[: len(d) - len(nat)]
                return reformat_like(original, prefix + new)
            return self._unique(gen, numeric=True)
        if category == "PESEL":
            female = (int(d[9]) % 2 == 0) if len(d) == 11 else None
            return self._unique(lambda: v.make_pesel(rng, female), numeric=True)
        if category == "NIP":
            return self._unique(lambda: reformat_like(original, v.make_nip(rng)), numeric=True)
        if category == "REGON":
            return self._unique(lambda: reformat_like(original, v.make_regon(rng, 14 if len(d) == 14 else 9)), numeric=True)
        if category == "IBAN":
            def gen():
                if original.strip().upper()[:2].isalpha() and not original.strip().upper().startswith("PL"):
                    return f.iban()
                return reformat_like(original, v.make_iban_pl(rng))
            return self._unique(gen, numeric=True)
        if category == "KARTA":
            return self._unique(lambda: reformat_like(original, v.make_luhn(rng, len(d), d[:1] or "4")), numeric=True)
        if category == "DOWOD":
            sp = " " if " " in original.strip() else ""
            return self._unique(lambda: (lambda x: x[:3] + sp + x[3:])(v.make_dowod(rng)))
        if category == "PASZPORT":
            sp = " " if " " in original.strip() else ""
            return self._unique(lambda: (lambda x: x[:2] + sp + x[2:])(v.make_paszport(rng)))
        if category == "KRS":
            return self._unique(lambda: "0000" + "".join(str(rng.randint(0, 9)) for _ in range(6)), numeric=True)
        if category == "SEKRET":
            def gen():
                # ten sam „kształt”: wielkie/małe litery, cyfry i znaki zostają na swoich miejscach
                if original.startswith("-----BEGIN"):
                    head, _, rest = original.partition("\n")
                    tail = rest[rest.rfind("-----END"):] if "-----END" in rest else ""
                    body = "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/")
                                   for _ in range(64))
                    return f"{head}\n{body}\n{tail}"
                keep = re.match(r"(sk-ant-|sk-proj-|sk-|gh[pousr]_|github_pat_|AKIA|ASIA|AIza|xox[abprs]-|[rps]k_(?:live|test)_)?", original).group()
                out = [keep]
                for ch in original[len(keep):]:
                    if ch.isdigit():
                        out.append(str(rng.randint(0, 9)))
                    elif ch.isupper():
                        out.append(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ"))
                    elif ch.isalpha():
                        out.append(rng.choice("abcdefghijkmnopqrstuvwxyz"))
                    else:
                        out.append(ch)
                return "".join(out)
            return self._unique(gen)
        if category == "KOD":
            has_city = bool(re.search(r"[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż]", original))
            return self._unique(lambda: f.postcode() + (" " + f.city() if has_city else ""))
        if category == "ADRES":
            has_post = bool(re.search(r"\d{2}-\d{3}", original))
            return self._unique(lambda: f.street_address() + (f", {f.postcode()} {f.city()}" if has_post else ""))
        if category == "MIASTO":
            return self._unique(f.city)
        if category == "FIRMA":
            from .company import BUSINESS_ABBR, ORG_PREFIXES, split_company

            _, suffix = split_company(original.strip())
            first = original.strip().split()[0] if original.strip() else ""
            # zachowaj rodzaj podmiotu: „Fundacja X” → „Fundacja Y”, „P.H.U. X” → „P.H.U. Y”
            lead = first if first in ORG_PREFIXES or re.fullmatch(BUSINESS_ABBR, first) else ""

            def gen():
                base = split_company(f.company())[0]
                base = re.sub(r"^(FPUH|PPUH|PHU|FHU|PPH|P\.P\.H\.U\.|Grupa|Spółdzielnia|Stowarzyszenie|Fundacja)\s+", "", base)
                return " ".join(x for x in (lead, base, suffix) if x)
            return self._unique(gen)
        if category == "DATA":
            def gen():
                y = rng.randint(1950, 2004)
                mo, dd = rng.randint(1, 12), rng.randint(1, 28)
                if re.search(r"\d{4}-\d{2}-\d{2}", original):
                    s = f"{y}-{mo:02d}-{dd:02d}"
                else:
                    sep = re.search(r"\d([./-])\d", original)
                    s = f"{dd:02d}{sep.group(1) if sep else '.'}{mo:02d}{sep.group(1) if sep else '.'}{y}"
                return s + (" r." if original.rstrip().endswith("r.") else "")
            return self._unique(gen, numeric=True)
        if category == "IP":
            if ":" in original:
                return self._unique(f.ipv6)
            return self._unique(lambda: f.ipv4_private())
        if category == "URL":
            return self._unique(lambda: f.url().rstrip("/") + ("/" + f.uri_path() if "/" in original.split("//", 1)[-1] else ""))
        if category == "KWOTA":
            def gen():
                digs = digits_only(original)
                new = str(rng.randint(1, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(len(digs) - 1))
                return reformat_like(original, new)
            return self._unique(gen, numeric=True)
        # WLASNE i inne
        return self._unique(lambda: f"{f.word().capitalize()} {f.word().capitalize()}")
