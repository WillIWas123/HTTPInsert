"""TLS SNI as an insertion point.

The SNI is sent in the ClientHello, not in the request, so it is only honoured
by a transport that knows how to force it — :class:`RequestsTransport` does
(it remounts the HTTPS adapter when the value changes). Fuzzing it lets you
reach virtual hosts the URL host would never route you to.
"""

from __future__ import annotations

from .base import Location
from ..insertion import InsertionPoint


class SNI(Location):
    name = "sni"

    def find(self, request):
        value = getattr(request, "sni", None) or request.host or ""
        return [InsertionPoint(self, "sni", value, value, default=False)]

    def apply(self, request, ip, value, encode=True):
        request.sni = value if isinstance(value, str) else _text(value)
        return request, request.sni


def _text(value):
    if isinstance(value, bytes):
        return value.decode("latin-1", "surrogateescape")
    return str(value)
