"""Hackvertor-style tag language for composing codecs by hand.

Wrap any text in ``<@codec>...<@/codec>`` tags; nest them freely. Tags evaluate
inside-out, so a SAML redirect value is just::

    <@base64><@deflate><?xml ... ?><@/deflate><@/base64>

Prefix a tag with ``d_`` to run the codec's *decode* direction instead, e.g.
``<@d_base64>...<@/d_base64>`` to decode an existing blob so you can edit it.

This is deliberately manual (like Hackvertor): you rebuild the encoded section
yourself. Auto-detect/round-trip can layer on top later.
"""

from __future__ import annotations

import re

from . import registry

_OPEN = re.compile(r"<@(/?)([a-zA-Z0-9_]+)(?:\(([^)]*)\))?>")


def _to_str(data) -> str:
    if isinstance(data, bytes):
        return data.decode("utf-8", "surrogateescape")
    return str(data)


def _apply(name: str, text: str) -> bytes:
    decode = False
    if name.startswith("d_"):
        decode = True
        name = name[2:]
    c = registry.get(name)
    fn = c.decode if decode else c.encode
    return fn(text.encode("utf-8", "surrogateescape"))


def convert(text: str) -> str:
    """Evaluate every tag in *text*, inside-out, returning the result."""
    if "<@" not in text:
        return text
    tokens = list(_tokenize(text))
    value, _ = _eval(tokens, 0, None)
    return value


# -- tiny recursive-descent evaluator ----------------------------------------
def _tokenize(text: str):
    pos = 0
    for m in _OPEN.finditer(text):
        if m.start() > pos:
            yield ("text", text[pos:m.start()])
        closing = m.group(1) == "/"
        yield ("close" if closing else "open", m.group(2))
        pos = m.end()
    if pos < len(text):
        yield ("text", text[pos:])


def _eval(tokens, i, expect):
    """Evaluate tokens until the closing tag *expect* (or end). Returns (str, i)."""
    out: list[str] = []
    while i < len(tokens):
        kind, val = tokens[i]
        if kind == "text":
            out.append(val)
            i += 1
        elif kind == "open":
            inner, i = _eval(tokens, i + 1, val)
            out.append(_to_str(_apply(val, inner)))
        elif kind == "close":
            if expect is not None and val == expect:
                return "".join(out), i + 1
            # stray/mismatched close tag: keep it literal
            out.append(f"<@/{val}>")
            i += 1
        else:  # pragma: no cover
            i += 1
    return "".join(out), i
