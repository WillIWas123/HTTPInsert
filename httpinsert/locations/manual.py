"""Manual insertion via ``FUZZ`` markers (like ffuf/wfuzz).

Drop the marker anywhere in a request — method, URL, SNI, a header name or
value, or the body — and each occurrence becomes its own insertion point.
Discovery does NOT mutate the request (the original did), so finding points is
side-effect free and repeatable.

Two guarantees on every applied request:

* All markers in a field are substituted in a single pass over the *original*
  text. Replacing them one at a time would shift the positions of the markers
  still to come, so a second insertion into the same field would silently miss
  — which is exactly what multi-point fuzzing (pitchfork, cluster bomb) does.
* A marker with no payload this request is *removed*, not left on the wire. In
  sniper mode you fuzz one point per request, so every other marker — in this
  field and in every other field — is an unfilled placeholder that must not be
  sent literally. ``apply_many`` therefore sweeps the whole request, not only
  the fields it inserted into.

Because substitution is one pass over the original text, a payload that itself
contains the marker is inert — it is never re-scanned and so never stripped.
"""

from __future__ import annotations

from .base import Location
from ..insertion import InsertionPoint

MARKER = "FUZZ"

_STRIP = ""  # a marker with no payload this request is removed, not kept


def _substitute(text, marker, replacements):
    """Rewrite *text*, replacing the *n*-th ``marker`` with ``replacements[n]``.

    Occurrences are numbered in the original text and all substitutions happen
    in one pass. An occurrence with no entry in *replacements* is dropped (its
    marker removed), so unfilled placeholders never reach the wire.
    """
    parts = text.split(marker)
    out = [parts[0]]
    for occ, part in enumerate(parts[1:]):
        value = replacements.get(occ, _STRIP)
        out.append(value if isinstance(value, str) else _text(value))
        out.append(part)
    return "".join(out)


def _text(value):
    if isinstance(value, bytes):
        return value.decode("latin-1", "surrogateescape")
    return str(value)


class Manual(Location):
    name = "manual"

    def __init__(self, marker: str = MARKER):
        self.marker = marker

    def find(self, request):
        points = []
        m = self.marker
        ordinal = 0

        def add(field, occ, **meta):
            nonlocal ordinal
            points.append(InsertionPoint(self, meta.pop("location_key", field),
                                         str(ordinal), "", index=ordinal, default=False,
                                         meta={"field": field, "occ": occ, **meta}))
            ordinal += 1

        for occ in range(request.method.count(m)):
            add("method", occ, location_key="method")

        for occ in range(request.url.count(m)):
            add("url", occ, location_key="url")

        sni = getattr(request, "sni", None)
        if sni:
            for occ in range(sni.count(m)):
                add("sni", occ, location_key="sni")

        for pair_idx, (key, value) in enumerate(request.headers.items()):
            for occ in range(key.count(m)):
                add("header-key", occ, location_key="header", pair=pair_idx)
            for occ in range(value.count(m)):
                add("header-value", occ, location_key="header", pair=pair_idx)

        if request.body:
            body_text = request.body.decode("latin-1", "surrogateescape")
            for occ in range(body_text.count(m)):
                add("body", occ, location_key="body")

        return points

    def apply(self, request, ip, value, encode=True):
        request, sections = self.apply_many(request, [(ip, value, encode)])
        return request, sections[0]

    def apply_many(self, request, items):
        """Fill the markers named by *items* and remove every other marker.

        Occurrence numbers are collected per field before anything is rewritten,
        so a field is substituted in one pass regardless of how many of its
        markers are being filled. Then *every* field of the request is swept —
        not just the ones with payloads — because an unfilled marker anywhere is
        a placeholder that must not be sent (sniper mode fills one per request).
        """
        m = self.marker
        filled = {}          # field -> {occurrence: payload}
        header_filled = {}   # (pair, "header-key"|"header-value") -> {occ: payload}
        for ip, value, _encode in items:
            field = ip.meta.get("field")
            occ = ip.meta.get("occ", 0)
            if field in ("header-key", "header-value"):
                header_filled.setdefault((ip.meta.get("pair"), field), {})[occ] = value
            else:
                filled.setdefault(field, {})[occ] = value

        if m in request.method:
            request.method = _substitute(request.method, m, filled.get("method", {}))
        if m in request.url:
            request.url = _substitute(request.url, m, filled.get("url", {}))
        if request.sni and m in request.sni:
            request.sni = _substitute(request.sni, m, filled.get("sni", {}))

        if any(m in k or m in v for k, v in request.headers.items()):
            from ..headers import Headers as HeaderStore
            rebuilt = HeaderStore()
            for i, (k, v) in enumerate(request.headers.items()):
                if m in k:
                    k = _substitute(k, m, header_filled.get((i, "header-key"), {}))
                if m in v:
                    v = _substitute(v, m, header_filled.get((i, "header-value"), {}))
                rebuilt.add(k, v)
            request.headers = rebuilt

        if request.body:
            body_text = request.body.decode("latin-1", "surrogateescape")
            if m in body_text:
                request.body = _substitute(body_text, m, filled.get("body", {})).encode(
                    "latin-1", "surrogateescape")

        sections = [self._section(request, ip.meta.get("field")) for ip, _v, _e in items]
        return request, sections

    def _section(self, request, field):
        if field == "method":
            return request.method
        if field == "url":
            return request.url
        if field == "sni":
            return request.sni
        if field in ("header-key", "header-value"):
            return request.headers
        if field == "body":
            return request.body
        return None
