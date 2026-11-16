"""Usuwanie metadanych z obrazów (EXIF/XMP/IPTC/komentarze, GPS) bez zmiany pikseli."""

from __future__ import annotations

import struct

_JPEG_DROP = {0xE1, 0xED, 0xFE}  # APP1 (EXIF/XMP), APP13 (IPTC/Photoshop), COM
_PNG_DROP = {b"tEXt", b"zTXt", b"iTXt", b"eXIf", b"tIME"}


def _strip_jpeg(data: bytes) -> bytes:
    if not data.startswith(b"\xff\xd8"):
        return data
    out = bytearray(b"\xff\xd8")
    i = 2
    n = len(data)
    while i + 4 <= n:
        if data[i] != 0xFF:
            return data  # nietypowa struktura – zostawiamy bez zmian
        marker = data[i + 1]
        if marker == 0xDA:  # początek danych obrazu – reszta bez zmian
            out += data[i:]
            return bytes(out)
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            out += data[i:i + 2]
            i += 2
            continue
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        seg = data[i:i + 2 + length]
        if marker not in _JPEG_DROP:
            out += seg
        i += 2 + length
    return data


def _strip_png(data: bytes) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    if not data.startswith(sig):
        return data
    out = bytearray(sig)
    i = 8
    while i + 8 <= len(data):
        length = struct.unpack(">I", data[i:i + 4])[0]
        ctype = data[i + 4:i + 8]
        chunk = data[i:i + 12 + length]
        if ctype not in _PNG_DROP:
            out += chunk
        i += 12 + length
        if ctype == b"IEND":
            break
    return bytes(out)


def strip_image_metadata(name: str, data: bytes) -> bytes:
    low = name.lower()
    try:
        if low.endswith((".jpg", ".jpeg")):
            return _strip_jpeg(data)
        if low.endswith(".png"):
            return _strip_png(data)
    except (struct.error, IndexError):
        return data
    return data
