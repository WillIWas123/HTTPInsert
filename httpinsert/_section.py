"""Shared helper for the ``apply`` return contract.

Its own module so :mod:`httpinsert.insertion` and
:mod:`httpinsert.locations.base` can both use it without an import cycle.
"""

from __future__ import annotations


def unpack(result, insertion_point):
    """Normalise a location's ``apply`` result to ``(request, full_section)``.

    The contract is to return both. A third-party location written against the
    old contract returns just the request and sets
    ``insertion_point.full_section``; read that back so it keeps working (it
    stays racy under threads — return the section instead to fix that).
    """
    if isinstance(result, tuple):
        return result
    return result, getattr(insertion_point, "full_section", None)
