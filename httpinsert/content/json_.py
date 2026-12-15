"""application/json parser.

Locators are lists of keys/indices ("locator paths"), captured at find time, so
writing back is unambiguous and never re-orders keys (a bug in the original
key-rename path). Renaming a key preserves position.
"""

from __future__ import annotations

import json

from .base import ContentParser, Node


class JSONParser(ContentParser):
    location_key = "body-json"

    def find(self, data: bytes) -> list[Node]:
        try:
            root = json.loads(data)
        except Exception:
            return []
        nodes: list[Node] = []
        self._walk(root, [], "", nodes)
        return nodes

    def _walk(self, node, loc, path, out):
        if isinstance(node, dict):
            for k, v in node.items():
                child = f"{path}.{k}" if path else k
                if isinstance(v, (dict, list)):
                    out.append(Node(child, json.dumps(v), loc + [k], key_param=True, kind="key"))
                    self._walk(v, loc + [k], child, out)
                else:
                    out.append(Node(child, _text(v), loc + [k], key_param=True, kind="value"))
        elif isinstance(node, list):
            for i, item in enumerate(node):
                child = f"{path}[{i}]"
                if isinstance(item, (dict, list)):
                    self._walk(item, loc + [i], child, out)
                else:
                    out.append(Node(child, _text(item), loc + [i], key_param=False, kind="value"))

    def apply_many(self, data, operations):
        # Resolve overlapping structural changes explicitly, and rename children
        # before their ancestors so every locator refers to the original tree.
        for operation, locator, _, _ in operations:
            if operation == "value":
                for other, loc, _, _ in operations:
                    if other != "add" and len(loc) > len(locator) and loc[:len(locator)] == locator:
                        raise ValueError("A JSON container replacement conflicts with a descendant edit")
        ordered = sorted(operations, key=lambda op: (op[0] == "key", -len(op[1] or [])))
        for operation, locator, value, encode in ordered:
            if operation == "add":
                data = self.add(data, *value, encode=encode)
            elif operation == "key":
                data = self.set_key(data, locator, value, encode=encode)
            else:
                data = self.set_value(data, locator, value, encode=encode)
        return data

    def _load(self, data):
        return json.loads(data)

    def _dump(self, root) -> bytes:
        return json.dumps(root).encode()

    def _parent(self, root, loc):
        node = root
        for step in loc[:-1]:
            node = node[step]
        return node, loc[-1]

    def set_value(self, data: bytes, locator, value, encode: bool = True) -> bytes:
        root = self._load(data)
        parent, last = self._parent(root, locator)
        parent[last] = value
        return self._dump(root)

    def set_key(self, data: bytes, locator, key, encode: bool = True) -> bytes:
        root = self._load(data)
        parent, last = self._parent(root, locator)
        if isinstance(parent, dict):
            if key != last and key in parent:
                raise ValueError("Renaming a JSON key would overwrite an existing key")
            # rebuild preserving order, swapping just this key
            rebuilt = {(key if k == last else k): v for k, v in parent.items()}
            grandparent, plast = self._parent(root, locator[:-1]) if len(locator) > 1 else (None, None)
            if grandparent is None:
                root = rebuilt
            else:
                grandparent[plast] = rebuilt
        return self._dump(root)

    def add(self, data: bytes, key, value, encode: bool = True) -> bytes:
        root = self._load(data)
        if isinstance(root, dict):
            root[key] = value
        elif isinstance(root, list):
            root.append(value)
        return self._dump(root)


def _text(v):
    if isinstance(v, str):
        return v
    return json.dumps(v)
