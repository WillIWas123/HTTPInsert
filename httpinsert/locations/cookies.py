from urllib.parse import quote

from .base import Location
from ..insertion import InsertionPoint


class Cookies(Location):
    name = "cookies"

    def find(self, request):
        points = []
        counts = {}
        for key, value in request.cookie_pairs():
            counts[key] = counts.get(key, -1) + 1
            idx = counts[key]
            points.append(InsertionPoint(self, "cookie", key, value, index=idx,
                                         key_param=True, default=False))
            points.append(InsertionPoint(self, "cookie", key, value, index=idx))
        points.append(InsertionPoint(self, "cookie", "", "1", new_param=True, default=False))
        return points

    def apply(self, request, ip, value, encode=True):
        pairs = request.cookie_pairs()

        if ip.new_param:
            if isinstance(value, tuple):
                pairs.append((_enc(value[0], encode), _enc(value[1], encode)))
            else:
                pairs.append((_enc(value, encode), ip.value))
        else:
            counts = {}
            out = []
            for key, val in pairs:
                counts[key] = counts.get(key, -1) + 1
                if key == ip.key and counts[key] == ip.index:
                    if ip.key_param:
                        out.append((_enc(value, encode), val))
                    else:
                        out.append((key, _enc(value, encode)))
                else:
                    out.append((key, val))
            pairs = out

        cookie_str = "; ".join(f"{k}={v}" for k, v in pairs)
        request.headers.set("Cookie", cookie_str)
        return request, cookie_str


_COOKIE_SAFE = "".join(
    c for c in (chr(i) for i in range(0x21, 0x7F))
    if c not in '";=\\ '
)


def _enc(value, encode):
    if not encode:
        return value
    if isinstance(value, bytes):
        value = value.decode("latin-1", "surrogateescape")
    return quote(value, safe=_COOKIE_SAFE)
