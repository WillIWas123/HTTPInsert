"""Lossless editing of URL-encoded fields, addressed before edits occur."""
from urllib.parse import quote, quote_from_bytes, unquote_plus


def encode(value, enabled=True):
    if isinstance(value, bytes):
        return quote_from_bytes(value, safe="") if enabled else value.decode("utf-8", "surrogateescape")
    value = str(value)
    return quote(value, safe="", errors="surrogateescape") if enabled else value


class Fields:
    def __init__(self, raw):
        self.parts = [list(part.partition("=")) for part in raw.split("&")] if raw else []

    def values(self):
        for index, (key, sep, value) in enumerate(self.parts):
            if key or sep or value:
                yield index, unquote_plus(key, errors="surrogateescape"), unquote_plus(value, errors="surrogateescape")

    def edit(self, index, value, *, key=False, encoding=True):
        name, sep, old = self.parts[index]
        value = encode(value, encoding)
        self.parts[index] = [value, sep, old] if key else [name, "=", value]

    def append(self, key, value, encoding=True):
        self.parts.append([encode(key, encoding), "=", encode(value, encoding)])

    def render(self):
        return "&".join("".join(part) for part in self.parts)
