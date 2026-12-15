"""Insertion points and the act of inserting.

* :class:`InsertionPoint` — an *addressable* spot in a request (a query value, a
  duplicate header, an XML attribute, a whole body...). It knows how to render
  itself via its owning :class:`~httpinsert.locations.base.Location`.
* :class:`Insertion` — an insertion point bound to a concrete payload, ready to
  be applied and/or sent.
* :func:`apply_insertions` — apply many insertions to one request copy, which is
  how you add several new params or fuzz multiple spots at once (pitchfork /
  battering-ram style multi-point fuzzing).
"""

from __future__ import annotations

from typing import Optional, Union

from .codecs import CodecChain
from .formatter import format_payload
from ._section import unpack


class InsertionPoint:
    def __init__(self, location, location_key, key, value, *, index=0,
                 new_param=False, key_param=False, default=True, full=False,
                 codec=None, parser=None, locator=None, meta=None):
        self.location = location
        self.location_key = location_key
        self.key = key
        self.value = value
        self.index = index
        self.new_param = new_param      # a brand-new param vs. modifying an existing one
        self.key_param = key_param      # fuzz the name/key rather than the value
        self.default = default          # part of the "default" set (excludes keys, new params, ...)
        self.full = full                # replace the entire section at once
        self.codec = CodecChain.parse(codec)   # section-level encoding applied on insert
        self.parser = parser            # content parser (body/nested), if any
        self.locator = locator          # opaque locator for that parser
        self.meta = meta or {}
        # Legacy slot: locations written against the old contract set this, and
        # Insertion reads it back. Built-in locations return the section from
        # apply() instead — insertion points are shared across threads, so this
        # attribute cannot hold per-request state safely.
        self.full_section = None

    def insert(self, payload, request=None, *, format=False, encode=True) -> "Insertion":
        return Insertion(self, payload, request, format=format, encode=encode)

    def with_codec(self, spec) -> "InsertionPoint":
        """Return a copy of this point with a section-level codec chain attached."""
        clone = InsertionPoint(
            self.location, self.location_key, self.key, self.value, index=self.index,
            new_param=self.new_param, key_param=self.key_param, default=self.default,
            full=self.full, codec=spec, parser=self.parser, locator=self.locator,
            meta=dict(self.meta))
        return clone

    def __repr__(self) -> str:
        bits = [f"location={self.location}", f"location_key={self.location_key}",
                f"key={self.key!r}"]
        if self.value:
            bits.append(f"value={self.value!r}")
        if self.index:
            bits.append(f"index={self.index}")
        for flag in ("new_param", "key_param", "full"):
            if getattr(self, flag):
                bits.append(f"{flag}=True")
        if not self.default:
            bits.append("default=False")
        if self.codec:
            bits.append(f"codec={self.codec}")
        return f"<InsertionPoint {' '.join(bits)}>"


class Insertion:
    def __init__(self, insertion_point: InsertionPoint, payload, request=None, *,
                 format=False, encode=True):
        self.insertion_point = insertion_point
        self.encode = encode
        self._format = format
        self.raw_payload = payload
        self.payload = self._prepare(payload)
        # Bind the base request by reference, not by copy. Applying an insertion
        # always runs against the fresh copy apply_insertions() makes, so this
        # reference is only ever read as a base to copy from — never mutated.
        # Copying here instead would mean N wasted copies to fuzz N points in
        # one request (one per insertion, plus the one apply_insertions makes).
        self.request = request
        self.full_section = None

    def _prepare(self, payload):
        if not self._format:
            return payload
        # {old} expands to the value present at this point before the payload
        # replaced it (empty for a brand-new param). Lets a wordlist stay
        # endpoint-agnostic, e.g. "{old}' OR 1=1-- -".
        old = self.insertion_point.value or ""
        if isinstance(payload, tuple):
            return tuple(format_payload(p, old=old) if isinstance(p, str) else p for p in payload)
        if isinstance(payload, str):
            return format_payload(payload, old=old)
        return payload

    def _value(self):
        """The value handed to the location, after any section-level codec."""
        payload = self.payload
        chain = self.insertion_point.codec
        if not chain:
            return payload
        if isinstance(payload, tuple):
            k, v = payload
            return (k, _coerce(chain.encode(v)))
        return _coerce(chain.encode(payload))

    @property
    def reflection_payloads(self):
        """Input values before/after the section codec, for response comparison.

        Location-level URL escaping is intentionally left to the comparison
        library. Tuple insertions expose both the name and value.
        """
        values = []
        for payload in (self.payload, self._value()):
            for value in payload if isinstance(payload, tuple) else (payload,):
                if value is not None:
                    value = value if isinstance(value, (str, bytes)) else str(value)
                    if value not in values:
                        values.append(value)
        return values

    def apply_to(self, request):
        ip = self.insertion_point
        request, section = unpack(
            ip.location.apply(request, ip, self._value(), encode=self.encode), ip)
        self.full_section = section
        return request

    def send(self, **kwargs):
        base = self.request or self.insertion_point.meta.get("request")
        if base is None:
            raise ValueError("Insertion has no request bound; pass request= to .insert()")
        return base.send(insertions=[self], **kwargs)


def apply_insertions(request, insertions):
    """Apply a list of insertions to a single copy of *request*.

    Insertions belonging to the same location are handed to that location
    together (``Location.apply_many``), because some locations — FUZZ markers,
    say — can only address every point correctly when they see the whole set at
    once. Groups run in the order their location first appears; insertions
    within a group keep their relative order.
    """
    req = request.copy()
    for location, group in _group_by_location(insertions or ()):
        items = [(ins.insertion_point, ins._value(), ins.encode) for ins in group]
        req, sections = location.apply_many(req, items)
        for ins, section in zip(group, sections):
            ins.full_section = section
    return req


def _group_by_location(insertions):
    """[(location, [insertion, ...]), ...] in order of each location's first use."""
    order = []
    groups = {}
    for ins in insertions:
        location = ins.insertion_point.location
        key = id(location)
        if key not in groups:
            groups[key] = (location, [])
            order.append(key)
        groups[key][1].append(ins)
    return [groups[key] for key in order]


def _coerce(value) -> str:
    if isinstance(value, bytes):
        return value.decode("latin-1", "surrogateescape")
    return value
