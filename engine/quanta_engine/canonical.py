"""Canonical JSON (algorithm `quanta-canonical-json-1`) and SHA-256 hashing.

Rules: UTF-8, object keys sorted by code point, no insignificant whitespace, finite numbers only,
integral floats are written as integers (so 4 and 4.0 hash identically), other floats use the
shortest round-trip representation. Booleans/null/strings follow RFC 8259.
"""
from __future__ import annotations

import hashlib
import json
import math
import unicodedata
from typing import Any

MAX_DEPTH = 32
# Characters that are invisible or change the direction of the text around them. They are removed from names, so a
# title cannot be made to look like another title or like nothing at all.
INVISIBLE = {0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF, 0x00AD, 0x061C, 0x200E, 0x200F} | set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A))


def clean_text(value: str, limit: int) -> str | None:
    """A name as it will be stored: composed (NFC), without invisible or direction-changing characters, with runs of
    white space as one space. None when it has a control character, nothing visible, or is longer than the limit."""
    text = unicodedata.normalize("NFC", value)
    text = "".join(ch for ch in text if ord(ch) not in INVISIBLE)
    text = " ".join(text.split())
    if not text or len(text) > limit or not all(ch.isprintable() for ch in text):
        return None
    if not any(unicodedata.category(ch)[0] in "LNPS" for ch in text):       # letters, digits, punctuation, symbols
        return None
    return text


class CanonicalError(ValueError):
    pass


def normalise(value: Any, _depth: int = 0) -> Any:
    """Return a copy with canonical number forms; reject NaN/Infinity, non-string keys and deep nesting."""
    if _depth > MAX_DEPTH:
        raise CanonicalError("value nested deeper than %d levels" % MAX_DEPTH)
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise CanonicalError("non-finite number")
        if value == int(value) and abs(value) < 2**53:
            return int(value)
        return value
    if isinstance(value, (list, tuple)):
        return [normalise(v, _depth + 1) for v in value]
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise CanonicalError("object keys must be strings")
            out[k] = normalise(v, _depth + 1)
        return out
    raise CanonicalError("unsupported type %s" % type(value).__name__)


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(normalise(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_hash(value: Any) -> str:
    return sha256_hex(canonical_bytes(value))


def parse_strict(text: str | bytes, max_bytes: int = 4 * 1024 * 1024) -> Any:
    """Parse JSON rejecting oversized input, NaN/Infinity literals and duplicate object keys."""
    raw = text.encode("utf-8") if isinstance(text, str) else text
    if len(raw) > max_bytes:
        raise CanonicalError("document exceeds %d bytes" % max_bytes)

    def no_dupes(pairs):
        seen = {}
        for k, v in pairs:
            if k in seen:
                raise CanonicalError("duplicate key %r" % k)
            seen[k] = v
        return seen

    def no_const(name):
        raise CanonicalError("non-finite literal %s" % name)

    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=no_dupes, parse_constant=no_const)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise CanonicalError("malformed JSON: %s" % exc) from exc
    return normalise(value)
