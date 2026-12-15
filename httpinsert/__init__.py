"""HTTPInsert — find insertion points in HTTP requests and inject payloads.

Quick start::

    from httpinsert import raw_request, find_insertion_points

    req = raw_request("https", b\"\"\"GET /search?q=hi HTTP/1.1
    Host: example.com
    \"\"\")

    for ip in find_insertion_points(req, location="query", default=True):
        ins = ip.insert("payload", req)
        resp = req.send(insertions=[ins])
        print(ip, resp)

See the README for headers with duplicate keys, JSON/XML bodies, adding several
new params at once, the ``FUZZ`` marker workflow, and the Hackvertor-style codec
tags for SAML and other encoded sections.
"""

from .headers import Headers
from .request import (Request, raw_request, requests_request, manual_request,
                      set_default_transport)
from .transport import Transport, RequestsTransport, Response
from .insertion import InsertionPoint, Insertion, apply_insertions
from .registry import LocationRegistry, find_insertion_points, DEFAULT
from .formatter import PayloadFormatter, format_payload
from . import codecs
from .codecs import CodecChain, convert as convert_tags
from . import locations  # registers the default locations
from .locations import Location, install_defaults

__version__ = "5.0.0"

__all__ = [
    "Headers",
    "Request", "raw_request", "requests_request", "manual_request",
    "set_default_transport",
    "Transport", "RequestsTransport", "Response",
    "InsertionPoint", "Insertion", "apply_insertions",
    "LocationRegistry", "find_insertion_points", "DEFAULT",
    "PayloadFormatter", "format_payload",
    "codecs", "CodecChain", "convert_tags",
    "Location", "locations", "install_defaults",
    "__version__",
]
