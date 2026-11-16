"""Wspólny model dokumentu: lista jednostek tekstu (TextUnit), na które nakładamy zamiany."""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable

from ..core.textutil import Span


class EngineError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


@dataclass
class TextUnit:
    id: str
    text: str
    loc: str
    kind: str = "text"  # text | number | formula | sheetname | meta
    # filtr dopuszczalnych zamian (np. w formułach tylko wewnątrz literałów "…")
    span_filter: Callable[[int, int], bool] | None = None
    preview: bool = True  # czy pokazywać w podglądzie (np. metadane – tak, ale osobno)


class Document(ABC):
    format: str = ""

    def __init__(self, path: str):
        self.path = path
        self.name = os.path.basename(path)
        self.units: list[TextUnit] = []

    @abstractmethod
    def apply(self, edits: dict[str, list[Span]]) -> None:
        """Nakłada zamiany na jednostki (id -> lista spanów)."""

    def set_session_id(self, sid: str, visible: bool) -> None:  # noqa: B027
        pass

    def read_session_ids(self) -> list[str]:
        return []

    def scrub_metadata(self) -> None:  # noqa: B027
        pass

    @abstractmethod
    def save(self, path: str) -> None:
        ...

    def unit(self, uid: str) -> TextUnit:
        for u in self.units:
            if u.id == uid:
                return u
        raise KeyError(uid)


def safe_write(path: str, data: bytes) -> None:
    """Zapis z czytelnym błędem, gdy plik jest otwarty w innym programie (częste w Windows)."""
    tmp = path + ".maskator-tmp"
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except PermissionError as exc:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise EngineError("file_locked", f"Plik jest otwarty w innym programie lub brak uprawnień: {path}") from exc
