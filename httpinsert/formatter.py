"""Payload formatting.

Two independent layers you can mix:

* ``{random:str1}`` / ``{random:int1}`` placeholders — repeated identifiers
  expand to the *same* random value within one format call (great for
  correlating a reflected marker), via :class:`PayloadFormatter`.
* Hackvertor-style ``<@codec>...<@/codec>`` tags — see :mod:`httpinsert.codecs`.

``format_payload`` applies the ``{...}`` layer first, then the tag layer, so you
can write ``<@base64>{random:str1}<@/base64>``.
"""

from __future__ import annotations

import random
from string import Formatter, ascii_letters

from .codecs.tags import convert as _convert_tags


class PayloadFormatter(Formatter):
    """``str.format`` variant with stable ``{random:strN}`` / ``{random:intN}``."""

    def _vformat(self, format_string, args, kwargs, used_args, recursion_depth,
                 auto_arg_index=0):
        if recursion_depth < 0:
            raise ValueError("Max string recursion exceeded")
        str_values: dict[str, str] = {}
        int_values: dict[str, str] = {}
        result = []
        for literal_text, field_name, format_spec, conversion in self.parse(format_string):
            if literal_text:
                result.append(literal_text)
            if field_name is None:
                continue
            if field_name == "":
                if auto_arg_index is False:
                    raise ValueError("cannot switch from manual to automatic field numbering")
                field_name = str(auto_arg_index)
                auto_arg_index += 1
            elif field_name.isdigit():
                if auto_arg_index:
                    raise ValueError("cannot switch from manual to automatic field numbering")
                auto_arg_index = False
            obj, arg_used = self.get_field(field_name, args, kwargs)
            used_args.add(arg_used)
            obj = self.convert_field(obj, conversion)
            format_spec, auto_arg_index = self._vformat(
                format_spec, args, kwargs, used_args, recursion_depth - 1,
                auto_arg_index=auto_arg_index)
            result.append(self.format_field(obj, format_spec,
                                             str_values=str_values, int_values=int_values))
        return "".join(result), auto_arg_index

    def format_field(self, value, format_spec, str_values=None, int_values=None):
        if not format_spec:
            return value
        str_values = str_values if str_values is not None else {}
        int_values = int_values if int_values is not None else {}
        if isinstance(value, str):
            number = format_spec[3:]
            if format_spec[:3] == "int":
                if int_values.get(number) is None:
                    while True:
                        candidate = str(random.randint(1000, 9999))
                        if candidate not in int_values.values():
                            int_values[number] = candidate
                            break
                value = int_values[number]
            elif format_spec[:3] == "str":
                if str_values.get(number) is None:
                    while True:
                        candidate = "".join(random.choices(ascii_letters, k=random.randint(10, 25)))
                        if candidate not in str_values.values():
                            str_values[number] = candidate
                            break
                value = str_values[number]
        return self.format(value, format_spec)

    def get_value(self, key, args, kwargs):
        if isinstance(key, int):
            return args[key]
        if key == "random":
            return ""  # spec carries the info; the field itself is empty
        if key not in kwargs:
            return "{" + key + "}"
        return kwargs[key]


_DEFAULT = PayloadFormatter()


def format_payload(payload, *, placeholders: bool = True, tags: bool = True, **kwargs) -> str:
    """Expand ``{...}`` placeholders then evaluate ``<@...>`` tags."""
    out = payload
    if placeholders:
        out = _DEFAULT.format(out, **kwargs)
    if tags:
        out = _convert_tags(out)
    return out
