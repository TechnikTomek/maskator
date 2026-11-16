"""Kryptografia sejfu: AES-256-GCM + Argon2id."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import zlib

from argon2.low_level import Type, hash_secret_raw
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

KDF_DEFAULTS = {"alg": "argon2id", "t": 3, "m": 65536, "p": 4}


class WrongKey(Exception):
    pass


def b64e(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def b64d(s: str) -> bytes:
    return base64.b64decode(s.encode("ascii"))


def derive_key(password: str, salt: bytes, params: dict | None = None) -> bytes:
    p = params or KDF_DEFAULTS
    return hash_secret_raw(password.encode("utf-8"), salt, time_cost=int(p["t"]), memory_cost=int(p["m"]),
                           parallelism=int(p["p"]), hash_len=32, type=Type.ID)


def seal(key: bytes, data: bytes, aad: bytes) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, data, aad)


def open_sealed(key: bytes, blob: bytes, aad: bytes) -> bytes:
    try:
        return AESGCM(key).decrypt(blob[:12], blob[12:], aad)
    except InvalidTag as exc:
        raise WrongKey("Nieprawidłowy klucz lub uszkodzone dane") from exc


def seal_json(key: bytes, obj, aad: bytes) -> bytes:
    return seal(key, zlib.compress(json.dumps(obj, ensure_ascii=False).encode("utf-8")), aad)


def open_json(key: bytes, blob: bytes, aad: bytes):
    return json.loads(zlib.decompress(open_sealed(key, blob, aad)).decode("utf-8"))


def subkey(master: bytes, label: str) -> bytes:
    return hmac.new(master, b"maskator:" + label.encode(), hashlib.sha256).digest()


def fingerprint(fp_key: bytes, normalized: str) -> bytes:
    return hmac.new(fp_key, normalized.encode("utf-8"), hashlib.sha256).digest()[:16]
