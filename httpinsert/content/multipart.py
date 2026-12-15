"""Multipart value edits use original byte spans, preserving unedited parts."""
import re
from .base import ContentParser, Node


class MultipartParser(ContentParser):
    location_key = "body-multipart"

    def __init__(self, boundary):
        self.boundary = boundary.encode() if isinstance(boundary, str) else boundary

    def _parts(self, data):
        pattern = rb"(?m)^--" + re.escape(self.boundary) + rb"(?P<close>--)?[ \t]*\r?$"
        boundaries = list(re.finditer(pattern, data))
        parts = []
        for current, following in zip(boundaries, boundaries[1:]):
            if current.group("close"):
                break
            start = current.end() + (data[current.end():current.end()+1] == b"\n")
            end = following.start()
            if data[max(start, end-2):end] == b"\r\n":
                end -= 2
            elif data[max(start, end-1):end] == b"\n":
                end -= 1
            separator = re.search(br"\r?\n\r?\n", data[start:end])
            if separator is None:
                continue
            head = data[start:start+separator.start()]
            name = re.search(rb'(?:^|[;\s])name="([^"]*)"', head)
            name = name.group(1).decode("utf-8", "surrogateescape") if name else ""
            parts.append((name, start + separator.end(), end))
        return parts

    def find(self, data):
        return [Node(name, data[start:end].decode("utf-8", "surrogateescape"), index,
                     key_param=False, kind="value")
                for index, (name, start, end) in enumerate(self._parts(data))]

    def apply_many(self, data, operations):
        parts = self._parts(data)
        edits = {}
        for operation, locator, value, _ in operations:
            if operation != "value":
                raise ValueError("Multipart supports value edits only")
            _, start, end = parts[locator]
            edits[start] = (end, value.encode("utf-8", "surrogateescape") if isinstance(value, str) else value)
        for start, (end, value) in sorted(edits.items(), reverse=True):
            data = data[:start] + value + data[end:]
        return data

    def set_value(self, data, locator, value, encode=True):
        return self.apply_many(data, [("value", locator, value, encode)])
