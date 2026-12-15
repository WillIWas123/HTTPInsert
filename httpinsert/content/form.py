"""Form edits preserve every byte outside the fields being edited."""
from .base import ContentParser, Node
from .._params import Fields


class FormParser(ContentParser):
    location_key = "body-form"

    def _fields(self, data):
        return Fields(data.decode("utf-8", "surrogateescape"))

    def find(self, data):
        return [Node(key, value, index) for index, key, value in self._fields(data).values()]

    def apply_many(self, data, operations):
        fields = self._fields(data)
        for operation, locator, value, encoding in operations:
            if operation == "add":
                fields.append(*value, encoding=encoding)
            else:
                fields.edit(locator, value, key=operation == "key", encoding=encoding)
        return fields.render().encode("utf-8", "surrogateescape")

    def set_value(self, data, locator, value, encode=True):
        return self.apply_many(data, [("value", locator, value, encode)])

    def set_key(self, data, locator, key, encode=True):
        return self.apply_many(data, [("key", locator, key, encode)])

    def add(self, data, key, value, encode=True):
        return self.apply_many(data, [("add", None, (key, value), encode)])
