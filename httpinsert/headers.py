"""Ordered, duplicate-aware header container.

HTTP allows the same header name to appear more than once, and the *order* of
headers (including interleaved duplicates) can be significant when fuzzing.
``Headers`` stores an ordered list of ``[key, value]`` pairs so that

    A: 1
    B: 2
    A: 3

round-trips faithfully instead of being grouped by key.

Lookups are case-insensitive (per RFC 7230) but the original casing is
preserved on the wire, so you can still fuzz header capitalisation.
"""

from __future__ import annotations

from typing import Iterable, Iterator, Optional


def _norm(key: str) -> str:
    return key.lower()


class Headers:
    __slots__ = ("_pairs",)

    def __init__(self, data=None):
        self._pairs: list[list[str]] = []
        if data is None:
            return
        if isinstance(data, Headers):
            self._pairs = [pair[:] for pair in data._pairs]
        elif isinstance(data, dict):
            for k, v in data.items():
                if isinstance(v, (list, tuple)):
                    for item in v:
                        self.add(k, item)
                else:
                    self.add(k, v)
        else:  # iterable of pairs
            for k, v in data:
                self.add(k, v)

    # -- construction helpers -------------------------------------------------
    def add(self, key: str, value) -> None:
        """Append a ``key: value`` pair, keeping any existing duplicates."""
        self._pairs.append([str(key), _stringify(value)])

    def set(self, key: str, value) -> None:
        """Replace every occurrence of *key* with a single pair."""
        self.remove(key)
        self.add(key, value)

    def remove(self, key: str) -> None:
        nk = _norm(key)
        self._pairs = [p for p in self._pairs if _norm(p[0]) != nk]

    # -- dict-ish access ------------------------------------------------------
    def get(self, key: str, default=None):
        """All values for *key* joined by ", " (HTTP list semantics)."""
        vals = self.get_all(key)
        if not vals:
            return default
        return ", ".join(vals)

    def get_all(self, key: str) -> list[str]:
        nk = _norm(key)
        return [p[1] for p in self._pairs if _norm(p[0]) == nk]

    def get_one(self, key: str, index: int = 0, default=None):
        vals = self.get_all(key)
        if index < len(vals):
            return vals[index]
        return default

    def pop(self, key: str, default=None):
        nk = _norm(key)
        for i, p in enumerate(self._pairs):
            if _norm(p[0]) == nk:
                return self._pairs.pop(i)[1]
        return default

    def __getitem__(self, key: str):
        vals = self.get_all(key)
        if not vals:
            raise KeyError(key)
        return ", ".join(vals)

    def __setitem__(self, key: str, value):
        self.set(key, value)

    def __delitem__(self, key: str):
        if key not in self:
            raise KeyError(key)
        self.remove(key)

    def __contains__(self, key: str) -> bool:
        nk = _norm(key)
        return any(_norm(p[0]) == nk for p in self._pairs)

    # -- iteration ------------------------------------------------------------
    def __iter__(self) -> Iterator[str]:
        for k, _ in self._pairs:
            yield k

    def items(self) -> Iterator[tuple[str, str]]:
        for k, v in self._pairs:
            yield k, v

    def keys(self) -> list[str]:
        return [k for k, _ in self._pairs]

    def values(self) -> list[str]:
        return [v for _, v in self._pairs]

    def __len__(self) -> int:
        return len(self._pairs)

    # -- misc -----------------------------------------------------------------
    def copy(self) -> "Headers":
        return Headers(self)

    def to_bytes(self) -> bytes:
        return b"".join(f"{k}: {v}\r\n".encode("latin-1", "surrogateescape")
                         for k, v in self._pairs)

    def __repr__(self) -> str:
        return "".join(f"{k}: {v}\n" for k, v in self._pairs)


def _stringify(value) -> str:
    if isinstance(value, bytes):
        return value.decode("latin-1", "surrogateescape")
    return str(value)
