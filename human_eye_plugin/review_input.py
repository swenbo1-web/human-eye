"""One isolated model turn. No history, host credentials, raw geometry or tool catalogue.

Only messages (MCP: content) and a non-null output_schema go to the transport.
UTF-8 size covers compact JSON for those two values, without provider framing.
"""
import json

from ._strip_geometry import require
from .agent_adapters import _user_message, _validate_format


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _check_limit(limit):
    require(limit is None or type(limit) is int and limit > 0, "invalid_model_input_limit")


class ModelInput:
    """A detached input. The application supplies its usual client and never sends this object."""

    image_pixels = 0

    def __init__(self, message, schema, *, max_bytes=None, image_chars=0):
        _check_limit(max_bytes)
        self.messages = [message]
        self.content = message["parts"] if "parts" in message else message["content"]
        self.output_schema = schema
        self.input_bytes = len(_json(self.messages).encode("utf8")) + image_chars
        if schema is not None:
            self.input_bytes += len(_json(schema).encode("utf8"))
        require(max_bytes is None or self.input_bytes <= max_bytes, "model_input_too_large")


_TOPICS = ("stations", "reference", "limits")


def _columns(table):
    """Transpose repeat keys once. Preserve every value, index, null and original station order."""
    if table is None or table.get("stations") is None:
        return table
    rows = table["stations"]
    require(len(rows) in (1, 5) and all(row.keys() == rows[0].keys() and row["index"] == i
                                       for i, row in enumerate(rows)), "invalid_station_order")
    return dict(table, stations={k: [r[k] for r in rows] for k in rows[0]})


def _view(brief, topics, focus=None):
    """Bounded projection of an already verified _Brief. No desk or file access."""
    require(all(type(k) is str and k in _TOPICS for k in topics), "unknown_brief_topic")
    raw = brief.summary()
    require(raw["source"] == "m6.surface_numbers.v1" and raw["read_only"] is True
            and raw["health"] == "unknown" and raw["trial_authorized"] is False
            and raw["geometry_edit_authorized"] is False and raw["writes"] == 0, "invalid_brief_source")
    page = {k: raw[k] for k in ("status", "reason", "health", "read_only", "writes",
                                "trial_authorized", "geometry_edit_authorized")}
    if focus is not None:
        page["focus"] = focus
    present = (raw["primary"], raw["reference"], raw["estimate"])
    have = [k for k, value in zip(_TOPICS, present) if value is not None]
    requested = set(topics).intersection(have)
    page["available"] = have
    if raw["primary"] is not None:
        page.update(positive_depth=raw["positive_depth"], chord_is_target=raw["chord_is_target"])
    if "stations" in requested:
        page.update(view=raw["view"], current=_columns(brief.detail("stations")["current"]))
    else:
        page["primary"] = raw["primary"]
    ref, est = raw["reference"], raw["estimate"]
    if "reference" in requested:
        peer = brief.detail("reference")
        ref = _columns(peer["reference"])
        if est is not None:
            est = dict(est, **peer["estimate"])
            # Both primary projections are already present at the primary station.
            del est["primary_depth_change_mm"], est["primary_remaining_mm"]
            if "stations" not in requested:
                page["station_order"] = "by_index"
    if "limits" in requested:
        est = dict(est, **brief.detail("limits")["estimate"])
    page.update(reference=ref, estimate=est)
    if est is not None:
        page["reading"] = raw["reading"]
    return page


def _input(brief, topics, focus, format, max_bytes):
    _validate_format(format)
    value = _view(brief, topics, focus)
    return ModelInput(_user_message(format, _json(value), None), None, max_bytes=max_bytes)


def model_report(brief, *topics, format="openai_responses", max_bytes=None):
    """For trusted owners of an M6 brief. Use pending.model_input for prepared choices.

    Pass no topics for the primary, or any combination of stations, reference
    and limits. Use only this fresh message for the requested snapshot. The
    existing full raw values and independent pages remain available locally.
    """
    return _input(brief, topics, None, format, max_bytes)
