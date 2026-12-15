from urllib.parse import urlsplit, urlunsplit, quote
from .base import Location
from ..insertion import InsertionPoint


class Path(Location):
    name = "path"

    def find(self, request):
        path = urlsplit(request.url).path or "/"
        segments = path.split("/")
        start = 1 if path.startswith("/") else 0
        return [InsertionPoint(self, "path", str(i - start), segment,
                               locator=i, default=False,
                               new_param=(i == len(segments)-1 and path != "/" and not segment))
                for i, segment in enumerate(segments) if i >= start]

    def apply(self, request, ip, value, encode=True):
        request, sections = self.apply_many(request, [(ip, value, encode)])
        return request, sections[0]

    def apply_many(self, request, items):
        parts = urlsplit(request.url)
        path = parts.path or "/"
        segments = path.split("/")
        for ip, value, encoding in items:
            if isinstance(value, bytes):
                value = value.decode("utf-8", "surrogateescape")
            value = quote(str(value), safe="/", errors="surrogateescape") if encoding else str(value)
            index = ip.locator if ip.locator is not None else int(ip.key) + int(path.startswith("/"))
            segments[index] = value
        request.url = urlunsplit(parts._replace(path="/".join(segments)))
        return request, [request.url] * len(items)
