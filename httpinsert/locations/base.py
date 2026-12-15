"""Location base class.

A *location* is a strategy for two things: finding insertion points in a request
and applying a value to one of them. Locations are plain objects — instantiate
one and hand it to a :class:`~httpinsert.registry.LocationRegistry`. Subclass to
add your own (see the README's custom-location example).

``apply`` returns ``(request, full_section)`` — the rebuilt section travels back
with the request instead of being stashed on the insertion point. Insertion
points are shared between threads (a scanner reuses one point for a whole run),
so writing per-request state onto them is a data race; returning it makes that
impossible by construction.

``apply_many`` applies several insertions that belong to this location in one
go. The default implementation just loops over ``apply``, which is right for
locations whose points are independent. Override it when applying one point
changes how the others must be addressed — see :class:`~httpinsert.locations.manual.Manual`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from .._section import unpack


class Location(ABC):
    #: short, stable identifier used for filtering (``location="query"``)
    name: str = ""

    @abstractmethod
    def find(self, request) -> list:
        """Return the insertion points this location sees in *request*."""

    @abstractmethod
    def apply(self, request, insertion_point, value, encode=True):
        """Apply *value* at *insertion_point*; return ``(request, full_section)``.

        *request* may be mutated. ``full_section`` is the rebuilt section (the
        new URL, header store, body...) used for reporting.
        """

    def apply_many(self, request, items):
        """Apply several ``(insertion_point, value, encode)`` *items* at once.

        Returns ``(request, sections)`` with one section per item, in order.
        """
        sections = []
        for ip, value, encode in items:
            request, section = unpack(self.apply(request, ip, value, encode=encode), ip)
            sections.append(section)
        return request, sections

    def __eq__(self, other) -> bool:
        if isinstance(other, str):
            return self.name == other or self.__class__.__name__ == other
        return self is other

    def __hash__(self):
        return id(self)

    def __repr__(self) -> str:
        return self.name or self.__class__.__name__
