"""Structured-body parsers.

Each parser turns a body (bytes) into a flat list of :class:`Node` addresses and
knows how to write a new value/key back, or append a new field — all returning
fresh bytes. They're used by the body location, and are equally handy on their
own when you're rebuilding an encoded blob (decode -> edit -> re-encode).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Node:
    path: str                 # human-readable address, shown on the insertion point
    value: str                # current value (text)
    locator: Any              # opaque, parser-specific handle for set/set_key
    key_param: bool = True    # can the name/key/tag itself be fuzzed?
    kind: str = "value"       # value | key | text | attr | tag | element
    meta: dict = field(default_factory=dict)


class ContentParser(ABC):
    #: identifies the produced insertion points, e.g. ``body-json``
    location_key: str = "body"

    def apply_many(self, data, operations):
        # Apply values before renaming their locators.
        for operation, locator, value, encode in sorted(operations, key=lambda op: op[0] == "key"):
            if operation == "add":
                data = self.add(data, *value, encode=encode)
            else:
                method = self.set_key if operation == "key" else self.set_value
                data = method(data, locator, value, encode=encode)
        return data

    @abstractmethod
    def find(self, data: bytes) -> list[Node]:
        ...

    @abstractmethod
    def set_value(self, data: bytes, locator, value, encode: bool = True) -> bytes:
        ...

    def set_key(self, data: bytes, locator, key, encode: bool = True) -> bytes:
        raise NotImplementedError(f"{self.location_key} cannot rename keys")

    def add(self, data: bytes, key, value, encode: bool = True) -> bytes:
        raise NotImplementedError(f"{self.location_key} cannot add new params")
