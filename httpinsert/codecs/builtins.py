"""Built-in reversible codecs.

Every codec is a pair of ``bytes -> bytes`` functions registered under a name.
They are the primitives the tag engine composes (Hackvertor-style).

The SAML redirect binding, for example, is ``base64(deflate(xml))`` — which is
just the ``deflate`` and ``base64`` codecs chained together.
"""

from __future__ import annotations

import base64 as _b64
import binascii
import gzip as _gzip
import html as _html
import zlib
from urllib.parse import quote, quote_plus, unquote_to_bytes, unquote_plus

from .registry import register


def _b(data) -> bytes:
    if isinstance(data, str):
        return data.encode("utf-8", "surrogateescape")
    return bytes(data)


# --- base64 -----------------------------------------------------------------
def _pad(data: bytes) -> bytes:
    return data + b"=" * (-len(data) % 4)


register(
    "base64",
    encode=lambda d: _b64.b64encode(_b(d)),
    decode=lambda d: _b64.b64decode(_pad(_b(d))),
)
register(
    "base64url",
    encode=lambda d: _b64.urlsafe_b64encode(_b(d)),
    decode=lambda d: _b64.urlsafe_b64decode(_pad(_b(d))),
)
register(
    "base64_nopad",
    encode=lambda d: _b64.b64encode(_b(d)).rstrip(b"="),
    decode=lambda d: _b64.b64decode(_pad(_b(d))),
)

# --- url --------------------------------------------------------------------
register(
    "url",
    encode=lambda d: quote(_b(d), safe=b"").encode(),
    decode=lambda d: unquote_to_bytes(_b(d)),
)
register(
    "url_plus",
    encode=lambda d: quote_plus(_b(d), safe=b"").encode(),
    decode=lambda d: _b(unquote_plus(_b(d).decode("latin-1"))),
)
register(
    "url_all",  # percent-encode every single byte
    encode=lambda d: b"".join(b"%%%02X" % c for c in _b(d)),
    decode=lambda d: unquote_to_bytes(_b(d)),
)

# --- compression ------------------------------------------------------------
def _deflate(d, level=9):
    c = zlib.compressobj(level, zlib.DEFLATED, -15)
    return c.compress(_b(d)) + c.flush()


register(
    "deflate",  # raw DEFLATE, no zlib header (SAML redirect binding)
    encode=_deflate,
    decode=lambda d: zlib.decompress(_b(d), -15),
)
register(
    "zlib",
    encode=lambda d: zlib.compress(_b(d)),
    decode=lambda d: zlib.decompress(_b(d)),
)
register(
    "gzip",
    encode=lambda d: _gzip.compress(_b(d)),
    decode=lambda d: _gzip.decompress(_b(d)),
)

# --- hex / text -------------------------------------------------------------
register(
    "hex",
    encode=lambda d: binascii.hexlify(_b(d)),
    decode=lambda d: binascii.unhexlify(_b(d.replace(" ", "") if isinstance(d, str) else _b(d))),
)
register(
    "html",
    encode=lambda d: _html.escape(_b(d).decode("utf-8", "surrogateescape")).encode(),
    decode=lambda d: _html.unescape(_b(d).decode("utf-8", "surrogateescape")).encode(),
)
register(
    "html_all",  # numeric entity for every char
    encode=lambda d: "".join(f"&#{ord(c)};" for c in _b(d).decode("utf-8", "surrogateescape")).encode(),
    decode=lambda d: _html.unescape(_b(d).decode("utf-8", "surrogateescape")).encode(),
)
register(
    "upper",
    encode=lambda d: _b(d).upper(),
    decode=lambda d: _b(d),
)
register(
    "lower",
    encode=lambda d: _b(d).lower(),
    decode=lambda d: _b(d),
)
