"""Read complete guided action fields from the App's explicitly clipped text."""
from __future__ import annotations

import json
import re

_CLIP = re.compile(r"…[1-9][0-9]* tokens truncated…")
_CLIPPED_PREFIX_CHARS = 20_000


def _unique_pairs(rows):
    values = dict(rows)
    if len(values) != len(rows):
        raise ValueError("duplicate clipped action field")
    return values


def clipped_actions(text):
    """Recognize the actual App head, with two complete outer product fields.

    The raw event proves visibility of those fields. The discarded tail is
    unavailable, even when the remainder looks like JSON.
    """
    if not isinstance(text,str) or not text.startswith("{"):
        return None
    marks = list(_CLIP.finditer(text))
    if len(marks) != 1 or marks[0].start() != _CLIPPED_PREFIX_CHARS:
        return None
    head = text[:marks[0].start()]
    decoder = json.JSONDecoder(object_pairs_hook=_unique_pairs)
    index = 1
    values = {}
    for field in ("guided_refine","next_actions"):
        while index < len(head) and head[index].isspace():
            index += 1
        try:
            key,index = decoder.raw_decode(head,index)
            if key != field:
                return None
            while index < len(head) and head[index].isspace():
                index += 1
            if head[index] != ":":
                return None
            index += 1
            while index < len(head) and head[index].isspace():
                index += 1
            value,index = decoder.raw_decode(head,index)
            if not isinstance(value,dict):
                return None
            while index < len(head) and head[index].isspace():
                index += 1
            if head[index] != ",":
                return None
            index += 1
            values[field] = value
        except (ValueError,IndexError):
            return None
    if not isinstance(values["guided_refine"].get("confirmed"),str):
        return None
    return {"next_actions":values["next_actions"],"clipped_complete_action_prefix":True}
