"""Codec registry + chains.

A *codec* is a named, reversible ``bytes -> bytes`` transform. A *chain* is an
ordered, outer-to-inner list of codecs: ``CodecChain(["base64", "deflate"])``
means the on-the-wire value is ``base64(deflate(inner))``.

    chain.decode(outer)  # base64-decode, then inflate  -> inner
    chain.encode(inner)  # deflate, then base64-encode  -> outer

Register your own with :func:`register` or the :func:`codec` decorator.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable, Union

EncodeFn = Callable[[bytes], bytes]
DecodeFn = Callable[[bytes], bytes]


@dataclass(frozen=True)
class Codec:
    name: str
    encode: EncodeFn
    decode: DecodeFn


_REGISTRY: dict[str, Codec] = {}


def register(name: str, encode: EncodeFn, decode: DecodeFn) -> Codec:
    c = Codec(name, encode, decode)
    _REGISTRY[name] = c
    return c


def codec(name: str, decode: DecodeFn):
    """Decorator form: ``@codec("rot13", decode=...)`` over the encode fn."""
    def wrap(encode: EncodeFn) -> Codec:
        return register(name, encode, decode)
    return wrap


def get(name: str) -> Codec:
    try:
        return _REGISTRY[name]
    except KeyError:
        raise KeyError(f"unknown codec {name!r}; known: {', '.join(sorted(_REGISTRY))}")


def available() -> list[str]:
    return sorted(_REGISTRY)


def _to_bytes(data) -> bytes:
    if isinstance(data, bytes):
        return data
    if isinstance(data, str):
        return data.encode("utf-8", "surrogateescape")
    return bytes(data)


class CodecChain:
    """An ordered outer->inner sequence of codecs."""

    def __init__(self, codecs: Iterable[Union[str, Codec]] = ()):
        self.codecs: list[Codec] = [c if isinstance(c, Codec) else get(c) for c in codecs]

    @classmethod
    def parse(cls, spec: Union[str, Iterable, "CodecChain", None]) -> "CodecChain":
        if spec is None:
            return cls()
        if isinstance(spec, CodecChain):
            return spec
        if isinstance(spec, str):
            spec = [s.strip() for s in spec.split(",") if s.strip()]
        return cls(spec)

    def encode(self, data) -> bytes:
        out = _to_bytes(data)
        for c in reversed(self.codecs):  # inner -> outer
            out = _to_bytes(c.encode(out))
        return out

    def decode(self, data) -> bytes:
        out = _to_bytes(data)
        for c in self.codecs:  # outer -> inner
            out = _to_bytes(c.decode(out))
        return out

    def __bool__(self) -> bool:
        return bool(self.codecs)

    def __repr__(self) -> str:
        return f"CodecChain([{', '.join(c.name for c in self.codecs)}])"
