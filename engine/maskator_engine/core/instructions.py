"""Gotowa instrukcja dla AI, którą użytkownik wkleja razem z zanonimizowanym plikiem."""

from __future__ import annotations


def ai_instruction(session_id: str, tokens: list[str], has_fakes: bool, has_redactions: bool, lang: str = "pl") -> str:
    examples = ", ".join(sorted(set(tokens), key=lambda t: (len(t), t))[:4])
    if lang == "en":
        lines = []
        if tokens:
            lines.append(
                f"This document contains placeholders in square brackets, e.g. {examples}. Treat them as proper names: "
                "do not change, translate, inflect, merge or remove them, and keep the square brackets exactly as they are."
            )
        if has_fakes:
            lines.append("Keep all personal names, companies, numbers and addresses spelled exactly as in the document.")
        if has_redactions:
            lines.append("Text replaced with █ characters has been removed on purpose – do not try to guess it.")
        lines.append(f"If you create a new file, keep the document ID {session_id} in it (e.g. in the footer).")
        return "\n".join(lines)
    lines = []
    if tokens:
        lines.append(
            f"Ten dokument zawiera znaczniki w nawiasach kwadratowych, np. {examples}. Traktuj je jak nazwy własne: "
            "nie zmieniaj ich, nie tłumacz, nie odmieniaj, nie łącz i nie usuwaj; zachowaj nawiasy kwadratowe dokładnie "
            "w tej postaci. Jeśli zdanie wymaga odmiany, przebuduj je tak, żeby znacznik pozostał w niezmienionej formie."
        )
    if has_fakes:
        lines.append("Imiona, nazwiska, nazwy firm, numery i adresy zapisuj dokładnie tak, jak w dokumencie.")
    if has_redactions:
        lines.append("Fragmenty zastąpione znakami █ zostały celowo usunięte – nie próbuj ich odgadywać.")
    lines.append(f"Jeśli tworzysz nowy plik, zachowaj w nim identyfikator dokumentu {session_id} (np. w stopce).")
    return "\n".join(lines)
