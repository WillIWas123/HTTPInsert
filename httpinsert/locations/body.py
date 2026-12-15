"""Body location: dispatch on Content-Type to a structured parser.

Produces value/key/new-param insertion points for form, JSON, XML and multipart
bodies (plus a "full body" point for anything, so you can drop in a
hand-rebuilt SAML/XML/JWT blob). Unknown content types get just the full point.
"""

from __future__ import annotations

from .base import Location
from ..insertion import InsertionPoint
from ..content import FormParser, JSONParser, XMLParser, MultipartParser


class Body(Location):
    name = "body"

    def _parser_for(self, request):
        ct = (request.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ct == "application/x-www-form-urlencoded":
            return FormParser()
        if ct == "application/json" or ct.endswith("+json"):
            return JSONParser()
        if ct in ("application/xml", "text/xml") or ct.endswith("+xml"):
            return XMLParser()
        if ct == "multipart/form-data":
            boundary = _boundary(request.headers.get("Content-Type", ""))
            if boundary:
                return MultipartParser(boundary)
        return None

    def find(self, request):
        points = []
        if request.body:
            parser = self._parser_for(request)
            if parser is not None:
                for node in parser.find(request.body):
                    if node.key_param:
                        points.append(InsertionPoint(
                            self, parser.location_key, node.path, node.value,
                            key_param=True, default=False, parser=parser, locator=node.locator,
                            meta={"kind": node.kind}))
                    points.append(InsertionPoint(
                        self, parser.location_key, node.path, node.value,
                        default=node.kind not in ("key", "tag"), parser=parser, locator=node.locator,
                        meta={"kind": node.kind}))
                # a single new-param slot for structured bodies
                if parser.location_key in ("body-form", "body-json", "body-xml"):
                    points.append(InsertionPoint(self, parser.location_key, "", "1",
                                                 new_param=True, default=False, parser=parser))
        # full-body replacement is always available
        points.append(InsertionPoint(self, "body", "full", request.body or b"",
                                     full=True, default=False))
        return points

    def apply(self, request, ip, value, encode=True):
        request, sections = self.apply_many(request, [(ip, value, encode)])
        return request, sections[0]

    def apply_many(self, request, items):
        if any(ip.full for ip, _, _ in items):
            if len(items) != 1:
                raise ValueError("A full body replacement cannot be combined with field edits")
            value = items[0][1]
            request.body = value.encode("utf-8", "surrogateescape") if isinstance(value, str) else value
        elif items:
            operations = []
            for ip, value, encode in items:
                if ip.new_param:
                    value = value if isinstance(value, tuple) else (value, ip.value)
                operations.append(("add" if ip.new_param else "key" if ip.key_param else "value",
                                   ip.locator, value, encode))
            request.body = items[0][0].parser.apply_many(request.body or b"", operations)
        return request, [request.body] * len(items)


def _boundary(content_type: str):
    for part in content_type.split(";"):
        part = part.strip()
        if part.lower().startswith("boundary="):
            return part[len("boundary="):].strip('"')
    return None
