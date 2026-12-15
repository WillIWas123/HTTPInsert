from urllib.parse import quote

from .base import Location
from ..insertion import InsertionPoint
from ..headers import Headers as HeaderStore


class Headers(Location):
    name = "headers"

    def find(self, request):
        points = []
        counts = {}
        for position, (key, value) in enumerate(request.headers.items()):
            lk = key.lower()
            counts[lk] = counts.get(lk, -1) + 1
            idx = counts[lk]
            if lk == "cookie":
                continue  # handled by the Cookies location
            points.append(InsertionPoint(self, "header", key, value, index=idx, locator=position,
                                         key_param=True, default=False))
            points.append(InsertionPoint(self, "header", key, value, index=idx, locator=position))
        points.append(InsertionPoint(self, "header", "", "1", new_param=True, default=False))
        return points

    def apply(self, request, ip, value, encode=True):
        request, sections = self.apply_many(request, [(ip, value, encode)])
        return request, sections[0]

    def apply_many(self, request, items):
        pairs = [list(pair) for pair in request.headers.items()]
        addresses, counts = {}, {}
        for position, (key, _) in enumerate(pairs):
            name = key.lower()
            index = counts.get(name, 0)
            counts[name] = index + 1
            addresses[name, index] = position
        for ip, value, encode in items:
            if ip.new_param:
                key, val = value if isinstance(value, tuple) else (value, ip.value)
                pairs.append([_enc(key, encode), _enc(val, encode)])
            else:
                position = ip.locator if ip.locator is not None else addresses[ip.key.lower(), ip.index]
                pairs[position][0 if ip.key_param else 1] = _enc(value, encode)
        request.headers = HeaderStore(pairs)
        return request, [request.headers] * len(items)


_HEADER_SAFE = "".join(
    c for c in (chr(i) for i in range(0x21, 0x7F))
    if c not in '";=\\'
)


def _enc(value, encode):
    if not encode:
        return value
    if isinstance(value, bytes):
        value = value.decode("latin-1", "surrogateescape")
    return quote(value, safe=_HEADER_SAFE)
