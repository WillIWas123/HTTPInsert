"""XML parser (lxml).

Elements are addressed by document-order index (stable across re-parses and
namespace-safe), so SAML documents full of namespaced elements and attributes
address cleanly. Exposes element text, tag names, and attributes as nodes.
"""

from __future__ import annotations

from lxml import etree

from .base import ContentParser, Node


def _local(tag) -> str:
    if isinstance(tag, str) and tag.startswith("{"):
        return tag.split("}", 1)[1]
    return str(tag)


class XMLParser(ContentParser):
    location_key = "body-xml"

    def _parse(self, data: bytes):
        parser = etree.XMLParser(recover=True, resolve_entities=False)
        return etree.fromstring(data if isinstance(data, bytes) else data.encode(), parser)

    def find(self, data: bytes) -> list[Node]:
        try:
            root = self._parse(data)
        except Exception:
            return []
        if root is None:
            return []
        nodes: list[Node] = []
        for i, el in enumerate(root.iter()):
            name = _local(el.tag)
            if el.text and el.text.strip():
                nodes.append(Node(f"{name}[{i}]/text()", el.text, ("text", i),
                                  key_param=False, kind="text"))
            nodes.append(Node(f"{name}[{i}]", _local(el.tag), ("tag", i),
                              key_param=True, kind="tag"))
            for attr, val in el.attrib.items():
                nodes.append(Node(f"{name}[{i}]/@{_local(attr)}", val, ("attr", i, attr),
                                  key_param=True, kind="attr"))
        return nodes

    def _element(self, root, index):
        for i, el in enumerate(root.iter()):
            if i == index:
                return el
        raise IndexError(index)

    def _serialize(self, root) -> bytes:
        return etree.tostring(root)

    def set_value(self, data: bytes, locator, value, encode: bool = True) -> bytes:
        root = self._parse(data)
        kind, index, *rest = locator
        el = self._element(root, index)
        if kind == "text":
            el.text = value
        elif kind == "attr":
            el.set(rest[0], value if isinstance(value, str) else str(value))
        else:  # tag value replacement isn't meaningful; treat as text
            el.text = value
        return self._serialize(root)

    def set_key(self, data: bytes, locator, key, encode: bool = True) -> bytes:
        root = self._parse(data)
        kind, index, *rest = locator
        el = self._element(root, index)
        if kind == "tag":
            el.tag = key
        elif kind == "attr":
            old = rest[0]
            val = el.attrib.pop(old)
            el.set(key, val)
        return self._serialize(root)

    def add(self, data: bytes, key, value, encode: bool = True) -> bytes:
        root = self._parse(data)
        child = etree.SubElement(root, key if key else "new")
        child.text = value if isinstance(value, str) else str(value)
        return self._serialize(root)
