"""Built-in locations and default registry wiring."""

from .base import Location
from .method import Method
from .version import Version
from .path import Path
from .query import Query
from .headers import Headers
from .cookies import Cookies
from .body import Body
from .manual import Manual
from .sni import SNI

from ..registry import DEFAULT


def install_defaults(registry=DEFAULT):
    """Register the standard set of locations (in request order)."""
    for loc in (Method(), Path(), Query(), Headers(), Cookies(), Body(),
                Version(), SNI(), Manual()):
        registry.register(loc)
    return registry


install_defaults()

__all__ = ["Location", "Method", "Version", "Path", "Query", "Headers",
           "Cookies", "Body", "SNI", "Manual", "install_defaults"]
