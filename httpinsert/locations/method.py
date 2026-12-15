from .base import Location
from ..insertion import InsertionPoint


class Method(Location):
    name = "method"

    def find(self, request):
        return [InsertionPoint(self, "method", request.method, request.method, default=False)]

    def apply(self, request, ip, value, encode=True):
        request.method = value
        return request, request.method
