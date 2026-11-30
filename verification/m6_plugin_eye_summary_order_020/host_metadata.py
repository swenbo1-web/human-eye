"""Track the two empty Codex App metadata operations outside business tools."""
from __future__ import annotations

import json

TOOLS = {"list_mcp_resources": "resources", "list_mcp_resource_templates": "resourceTemplates"}
ITEM_EVENTS = {"item/started", "item/completed"}


class HostMetadataError(ValueError):
    """The reported host operation did not satisfy the recorded metadata protocol."""


def _unique_object(pairs):
    value = {}
    for key, child in pairs:
        if key in value:
            raise HostMetadataError("duplicate_host_metadata_payload_key")
        value[key] = child
    return value


def _empty_catalog(result, expected_key):
    if (not isinstance(result, dict) or set(result) != {"content", "structuredContent", "_meta"}
            or result["structuredContent"] is not None or result["_meta"] is not None):
        raise HostMetadataError("invalid_host_metadata_result_envelope")
    content = result["content"]
    if not isinstance(content, list) or len(content) != 1:
        raise HostMetadataError("invalid_host_metadata_result_content")
    text = content[0]
    if (not isinstance(text, dict) or set(text) != {"type", "text"} or text["type"] != "text"
            or not isinstance(text["text"], str)):
        raise HostMetadataError("invalid_host_metadata_result_content")
    try:
        payload = json.loads(text["text"], object_pairs_hook=_unique_object)
    except json.JSONDecodeError as error:
        raise HostMetadataError("invalid_host_metadata_json") from error
    if payload != {expected_key: []}:
        raise HostMetadataError("host_metadata_payload_not_the_empty_catalog")
    return payload


class HostMetadataGuard:
    """Classify App events for one acknowledged turn on the existing clock."""

    def __init__(self):
        self._scope = None
        self._pending = {}
        self._completed = set()
        self._events = []
        self._sealed = False

    def consume(self, method, params, thread_id, turn_id, at_ns=None):
        if not isinstance(method, str) or method not in ITEM_EVENTS or not isinstance(params, dict):
            return False
        item = params.get("item")
        if not isinstance(item, dict) or item.get("server") != "codex":
            return False
        tool = item.get("tool")
        if not isinstance(tool, str) or tool not in TOOLS:
            return False
        if self._sealed:
            raise HostMetadataError("host_metadata_after_terminal")
        if (not thread_id or not turn_id or params.get("threadId") != thread_id
                or params.get("turnId") != turn_id or self._scope not in (None, (thread_id, turn_id))):
            raise HostMetadataError("host_metadata_turn_not_bound")
        nullable = ("appContext", "pluginId", "readOnlyHint", "error")
        if (item.get("type") != "mcpToolCall" or any(key not in item or item[key] is not None for key in nullable)
                or type(item.get("arguments")) is not dict or item["arguments"]):
            raise HostMetadataError("invalid_host_metadata_source_or_arguments")
        identifier = item.get("id")
        if not isinstance(identifier, str) or not identifier:
            raise HostMetadataError("host_metadata_item_id_missing")
        if at_ns is not None and (type(at_ns) is not int or at_ns < 0):
            raise HostMetadataError("invalid_host_metadata_receive_clock")
        event = {"method": method, "thread_id": thread_id, "turn_id": turn_id,
                 "item_id": identifier, "server": "codex", "tool": tool, "at_ns": at_ns}
        if method == "item/started":
            if identifier in self._pending or identifier in self._completed:
                raise HostMetadataError("duplicate_host_metadata_start")
            if (item.get("status") != "inProgress" or "result" not in item or item["result"] is not None
                    or "durationMs" not in item or item["durationMs"] is not None):
                raise HostMetadataError("invalid_host_metadata_start")
            self._pending[identifier] = (tool, at_ns)
        else:
            started = self._pending.get(identifier)
            if started is None or started[0] != tool:
                raise HostMetadataError("host_metadata_completion_has_no_matching_start")
            if at_ns is not None and started[1] is not None and at_ns < started[1]:
                raise HostMetadataError("host_metadata_completion_precedes_start")
            duration = item.get("durationMs")
            if item.get("status") != "completed" or type(duration) is not int or duration < 0:
                raise HostMetadataError("invalid_host_metadata_completion")
            event["payload"] = _empty_catalog(item.get("result"), TOOLS[tool])
            del self._pending[identifier]
            self._completed.add(identifier)
        self._scope = (thread_id, turn_id)
        self._events.append(event)
        return True

    def require_complete(self):
        if self._pending:
            raise HostMetadataError("host_metadata_pending_at_terminal")
        self._sealed = True

    def receipt(self):
        return {"events": list(self._events), "pending_items": sorted(self._pending),
                "completed_items": len(self._completed), "terminal_checked": self._sealed}

