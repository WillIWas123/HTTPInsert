"""Location registries.

Unlike the old global-list-of-locations, a :class:`LocationRegistry` is an
ordinary object you can create, copy, and pass around — so different scanners
can use different insertion strategies without stepping on each other. A shared
:data:`DEFAULT` registry is provided for convenience and is what the top-level
:func:`find_insertion_points` uses when you don't pass one.
"""

from __future__ import annotations

from typing import Iterable, Optional

_FILTERS = ("location", "location_key", "key", "value", "index",
            "new_param", "key_param", "default", "full")


class LocationRegistry:
    def __init__(self, locations: Iterable = ()):
        self.locations = list(locations)

    def register(self, location) -> "LocationRegistry":
        for existing in self.locations:
            if existing.__class__ is location.__class__:
                return self  # avoid duplicates
        self.locations.append(location)
        return self

    def unregister(self, name_or_location) -> "LocationRegistry":
        self.locations = [l for l in self.locations if l != name_or_location]
        return self

    def copy(self) -> "LocationRegistry":
        return LocationRegistry(self.locations)

    def find(self, request, **filters):
        return find_insertion_points(request, registry=self, **filters)


DEFAULT = LocationRegistry()


def find_insertion_points(request, registry: Optional[LocationRegistry] = None,
                          location=None, location_key=None, key=None, value=None,
                          index=None, new_param=None, key_param=None, default=None,
                          full=None):
    """Collect insertion points from *registry*, filtered by any given criteria."""
    registry = registry or DEFAULT
    wanted = {name: val for name, val in (
        ("location", location), ("location_key", location_key), ("key", key),
        ("value", value), ("index", index), ("new_param", new_param),
        ("key_param", key_param), ("default", default), ("full", full),
    ) if val is not None}

    results = []
    for loc in registry.locations:
        if location is not None and loc != location:
            continue
        for ip in loc.find(request):
            if _matches(ip, wanted):
                results.append(ip)
    return results


def _matches(ip, wanted) -> bool:
    for attr, expected in wanted.items():
        if attr == "location":
            if ip.location != expected:
                return False
        elif getattr(ip, attr) != expected:
            return False
    return True
