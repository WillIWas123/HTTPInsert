from .base import Location
from ..insertion import InsertionPoint


class Version(Location):
    name = "version"

    def find(self, request):
        return [InsertionPoint(self, "version", request.version, request.version, default=False)]

    def apply(self, request, ip, value, encode=True):
        if "HTTP" not in value:
            value = f"HTTP/{value}"
        request.version = value
        return request, request.version
