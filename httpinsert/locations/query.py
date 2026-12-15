from urllib.parse import urlsplit, urlunsplit
from .base import Location
from ..insertion import InsertionPoint
from .._params import Fields


class Query(Location):
    name = "query"

    def find(self, request):
        points, counts = [], {}
        for position, key, value in Fields(urlsplit(request.url).query).values():
            index = counts.get(key, 0)
            counts[key] = index + 1
            for key_param in (True, False):
                points.append(InsertionPoint(
                    self, "query", key, value, index=index, locator=position,
                    key_param=key_param, default=not key_param))
        points.append(InsertionPoint(self, "query", "", "1", new_param=True, default=False))
        return points

    def apply(self, request, ip, value, encode=True):
        request, sections = self.apply_many(request, [(ip, value, encode)])
        return request, sections[0]

    def apply_many(self, request, items):
        parts = urlsplit(request.url)
        fields = Fields(parts.query)
        if any(ip.full for ip, _, _ in items):
            if len(items) != 1:
                raise ValueError("A full query replacement cannot be combined with field edits")
            query = str(items[0][1])
        else:
            addresses, counts = {}, {}
            for pos, key, _ in fields.values():
                index = counts.get(key, 0)
                counts[key] = index + 1
                addresses[key, index] = pos
            for ip, value, encoding in items:
                if ip.new_param:
                    key, value = value if isinstance(value, tuple) else (value, ip.value)
                    fields.append(key, value, encoding)
                else:
                    position = ip.locator if ip.locator is not None else addresses[ip.key, ip.index]
                    fields.edit(position, value, key=ip.key_param, encoding=encoding)
            query = fields.render()
        request.url = urlunsplit(parts._replace(query=query))
        return request, [request.url] * len(items)
